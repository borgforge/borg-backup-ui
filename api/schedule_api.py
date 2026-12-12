"""
api/schedule_api.py – Cron-Schedule-Verwaltung für Borg Backup Jobs

schedules.json wird gespeichert unter:
  {BACKUP_SCRIPTS_DIR}/config/schedules.json

Crontab-Einträge werden via `crontab -` installiert (zuverlässiger als
direktes Schreiben der Datei). Abschnitt zwischen BORG-BACKUP-UI Markern.
Option B: curl POST an /api/jobs/run, damit JobManager den Lauf trackt.
"""

import json
import re
import shlex
import subprocess
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import List

from inventory_store import atomic_write_json, inventory_lock


_CRON_BEGIN = "# --- BORG-BACKUP-UI BEGIN ---"
_CRON_END   = "# --- BORG-BACKUP-UI END ---"
_JOB_KEY_RX = re.compile(r"^[a-zA-Z0-9_.-]+$")


def _schedules_path(config: dict) -> Path:
    base = Path(config.get("BACKUP_SCRIPTS_DIR", "/boot/config/borg-backup"))
    return base / "config" / "schedules.json"


def _schedule_transaction(function):
    """Wrap a config-first function in the reentrant inventory transaction.

    Preserve its result/signature and propagate lock, storage and apply errors.
    """
    @wraps(function)
    def locked(config, *args, **kwargs):
        with inventory_lock(_schedules_path(config).parent):
            return function(config, *args, **kwargs)
    return locked


def get_schedules(config: dict) -> dict:
    """Read stored backup schedules, returning an empty mapping if unavailable."""
    path = _schedules_path(config)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return {}


def early_run_offer(job_key: str, schedule: dict, now: datetime) -> dict | None:
    """Identify a later slot today on the active individual schedule, in server time."""
    from notification_reminder_api import _next_expected_run

    if (job_key == "restore_test" or not schedule.get("enabled", True)
            or schedule.get("pending_apply")):
        return None
    cron = str(schedule.get("cron") or "").strip()
    slot = _next_expected_run(cron, now)
    if not slot or slot.date() != now.date() or schedule.get("covered_run") == slot.isoformat():
        return None
    return {"job_key": job_key, "at": slot.isoformat(), "cron": cron,
            "effective_since": schedule.get("effective_since", "")}


def scheduled_run_covered(schedule: dict, now: datetime) -> bool:
    """Match today's most recent cron slot even if the local HTTP request was delayed."""
    from notification_reminder_api import _latest_expected_run

    covered = schedule.get("covered_run")
    if not covered:
        return False
    slot = _latest_expected_run(schedule["cron"], now)
    return slot is not None and slot.date() == now.date() and slot.isoformat() == covered


def schedules_for_ui(config: dict) -> dict:
    """Add transient start choices and the next uncovered time to the UI response."""
    from notification_reminder_api import next_backup_run

    schedules = get_schedules(config)
    now = datetime.now()
    for key, row in schedules.items():
        if not isinstance(row, dict) or key == "restore_test":
            continue
        offer = early_run_offer(key, row, now)
        if offer:
            row["early_run"] = offer
        if row.get("covered_run") and row["covered_run"] > now.isoformat():
            upcoming = next_backup_run(row, now)
            if upcoming:
                row["next_run_at"] = upcoming.astimezone().isoformat()
    return schedules


@_schedule_transaction
def record_early_backup(config: dict, job_key: str, offer: dict) -> bool:
    """Persist one successful early backup under the inventory lock.

    Ignore a changed, disabled or deleted schedule. A long backup may finish
    after the chosen slot. Never transfer its credit to a later occurrence.
    Storage errors propagate to the runner for logging.
    """
    schedules = get_schedules(config)
    row = schedules.get(job_key)
    if (not row or job_key != offer["job_key"] or not row.get("enabled", True) or row.get("pending_apply")
            or row.get("cron", "").strip() != offer["cron"]
            or row.get("effective_since", "") != offer["effective_since"]
            or (row.get("covered_run") or "") >= offer["at"]):
        return False
    row["covered_run"] = offer["at"]
    atomic_write_json(_schedules_path(config), schedules)
    return True


