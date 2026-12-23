"""One manual backup can fulfill a single same-day occurrence (#984)."""
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

import borg_backup_ui
import jobs_api
import schedule_api
from lib.backup_job import BackupJob
from notification_reminder_api import _backup_overdue_item
from test_runtime_before_maintenance import run_backup  # noqa: F401


@pytest.fixture
def early_job(tmp_path, monkeypatch, run_backup):
    """Drive the HTTP handler and real runner with a local clock and simulated Borg."""
    clock = [datetime(2026, 12, 12, 9)]

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock[0] if tz is None else clock[0].astimezone(tz)

    monkeypatch.setattr(borg_backup_ui, "datetime", Clock)
    monkeypatch.setattr(schedule_api, "datetime", Clock)
    key = run_backup.config.job_id
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    monkeypatch.setattr(schedule_api, "_known_job_keys", lambda cfg: {key})
    monkeypatch.setattr(schedule_api, "restore_test_cron_lines", lambda cfg: {})
    monkeypatch.setattr("job_groups.definitions", lambda cfg: {"groups": []})
    monkeypatch.setattr(schedule_api, "_update_crontab", lambda lines: {"changed": True})
    schedule_api.save_schedule(config, key, "0 10 * * *", True)
    job = SimpleNamespace(key=key, enabled=True, standard="wizard", name="Demo", location="local", backup_type="demo")
    monkeypatch.setattr(jobs_api, "discover_jobs", lambda *args: [job])
    monkeypatch.setattr(jobs_api, "get_job_runtime_state", lambda *args: {})
    launched = []

    def start(key, command, cwd, *, extra_env, state_sink, **kwargs):
        launched.append(extra_env)
        state_sink["state"] = SimpleNamespace(run_id="demo")
        return True, None

    monkeypatch.setattr(jobs_api.JobManager, "get", lambda: SimpleNamespace(start=start))
    monkeypatch.setattr("job_launch.emit_lifecycle", lambda *args, **kwargs: None)
    handler = borg_backup_ui.BackupUIHandler.__new__(borg_backup_ui.BackupUIHandler)
    handler.config = config
    handler._require_data_dir_ready = lambda: None
    handler._get_current_session_meta = lambda: {}
    handler._has_valid_api_token_header = lambda: False

    def request(**fields):
        handler._read_json_body = lambda: {"job_key": key, **fields}
        return handler._post_run_job()

    def run():
        for name in ("BORG_UI_EARLY_RUN", "BORG_UI_REQUEST_SOURCE"):
            monkeypatch.setenv(name, launched[-1].get(name, ""))
        return run_backup.run()

    return SimpleNamespace(key=key, config=config, clock=clock, request=request, run=run,
                           launches=launched, runner=run_backup,
                           ui=lambda: schedule_api.schedules_for_ui(config)[key],
                           stored=lambda: schedule_api.get_schedules(config)[key])


def test_early_success_survives_restart_and_offline_slot(early_job):
    job = early_job
    offer = job.ui()["early_run"]
    assert offer["at"] == "2026-12-12T10:00:00"
    assert job.request(early_run=offer)["started"]
    assert "covered_run" not in job.stored()
    assert job.run() == 0
    schedule_api.apply_all_schedules(job.config)
    assert job.stored()["covered_run"] == offer["at"]
    assert "early_run" not in job.ui()
    assert job.ui()["next_run_at"].startswith("2026-12-13T10:00:00")
    last = {"timestamp": "2026-12-12 09:05:00", "status": "success"}

    def due(now):
        return _backup_overdue_item(job.key, job.stored(), {}, last, {}, now, 24, 0)

    # Read from disk after the missed cron time without dispatching the scheduled request.
    for now in (job.clock[0], datetime(2026, 12, 12, 17), datetime(2026, 12, 13, 8)):
        item = due(now)
        assert item["state"] == "current"
        assert item["expected_run"] == item["next_scheduled_run"] == "2026-12-13T10:00:00"
        assert item["latest_status_at_raw"] == last["timestamp"]
    assert due(datetime(2026, 12, 13, 11))["state"] == "overdue_ready"
    job.clock[0] = datetime(2026, 12, 12, 10, 0, 40)
    assert job.request(scheduled=True)["reason"] == "already_covered"
    job.clock[0] = datetime(2026, 12, 12, 10, 1)
    assert job.request(scheduled=True)["reason"] == "already_covered"
    assert len(job.launches) == 1
    assert job.request()["started"]
    job.clock[0] = datetime(2026, 12, 13, 10)
    assert job.request(scheduled=True)["started"]


