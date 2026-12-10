"""Partial Docker stop and recovery through the production job lifecycle (#962)."""

import multiprocessing
import os
import subprocess
from types import SimpleNamespace

import pytest

from test_runtime_before_maintenance import run_backup  # noqa: F401
from lib import docker_manager, runtime_recovery
import wizard_runner

RealDockerManager = docker_manager.DockerManager


@pytest.mark.parametrize("mode", ["all", "selected", "except_selected"])
@pytest.mark.parametrize("ordered", [False, True])
@pytest.mark.parametrize("stop_fault", ["exit", "verification", "timeout"])
@pytest.mark.parametrize("restart_fails", [False, True])
def test_partial_stop_recovers_attempted_targets(run_backup, monkeypatch, mode, ordered, restart_fails, stop_fault):
    state = run_backup
    state.vm_mode = "none"
    state.docker_mode = mode
    # In reverse order, 'next' is still unattempted when 'refuses' fails.
    state.docker_order = ["next", "refuses", "second", "first"] if ordered else []
    running = {"first", "second", "refuses", "next"}
    if mode != "all":
        running.add("excluded")
    attempted = []
    restarts = []
    journal = state.config.runtime_recovery_file
    load_env = wizard_runner._load_env_from_job

    def load(*args):
        env, meta = load_env(*args)
        meta["docker_control"]["selected"] = (
            ["excluded"] if mode == "except_selected" else ["first", "second", "refuses", "next", "offline"]
        )
        env.update(DOCKER_STOP_WAIT="0", DOCKER_START_WAIT="0", DOCKER_PRIORITY_WAIT="0", DOCKER_MAX_RETRIES="0")
        return env, meta

    def cli(cmd, **kwargs):
        action = cmd[1]
        output, code = "", 0
        if action == "ps":
            output = "\n".join(cid if "-q" in cmd else f"{cid}|{cid}" for cid in sorted(running))
        elif action == "inspect":
            output = cmd[-1] if ".Name" in cmd[2] else "3"
        elif action == "stop":
            batch = cmd[4:]
            attempted.extend(batch)
            entries = runtime_recovery.pending_runtime_recovery_entries(journal)
            assert len(entries) == 1
            assert entries[0]["shutdown_requested_at"]
            assert {t["id"] for t in entries[0]["targets"]} == set(attempted)
            running.add("newcomer")
            running.difference_update(set(batch) - {"refuses"})
            if "refuses" in batch and stop_fault == "timeout":
                raise subprocess.TimeoutExpired(cmd, 30)
            code = int("refuses" in batch and stop_fault == "exit")
        elif action == "start":
            cid = cmd[2]
            restarts.append(cid)
            if cid == "second" and restart_fails:
                code = 1
            else:
                running.add(cid)
        else:
            assert action == "info"
        return subprocess.CompletedProcess(cmd, code, output, "")

    monkeypatch.setattr(wizard_runner, "_load_env_from_job", load)
    monkeypatch.setattr(docker_manager, "DockerManager", RealDockerManager)
    monkeypatch.setattr(docker_manager, "subprocess", SimpleNamespace(run=cli, TimeoutExpired=subprocess.TimeoutExpired))
    with pytest.raises(RuntimeError, match="could be stopped|stop timed out"):
        state.run()

    stopped = {"first", "second"}
    if not ordered or stop_fault == "verification":
        stopped.add("next")
    assert sorted(restarts) == sorted(stopped)
    assert ("next" in attempted) == ("next" in stopped)
    assert "offline" not in running and "newcomer" in running
    assert ("excluded" in running) == (mode != "all")
    assert "refuses" in running
    assert stopped - running == ({"second"} if restart_fails else set())
    assert state.result[0] == 2 and "create" not in state.actions
    entries = runtime_recovery.pending_runtime_recovery_entries(journal)
    outstanding = ({"refuses"} if stop_fault == "timeout" else set()) | ({"second"} if restart_fails else set())
    if outstanding:
        assert len(entries) == 1 and entries[0]["state"] == "restart_failed"
        assert {t["id"] for t in entries[0]["targets"]} == outstanding
    else:
        assert not entries


def test_interrupted_ordered_stop_retains_only_attempted_targets(run_backup, monkeypatch):
    state = run_backup
    state.vm_mode = "none"
    state.docker_order = ["last", "second", "first"]
    journal = state.config.runtime_recovery_file

    def stop_or_exit(_self, batch):
        if batch == ["second"]:
            # Model abrupt process loss inside the second stop, bypassing __exit__.
            os._exit(25)
        assert batch == ["first"]

    monkeypatch.setattr(docker_manager, "DockerManager", RealDockerManager)
    monkeypatch.setattr(docker_manager, "docker_available", lambda: True)
    monkeypatch.setattr(docker_manager, "_get_running_ids", lambda: ["first", "second", "last"])
    monkeypatch.setattr(docker_manager, "_get_container_name", str)
    monkeypatch.setattr(RealDockerManager, "_log_running_containers", staticmethod(lambda ids: None))
    monkeypatch.setattr(RealDockerManager, "_docker_stop", stop_or_exit)

    process = multiprocessing.get_context("fork").Process(target=state.run)
    process.start()
    process.join(10)
    assert process.exitcode == 25
    entries = runtime_recovery.summarize_runtime_recovery(journal)["entries"]
    assert len(entries) == 1 and entries[0]["state"] == "pending_restart"
    assert [t["id"] for t in entries[0]["targets"]] == ["first", "second"]