@_schedule_transaction
def save_schedule(config: dict, job_key: str, cron: str, enabled: bool) -> dict:
    """Validate, persist and install one job schedule into crontab.

    Returns saved/applied flags and the apply result. A crontab failure raises
    RuntimeError after ``schedules.json`` has already been written. Changed
    schedules remain pending until a successful apply; no-op saves preserve
    their effective time and cannot clear an existing overdue condition.
    """
    job_key = validate_schedule_job_key(config, job_key)
    _validate_cron(cron)
    schedules = get_schedules(config)
    schedules[job_key] = {"cron": cron, "enabled": enabled}
    write_schedules(config, schedules)
    try:
        apply_result = apply_all_schedules(config)
    except Exception as exc:
        raise RuntimeError(f"Schedule saved but could not be applied to crontab: {exc}") from exc
    return {"saved": True, "applied": True, "apply_result": apply_result}


@_schedule_transaction
def delete_schedule(config: dict, job_key: str) -> dict:
    """Remove a job schedule from storage and reinstall the managed crontab.

    A crontab failure raises RuntimeError after the stored schedule is removed.
    """
    job_key = _validate_job_key_text(job_key)
    schedules = get_schedules(config)
    schedules.pop(job_key, None)
    write_schedules(config, schedules)
    try:
        apply_result = apply_all_schedules(config)
    except Exception as exc:
        raise RuntimeError(f"Schedule deleted but crontab could not be updated: {exc}") from exc
    return {"deleted": True, "applied": True, "apply_result": apply_result}


@_schedule_transaction
def prune_orphaned_schedules(config: dict, log_fn=None) -> dict:
    """
    Entfernt verwaiste Schedule-Keys, für die kein Job mehr existiert.
    `restore_test` bleibt als Sonderfall erlaubt.
    """
    from jobs_api import discover_jobs, resolve_data_root, resolve_scripts_dir

    schedules = get_schedules(config)
    if not isinstance(schedules, dict) or not schedules:
        return {"changed": False, "removed_keys": []}

    scripts_dir = resolve_scripts_dir(config)
    data_root = resolve_data_root(config)
    known_keys = {j.key for j in discover_jobs(scripts_dir, data_root)}
    known_keys.add("restore_test")

    removed_keys = [k for k in list(schedules.keys()) if k not in known_keys]
    if not removed_keys:
        return {"changed": False, "removed_keys": []}

    for key in removed_keys:
        schedules.pop(key, None)
    write_schedules(config, schedules, validate_known_jobs=False)
    apply_all_schedules(config)

    removed_sorted = sorted(removed_keys)
    if callable(log_fn):
        try:
            log_fn(
                "AUTO-PRUNE schedules.json: entfernt=%d keys=%s",
                len(removed_sorted),
                ",".join(removed_sorted),
            )
        except TypeError:
            log_fn(
                f"AUTO-PRUNE schedules.json: entfernt={len(removed_sorted)} "
                f"keys={','.join(removed_sorted)}"
            )
    return {"changed": True, "removed_keys": removed_sorted}


@_schedule_transaction
def write_schedules(config: dict, schedules: dict, *, validate_known_jobs: bool = True) -> None:
    """Validate and replace ``schedules.json`` with normalized schedule rows.

    ``validate_known_jobs=False`` allows cleanup of orphaned entries without
    requiring their deleted jobs to resolve. Invalid cron expressions raise.
    New/changed schedules are marked pending; activation metadata is taken
    only from the existing local row, never from imports. The same applies
    to an occurrence already covered by an early backup. Legacy rows are
    left without an effective time until changed or re-enabled.
    """
    previous = get_schedules(config)
    normalized: dict = {}
    for raw_key, raw_sched in (schedules or {}).items():
        key = validate_schedule_job_key(config, raw_key) if validate_known_jobs else _validate_job_key_text(raw_key)
        if not isinstance(raw_sched, dict):
            continue
        cron = " ".join(str(raw_sched.get("cron") or "").split())
        if cron:
            _validate_cron(cron)
        row = {"cron": cron, "enabled": bool(raw_sched.get("enabled", True))}
        old = previous.get(key) or {}
        unchanged = (" ".join(str(old.get("cron") or "").split()) == cron
                     and bool(old.get("enabled", True)) == row["enabled"])
        if unchanged:
            for field in ("effective_since", "pending_apply", "covered_run"):
                if field in old:
                    row[field] = old[field]
        elif row["enabled"]:
            row["pending_apply"] = True
        normalized[key] = row
    path = _schedules_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, normalized)