@pytest.mark.parametrize("outcome", ["opt_out", "error", "warning", "cancel", "skip", "maintenance", "changed"])
def test_other_outcomes_keep_schedule(early_job, monkeypatch, outcome):
    job = early_job
    args = {} if outcome == "opt_out" else {"early_run": job.ui()["early_run"]}
    assert job.request(**args)["started"]
    if outcome == "changed":
        schedule_api.save_schedule(job.config, job.key, "0 11 * * *", True)
    elif outcome == "skip":
        def skip(self):
            raise SystemExit(0)
        monkeypatch.setattr(BackupJob, "check_prerequisites", skip)
    elif outcome == "cancel":
        job.runner.cancel_at = "create"
    elif outcome == "maintenance":
        job.runner.check_exit = 2
    else:
        job.runner.create_exit = {"error": 2, "warning": 1}.get(outcome, 0)
    assert job.run() == {"error": 2, "warning": 1, "cancel": 130, "maintenance": 2}.get(outcome, 0)
    assert "covered_run" not in job.stored()
    job.clock[0] = datetime(2026, 12, 12, 11 if outcome == "changed" else 10)
    assert job.request(scheduled=True)["started"]


def test_reject_stale_or_non_manual_choice_and_reset_on_edit(early_job):
    job = early_job
    offer = job.ui()["early_run"]
    with pytest.raises(borg_backup_ui.ApiConflictError):
        job.request(scheduled=True, early_run=offer)
    with pytest.raises(borg_backup_ui.ApiConflictError):
        job.request(early_run={**offer, "job_key": "another-job"})
    job.clock[0] = datetime(2026, 12, 12, 10)
    assert "early_run" not in job.ui()
    with pytest.raises(borg_backup_ui.ApiConflictError):
        job.request(early_run=offer)
    job.clock[0] = datetime(2026, 12, 13, 9)
    with pytest.raises(borg_backup_ui.ApiConflictError):
        job.request(early_run=offer)
    assert not job.launches
    assert job.request(early_run=job.ui()["early_run"])["started"]
    assert job.run() == 0
    schedule_api.save_schedule(job.config, job.key, "0 10 * * *", True)
    assert "early_run" not in job.ui()
    schedule_api.save_schedule(job.config, job.key, "0 11 * * *", True)
    assert job.ui()["early_run"]["at"] == "2026-12-13T11:00:00"


def test_offer_only_for_later_individual_backup_today():
    now = datetime(2026, 12, 12, 9)
    for cron in ("0 10 * * *", "0 10 * * 6", "0 10 12 * *"):
        assert schedule_api.early_run_offer("demo", {"cron": cron}, now)
    for row in ({}, {"cron": "0 8 * * *"}, {"cron": "0 10 * * 0"}, {"cron": "0 10 13 * *"},
                {"cron": "0 10 * * *", "enabled": False}, {"cron": "0 10 * * *", "pending_apply": True}):
        assert schedule_api.early_run_offer("demo", row, now) is None
    assert schedule_api.early_run_offer("restore_test", {"cron": "0 10 * * *"}, now) is None


def test_dashboard_and_reminders_ignore_only_covered_occurrence(early_job, monkeypatch):
    import notification_reminder_api as reminders
    import status_api
    from lib.notifications import MailConfig

    job = early_job
    assert job.request(early_run=job.ui()["early_run"])["started"]
    assert job.run() == 0
    config = dict(job.config, NOTIFY_BACKUP_OVERDUE_TOLERANCE_HOURS="1")
    monkeypatch.setattr(reminders, "datetime", schedule_api.datetime)
    monkeypatch.setattr(jobs_api, "list_jobs", lambda *args: [{"key": job.key, "name": "Demo", "enabled": True}])
    row = {"key": job.key, "timestamp": "2026-12-12 09:05:00", "status": "success"}
    monkeypatch.setattr(status_api, "get_status_data", lambda cfg: {"backups": [dict(row)]})
    delivered = []
    monkeypatch.setattr("lib.notification_events.send_event",
                        lambda cfg, event, **kw: delivered.append(event) or {"test": True})
    monkeypatch.setattr("lib.notification_events.mark_reminder_sent", lambda *args, **kw: None)
    for day, expected in ((12, False), (13, True)):
        job.clock[0] = datetime(2026, 12, day, 15)
        status_api._apply_backup_overdue_metadata(config, [row], now=job.clock[0])
        assert row["backup_overdue"] is expected
        result = reminders._send_backup_overdue_reminders(config, MailConfig.from_config(config))
        assert result["sent"] == int(expected)
    assert [event.extra["expected_run"] for event in delivered] == ["2026-12-13 10:00:00"]


def test_storage_failure_leaves_slot_active(early_job, monkeypatch):
    job = early_job
    assert job.request(early_run=job.ui()["early_run"])["started"]

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(schedule_api, "atomic_write_json", fail)
    assert job.run() == 0
    assert "covered_run" not in job.stored()
    job.clock[0] = datetime(2026, 12, 12, 10)
    assert job.request(scheduled=True)["started"]
