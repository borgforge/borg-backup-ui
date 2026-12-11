"""Backup outcome and recovery when required Docker discovery fails (#963)."""

import json
import subprocess
from types import SimpleNamespace

import pytest

from test_runtime_before_maintenance import REAL_FINISH, run_backup  # noqa: F401
from lib import docker_manager, runtime_recovery
from lib.backup_job import BackupJob
import wizard_runner


RealDockerManager = docker_manager.DockerManager


@pytest.fixture
def inventory_job(run_backup, monkeypatch):
    """Use the production runner, Docker manager, journal and status writer with simulated workloads."""
    job = run_backup
    job.vm_mode = "none"
    job.notifications = []
    load_env = wizard_runner._load_env_from_job

    def load(*args):
        env, meta = load_env(*args)
        meta["docker_control"]["selected"] = ["excluded"] if job.docker_mode == "except_selected" else ["app"]
        env.update(DOCKER_STOP_WAIT="0", DOCKER_START_WAIT="0")
        return env, meta

    monkeypatch.setattr(wizard_runner, "_load_env_from_job", load)
    monkeypatch.setattr(docker_manager, "DockerManager", RealDockerManager)
    monkeypatch.setattr(BackupJob, "_do_finish", REAL_FINISH)
    monkeypatch.setattr(BackupJob, "_get_repository_size", lambda _: 0)
    monkeypatch.setattr(BackupJob, "_get_repo_check_info", lambda _: ("unknown",) * 3)
    monkeypatch.setattr(BackupJob, "_send_notification_event", lambda _, event, title, message, *args:
                        job.notifications.append((event, message)))
    return job


@pytest.mark.parametrize("mode", ["all", "selected", "except_selected"])
@pytest.mark.parametrize("stage", ["info", "discovery", "verification"])
@pytest.mark.parametrize("fault", ["exit", "timeout", "missing"])
def test_failed_query_aborts_before_borg(inventory_job, monkeypatch, mode, stage, fault):
    job = inventory_job
    job.docker_mode = mode
    running = True
    failed = False
    changes = []

    def cli(cmd, **kwargs):
        nonlocal running, failed
        action = cmd[1]
        point = ("verification" if changes else "discovery") if action == "ps" else action
        if point == stage and not failed:
            failed = True
            if fault == "timeout":
                raise subprocess.TimeoutExpired(cmd, 10)
            if fault == "missing":
                raise FileNotFoundError("docker")
            # Failed commands can produce partial stdout. Never accept it as inventory.
            return subprocess.CompletedProcess(cmd, 1, "partial", "private diagnostic")
        if action == "ps":
            output = ("abc123" if "-q" in cmd else "app|abc123") if running else ""
        elif action == "inspect":
            output = "/app" if ".Name" in cmd[2] else "3"
        elif action in {"stop", "start"}:
            changes.append(action)
            running = action == "start"
            output = ""
        else:
            assert action == "info"
            output = ""
        return subprocess.CompletedProcess(cmd, 0, output, "")

    monkeypatch.setattr(docker_manager, "subprocess", SimpleNamespace(run=cli, TimeoutExpired=subprocess.TimeoutExpired))
    assert job.run() == 2
    assert failed and running
    assert changes == (["stop", "start"] if stage == "verification" else [])
    assert not {"create", "prune", "compact", "check"}.intersection(job.actions)
    assert job.phases[-1][0] == "failed"
    status = json.loads(next(job.config.status_dir.glob("*.status")).read_text())
    assert (status["status"], status["exit_code"], status["failure_code"]) == ("error", 2, "docker_inventory_failed")
    reason = {"exit": "exit 1", "timeout": "timed out", "missing": "CLI not found"}[fault]
    assert reason in status["error_message"]
    assert [event for event, _ in job.notifications] == ["backup_failed"]
    assert reason in job.notifications[0][1] and "private diagnostic" not in job.notifications[0][1]
    assert not runtime_recovery.pending_runtime_recovery_entries(job.config.runtime_recovery_file)


@pytest.mark.parametrize("mode", ["none", "all", "selected", "except_selected"])
def test_disabled_and_verified_empty_complete(inventory_job, monkeypatch, mode):
    job = inventory_job
    job.docker_mode = mode
    calls = []

    def empty(cmd, **kwargs):
        calls.append(cmd[1])
        assert cmd[1] in {"info", "ps"}
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(docker_manager, "subprocess", SimpleNamespace(run=empty, TimeoutExpired=subprocess.TimeoutExpired))
    assert job.run() == 0
    assert calls == ([] if mode == "none" else ["info", "ps"])
    assert "create" in job.actions
    assert [event for event, _ in job.notifications] == ["backup_success"]
    assert json.loads(next(job.config.status_dir.glob("*.status")).read_text())["status"] == "success"