@_schedule_transaction
def apply_all_schedules(config: dict) -> dict:
    """Install enabled individual, group and per-job restore-test entries in crontab.

    Validates keys, cron expressions and API port before updating the managed
    crontab block. After successful installation, pending schedules receive a
    server-local effective timestamp. Reapplying unchanged schedules preserves
    that timestamp. Return the crontab update result; failures propagate and
    leave activation pending.
    """
    schedules = get_schedules(config)
    port = _validate_port(config.get("PORT", "8765"))
    token_file = str(Path(config.get("BACKUP_SCRIPTS_DIR", "/boot/config/borg-backup")) / "config" / ".api-token")

    lines: List[str] = []
    for job_key, sched in schedules.items():
        job_key = validate_schedule_job_key(config, job_key)
        if not isinstance(sched, dict):
            continue
        if not sched.get("enabled", True):
            continue
        cron = str(sched.get("cron") or "").strip()
        _validate_cron(cron)
        if job_key == "restore_test":
            url  = f"http://127.0.0.1:{port}/api/restore-tests/run"
            body = json.dumps({"scheduled": True}, separators=(",", ":"))
        else:
            url  = f"http://127.0.0.1:{port}/api/jobs/run"
            body = json.dumps({"job_key": job_key, "scheduled": True}, separators=(",", ":"))
        line = f"{cron} {_build_schedule_command(url, body, token_file)} >/dev/null 2>&1"
        lines.append(line)

    from job_groups import definitions
    for group in definitions(config)['groups']:
        schedule = group['schedule']
        if schedule['enabled']:
            body = json.dumps({'id': group['id'], 'scheduled': True}, separators=(',', ':'))
            command = _build_schedule_command(f"http://127.0.0.1:{port}/api/job-groups/run", body, token_file)
            lines.append(f"{schedule['cron']} {command} >/dev/null 2>&1")
    lines.extend(restore_test_cron_lines(config).values())
    result = _update_crontab(lines)
    activated = False
    effective_since = datetime.now().isoformat(timespec="seconds")
    for sched in schedules.values():
        if isinstance(sched, dict) and sched.get("pending_apply") and sched.get("enabled", True):
            sched["effective_since"] = effective_since
            sched.pop("pending_apply", None)
            activated = True
    if activated:
        atomic_write_json(_schedules_path(config), schedules)
    return result


def validate_restore_test_cron(cron: str) -> str:
    """Calendar schedules supported by the restore-test editor (server local time)."""
    from notification_reminder_api import _next_expected_run
    from datetime import datetime
    cron = " ".join(str(cron or "").split())
    _validate_cron(cron)
    if _next_expected_run(cron, datetime.now()) is None:
        raise ValueError("Restore test schedule requires a daily, weekly or monthly time")
    return cron


def restore_test_cron_line(config: dict, job_key: str, cron: str) -> str:
    job_key = _validate_job_key_text(job_key)
    if job_key != "restore_test":
        cron = validate_restore_test_cron(cron)
    else:
        _validate_cron(cron)
    port = _validate_port(config.get("PORT", "8765"))
    token_file = str(_schedules_path(config).parent / ".api-token")
    payload = {"scheduled": True} if job_key == "restore_test" else {"job_key": job_key, "scheduled": True}
    endpoint = "run" if job_key == "restore_test" else "run-job"
    body = json.dumps(payload, separators=(",", ":"))
    command = _build_schedule_command(f"http://127.0.0.1:{port}/api/restore-tests/{endpoint}", body, token_file)
    return f"{cron} {command} >/dev/null 2>&1"


def restore_test_cron_lines(config: dict) -> dict[str, str]:
    """Job metadata is the single source for per-job restore schedules."""
    from job_identity import metadata_job_id
    lines = {}
    for path in sorted((_schedules_path(config).parent / "jobs").glob("*.json")):
        job = json.loads(path.read_text(encoding="utf-8"))
        policy = job.get("restore_test_policy") or {}
        if not job.get("enabled", True) or policy.get("mode") != "scheduled" or not policy.get("cron"):
            continue
        key = metadata_job_id(job)
        lines[key] = restore_test_cron_line(config, key, policy["cron"])
    return lines


def installed_schedule_lines() -> set[str]:
    """Only report a schedule as active if its exact command is installed."""
    try:
        result = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=5)
        return set(result.stdout.splitlines()) if result.returncode == 0 else set()
    except (OSError, subprocess.TimeoutExpired):
        return set()


def _update_crontab(lines: List[str]) -> dict:
    # Bestehenden Crontab lesen
    result = subprocess.run(
        ["crontab", "-l"],
        capture_output=True, text=True, timeout=10
    )
    # Exitcode 1 ohne Ausgabe = leerer Crontab (kein Fehler)
    if result.returncode not in (0, 1):
        detail = (result.stderr or result.stdout or "").strip() or f"exit {result.returncode}"
        raise RuntimeError(f"Could not read crontab: {detail}")
    existing = result.stdout if result.returncode == 0 else ""

    before, after = _split_crontab(existing)

    parts: List[str] = []
    if before.strip():
        parts.append(before.rstrip("\n"))
    if lines:
        parts.append(_CRON_BEGIN + "\n" + "\n".join(lines) + "\n" + _CRON_END)
    after_stripped = after.strip("\n")
    if after_stripped:
        parts.append(after_stripped)

    combined = "\n\n".join(parts) + "\n" if parts else ""

    # Via `crontab -` installieren — zuverlässiger als direktes Schreiben
    try:
        proc = subprocess.run(
            ["crontab", "-"],
            input=combined,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Could not update crontab: command timed out") from exc
    except OSError as exc:
        raise RuntimeError(f"Could not update crontab: {exc}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"Could not update crontab: {detail}")
    return {"line_count": len(lines), "changed": combined != existing}


def _split_crontab(text: str):
    b = text.find(_CRON_BEGIN)
    e = text.find(_CRON_END)
    if b == -1 or e == -1:
        return text, ""
    return text[:b], text[e + len(_CRON_END):]


def _validate_cron(expr: str) -> None:
    parts = expr.strip().split()
    if len(parts) != 5:
        raise ValueError(f"Cron requires exactly 5 fields (found: {len(parts)})")
    for p in parts:
        if not re.fullmatch(r'[\d\*/,\-]+', p):
            raise ValueError(f"Invalid cron field: {p!r}")


def _validate_job_key_text(job_key: str) -> str:
    key = str(job_key or "").strip()
    if not key or not _JOB_KEY_RX.fullmatch(key):
        raise ValueError("Invalid job key")
    return key


def validate_schedule_job_key(config: dict, job_key: str) -> str:
    key = _validate_job_key_text(job_key)
    if key == "restore_test":
        return key
    if key not in _known_job_keys(config):
        raise ValueError(f"Unknown job key: {key}")
    return key


def _known_job_keys(config: dict) -> set[str]:
    try:
        from jobs_api import discover_jobs, resolve_data_root, resolve_scripts_dir
        scripts_dir = resolve_scripts_dir(config)
        data_root = resolve_data_root(config)
        return {str(j.key).strip() for j in discover_jobs(scripts_dir, data_root) if str(j.key).strip()}
    except Exception:
        return set()


def _validate_port(raw: str) -> int:
    try:
        port = int(str(raw).strip())
    except (TypeError, ValueError):
        raise ValueError("Invalid UI port")
    if port < 1 or port > 65535:
        raise ValueError("Invalid UI port")
    return port


def _build_schedule_command(url: str, body: str, token_file: str) -> str:
    script = (
        f"token_file={shlex.quote(token_file)}; "
        f"token=$(cat \"$token_file\" 2>/dev/null); "
        f"exec curl -s -X POST {shlex.quote(url)} "
        f"-H \"X-API-Token: $token\" "
        f"-H {shlex.quote('Content-Type: application/json')} "
        f"--data-binary {shlex.quote(body)}"
    )
    return f"/bin/sh -c {shlex.quote(script)}"
