#!/usr/bin/env python3
"""
api/wizard_runner.py - Scriptless Runner fuer Wizard-Jobs (Phase 4)
"""

from __future__ import annotations

import json
import fcntl
import logging
import os
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from smb_protocol import build_smb_mount_options, classify_smb_mount_error, sanitize_smb_error


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
BORG_BUNDLE_DIR = ROOT_DIR / "runtime" / "bin" / "borg"
BORG_BUNDLE_PLAIN = BORG_BUNDLE_DIR / "borg"
BORG_BUNDLE_VERSIONED = BORG_BUNDLE_DIR / "borg-linux-glibc231-x86_64-1.4.5"
BORG_TMP_BIN = Path("/tmp/borg")


def _ensure_runtime_import_paths(backup_scripts_dir: Path) -> None:
    """Prefer the installed plugin runtime while keeping data-root fallbacks."""
    plugin_runtime = ROOT_DIR / "runtime"
    for path in (backup_scripts_dir, ROOT_DIR, plugin_runtime, plugin_runtime / "lib"):
        raw = str(path)
        while raw in sys.path:
            sys.path.remove(raw)
        sys.path.insert(0, raw)



def _env_flag(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    raw = str(value).strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return default


def _setup_stdout_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )


def _setup_full_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    captured = os.environ.get("BORG_UI_CAPTURE_LOG", "")
    handlers = [logging.StreamHandler(sys.stdout)]
    if not captured or Path(captured) != log_file:
        handlers.insert(0, logging.FileHandler(log_file))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
        force=True,
    )


def _ensure_borg_available() -> str:
    """
    Ensure `borg` is resolvable for subprocess calls in this runner.
    Returns resolved executable path (for logging).
    """
    found = shutil.which("borg")
    if found:
        return found

    checked = []
    for candidate in (BORG_BUNDLE_PLAIN, BORG_BUNDLE_VERSIONED):
        try:
            checked.append(str(candidate))
            if candidate.is_file():
                try:
                    candidate.chmod(0o755)
                except Exception:
                    # Continue with copy fallback below.
                    pass
            if candidate.is_file() and os.access(candidate, os.X_OK):
                # If binary already named "borg", PATH prepend is enough.
                if candidate.name == "borg":
                    bundle_path = str(candidate.parent)
                    os.environ["PATH"] = f"{bundle_path}:{os.environ.get('PATH', '')}".strip(":")
                    found = shutil.which("borg")
                    if found:
                        return found
                # If only versioned binary exists, copy to /tmp/borg alias.
                else:
                    try:
                        shutil.copy2(candidate, BORG_TMP_BIN)
                        BORG_TMP_BIN.chmod(0o755)
                        if os.access(BORG_TMP_BIN, os.X_OK):
                            os.environ["PATH"] = f"/tmp:{os.environ.get('PATH', '')}".strip(":")
                            found = shutil.which("borg")
                            if found:
                                return found
                    except Exception:
                        pass
            # Fallback: copy bundled binary to /tmp and chmod there.
            if candidate.is_file():
                try:
                    shutil.copy2(candidate, BORG_TMP_BIN)
                    BORG_TMP_BIN.chmod(0o755)
                    if os.access(BORG_TMP_BIN, os.X_OK):
                        os.environ["PATH"] = f"/tmp:{os.environ.get('PATH', '')}".strip(":")
                        found = shutil.which("borg")
                        if found:
                            return found
                except Exception:
                    pass
        except Exception:
            continue

    raise FileNotFoundError(
        "borg command not found "
        f"(neither in PATH nor runtime/bin/borg). checked={checked} uid={os.geteuid()}"
    )


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class ResourceLockSet:
    def __init__(
        self,
        lock_dir: Path,
        job_key: str,
        ttl_seconds: int = 7200,
        grace_seconds: int = 60,
        heartbeat_seconds: int = 20,
        log_file: str = "",
        run_id: str = "",
        operation: str = "backup",
        file_activity: bool = False,
    ) -> None:
        self.lock_dir = lock_dir
        self.job_key = job_key
        self.ttl_seconds = ttl_seconds
        self.grace_seconds = grace_seconds
        self.heartbeat_seconds = heartbeat_seconds
        self.log_file = str(log_file or "").strip()
        self.run_id = str(run_id or "").strip()
        self.operation = str(operation or "backup").strip().lower() or "backup"
        self.file_activity = file_activity
        self._activity_state = ""
        self._metadata_lock = threading.Lock()
        self._owned: list[Path] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._host = socket.gethostname()

    def _lock_path(self, resource: str) -> Path:
        safe = resource.replace("/", "_").replace(":", "_").replace(" ", "_")
        return self.lock_dir / f"{safe}.lock.json"

    def _payload(self, resource: str) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        payload = {
            "resource": resource,
            "job_key": self.job_key,
            "pid": os.getpid(),
            "host": self._host,
            "operation": self.operation,
            "started_at": now,
            "updated_at": now,
            "ttl_seconds": self.ttl_seconds,
        }
        if self._activity_state:
            payload["activity_state"] = self._activity_state
        if self.log_file:
            payload["log_file"] = self.log_file
        if self.run_id:
            payload["run_id"] = self.run_id
        if self.file_activity:
            payload["file_activity"] = True
        return payload

    def _write_new(self, path: Path, payload: dict) -> bool:
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        try:
            fd = os.open(path, flags, 0o644)
        except FileExistsError:
            return False
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
                f.write("\n")
        except Exception:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return True

    def _read_lock(self, path: Path) -> dict:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _is_stale(self, lock_data: dict) -> bool:
        pid = int(lock_data.get("pid") or 0)
        if _pid_alive(pid):
            return False
        updated = str(lock_data.get("updated_at") or "")
        if not updated:
            return True
        try:
            updated_dt = datetime.fromisoformat(updated.replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - updated_dt).total_seconds()
            return age > self.grace_seconds
        except Exception:
            return True

    def acquire(self, resources: list[str]) -> tuple[bool, str]:
        self.lock_dir.mkdir(parents=True, exist_ok=True)
        # Serialize only lock acquisition/recovery, never the operation itself.
        # Another starter must not treat a newly created, not-yet-written file
        # as a corrupt stale lock and remove it.
        with (self.lock_dir / ".acquire.guard").open("a") as guard:
            fcntl.flock(guard, fcntl.LOCK_EX)
            return self._acquire_locked(resources)

    def _acquire_locked(self, resources: list[str]) -> tuple[bool, str]:
        for resource in resources:
            path = self._lock_path(resource)
            payload = self._payload(resource)
            if self._write_new(path, payload):
                self._owned.append(path)
                continue

            lock_data = self._read_lock(path)
            if self._is_stale(lock_data):
                old_job = lock_data.get("job_key", "?")
                old_pid = lock_data.get("pid", "?")
                logging.warning(
                    "stale lock recovered: %s (job=%s pid=%s)",
                    resource, old_job, old_pid,
                )
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
                if self._write_new(path, payload):
                    self._owned.append(path)
                    continue

            operation = str(lock_data.get("operation") or "backup").strip().lower()
            run_id = str(lock_data.get("run_id") or "").strip()
            holder = lock_data.get("job_key", "unknown")
            if operation and operation != "backup" and run_id:
                holder = f"{operation} {run_id}"
            self.release()
            return False, f"resource locked by {holder} ({resource})"

        self._start_heartbeat()
        return True, ""

    def set_activity_state(self, state: str) -> None:
        """Publish running/waiting state on owned locks, or seed future locks.

        Invalid states raise ValueError. Updates are atomic per file and serialized
        with the heartbeat; filesystem errors are best effort, as for heartbeats.
        This metadata does not acquire, release or change any resource lock.
        """
        if state not in {"running", "waiting"}:
            raise ValueError("Unsupported activity state")
        with self._metadata_lock:
            self._activity_state = state
            self._refresh_owned_metadata()

    def _refresh_owned_metadata(self) -> None:
        """Refresh owned lock timestamps/state while holding _metadata_lock.

        Atomically replace each matching PID's metadata; ignore filesystem errors.
        """
        now = datetime.now(timezone.utc).isoformat()
        for path in list(self._owned):
            try:
                data = self._read_lock(path)
                if int(data.get("pid") or 0) != os.getpid():
                    continue
                data["updated_at"] = now
                if self._activity_state:
                    data["activity_state"] = self._activity_state
                temporary = path.with_suffix(f".heartbeat-{os.getpid()}")
                temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                temporary.replace(path)
            except OSError:
                continue

    def _start_heartbeat(self) -> None:
        def _loop() -> None:
            while not self._stop.wait(self.heartbeat_seconds):
                with self._metadata_lock:
                    self._refresh_owned_metadata()

        self._thread = threading.Thread(target=_loop, daemon=True, name=f"lock-heartbeat-{self.job_key}")
        self._thread.start()

    def release(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        for path in list(self._owned):
            try:
                data = self._read_lock(path)
                if int(data.get("pid") or 0) == os.getpid():
                    path.unlink(missing_ok=True)
            except OSError:
                pass
        self._owned.clear()


class SmbMountSession:
    def __init__(self) -> None:
        self.enabled = False
        self.profile_key = ""
        self.mount_path = ""
        self.mounted_by_runner = False
        self.unmount_after_run = True

    def cleanup(self) -> None:
        """Unmount runner-owned shares; raise on failure so the job cannot report success."""
        if not self.enabled or not self.mounted_by_runner or not self.mount_path or not self.unmount_after_run:
            return
        try:
            result = subprocess.run(["umount", self.mount_path], capture_output=True, text=True, timeout=15, check=False)
            if result.returncode:
                raise RuntimeError("Unmount returned a nonzero exit code")
            self.mounted_by_runner = False
            logging.info("SMB unmount completed: %s", self.mount_path)
        except Exception as exc:
            logging.warning("SMB unmount failed (%s): %s", self.mount_path, type(exc).__name__)
            raise RuntimeError("Network share cleanup failed") from None


def _load_env_from_job(job_key: str, borg_scripts_dir: Path, backup_scripts_dir: Path) -> tuple[dict, dict]:
    from job_identity import validate_job_id
    job_key = validate_job_id(job_key)
    _ensure_runtime_import_paths(backup_scripts_dir)
    from lib.status import load_config  # type: ignore

    from jobs_api import get_jobs_meta_dirs, resolve_data_root
    data_root = resolve_data_root({"BACKUP_SCRIPTS_DIR": str(backup_scripts_dir), "BORG_SCRIPTS_DIR": str(borg_scripts_dir)})
    meta_path = None
    for meta_dir in get_jobs_meta_dirs(borg_scripts_dir, data_root):
        candidate = meta_dir / f"{job_key}.json"
        if candidate.exists():
            meta_path = candidate
            break
    if meta_path is None:
        raise FileNotFoundError(f"Job metadata file not found: {job_key}")
    from inventory_store import inventory_lock
    from job_exclusions import marker_names, read_file
    with inventory_lock(meta_path.parent.parent):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["exclude_if_present"] = marker_names(meta.get("exclude_if_present"))
        if meta.get("exclude_from"):
            meta["_exclude_file_bytes"] = read_file(meta["exclude_from"], meta_path.parent, job_key)

    from repository_context import resolve_job_repository_context
    repository_context = resolve_job_repository_context(
        {"BACKUP_SCRIPTS_DIR": str(backup_scripts_dir)},
        job_key,
        job=meta,
    )
    storage = repository_context["storage"]
    meta = {
        **meta,
        "_resolved_repository": repository_context["repository"],
        "_resolved_storage": storage,
    }

    env = dict(os.environ)
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    conf_file = backup_scripts_dir / "config" / "backup.conf"
    if conf_file.is_file():
        env.update(load_config(conf_file))

    env["BORG_UI_JOB_KEY"] = job_key
    location = str(repository_context.get("location") or meta.get("location") or "local").strip().lower()
    if location not in {"local", "usb", "smb", "storagebox", "custom"}:
        raise ValueError(f"invalid location in job metadata: {location}")
    if location == "storagebox":
        env["STORAGEBOX_HOST"] = str(storage.get("host", "")).strip()
        env["STORAGEBOX_PORT"] = str(storage.get("port", "23")).strip() or "23"
        env["STORAGEBOX_USER"] = str(storage.get("user", "")).strip()
        env["STORAGEBOX_BASE_PATH"] = str(storage.get("base_path", "/./backup")).strip() or "/./backup"

    cache_base = env.get("GLOBAL_BORG_CACHE_BASE", "/mnt/cache/borg-cache")
    cache_subdir = str(meta["cache_subdir"])
    check_flag_name = str(meta["check_flag_name"])
    if any(not name or Path(name).name != name or name in {".", ".."} for name in (cache_subdir, check_flag_name)):
        raise ValueError("Invalid job cache reference")
    cache_dir = f"{cache_base}/{cache_subdir}"
    from job_identity import job_run_date_tag
    date_tag = job_run_date_tag(os.environ.get("BORG_UI_RUN_ID", ""))
    log_dir = env.get("GLOBAL_LOG_DIR", "/mnt/user/Logs")

    from job_source_paths import normalize_source_paths
    from database_profiles import snapshot_profiles
    meta["_database_profiles"] = snapshot_profiles({"BACKUP_SCRIPTS_DIR": str(data_root)}, meta.get("database_profile_ids"))
    env["BORG_UI_DATABASE_PROFILES"] = "1" if meta["_database_profiles"] else "0"
    source_paths = normalize_source_paths(meta.get("source_paths"), field=f"Job '{job_key}' source_paths", allow_empty=bool(meta["_database_profiles"]))
    exclude_paths = meta.get("exclude_paths") if isinstance(meta.get("exclude_paths"), list) else []

    from job_settings import explicit_job_settings, upload_limit_kib
    meta_compression, meta_ret = explicit_job_settings(meta)
    meta_file_activity = _env_flag(meta.get("file_activity"), default=False)
    # A managed run keeps its start-time option even if the job is edited.
    if os.environ.get("BORG_UI_FILE_ACTIVITY_RUN") in {"0", "1"}:
        meta_file_activity = os.environ["BORG_UI_FILE_ACTIVITY_RUN"] == "1"
    meta_keep_daily = str(meta_ret.get("daily") or "").strip()
    meta_keep_weekly = str(meta_ret.get("weekly") or "").strip()
    meta_keep_monthly = str(meta_ret.get("monthly") or "").strip()
    meta_keep_yearly = str(meta_ret.get("yearly") or "").strip()

    env["JOB_NAME"] = os.environ.get("BORG_UI_JOB_NAME") or str(meta.get("name") or job_key)
    env.setdefault("BACKUP_SCRIPTS_DIR", str(backup_scripts_dir))
    env.pop("BACKUP_TYPE", None)
    env["BACKUP_LOCATION"] = os.environ.get("BORG_UI_JOB_LOCATION") or location
    env.setdefault("DATE_TAG", date_tag)
    env.setdefault("LOG_DIR", log_dir)
    from job_identity import job_log_filename
    env.setdefault("LOG_FILE", str(Path(log_dir) / job_log_filename(
        env["JOB_NAME"], env["BACKUP_LOCATION"], job_key, date_tag,
    )))
    if meta_file_activity and os.environ.get("BORG_UI_CAPTURE_LOG"):
        env["LOG_FILE"] = os.environ["BORG_UI_CAPTURE_LOG"]
        # Retention still applies to saved logs; only this run's writes use RAM.
        env["BORG_UI_RETAINED_LOG"] = os.environ.get("BORG_UI_RETAINED_LOG", "")
    env.setdefault("LOG_RETENTION_DAYS", env.get("GLOBAL_LOG_RETENTION_DAYS", "30"))
    env["BORG_REPO"] = str(repository_context["repository_path"])
    # Storagebox compatibility: if ssh repo URI misses user component, inject STORAGEBOX_USER.
    repo_uri = str(env.get("BORG_REPO", "") or "").strip()
    storagebox_user = str(env.get("STORAGEBOX_USER", "") or "").strip()
    if location == "storagebox" and repo_uri.startswith("ssh://") and storagebox_user:
        parts = urlsplit(repo_uri)
        netloc = parts.netloc or ""
        if "@" not in netloc and netloc:
            env["BORG_REPO"] = urlunsplit((parts.scheme, f"{storagebox_user}@{netloc}", parts.path, parts.query, parts.fragment))
            logging.info("Storage Box repository URI has no user; using STORAGEBOX_USER=%s", storagebox_user)
    env["BORG_COMPRESSION"] = meta_compression
    env["BORG_UPLOAD_RATELIMIT"] = str(upload_limit_kib(meta) if location == "storagebox" else 0)
    env["BORG_FILE_ACTIVITY"] = "1" if meta_file_activity else "0"
    env.setdefault("BORG_CHECKPOINT_INTERVAL", env.get("GLOBAL_BORG_CHECKPOINT_INTERVAL", "1800"))
    env["BORG_CACHE_DIR"] = cache_dir
    env.setdefault("BORG_CHECK_INTERVAL_DAYS", env.get("GLOBAL_BORG_CHECK_INTERVAL_DAYS", "30"))
    env["BORG_CHECK_FLAG_FILE"] = f"{cache_dir}/{check_flag_name}"
    env["BORG_RETENTION_JSON"] = json.dumps(meta_ret)
    env["BORG_KEEP_DAILY"] = meta_keep_daily
    env["BORG_KEEP_WEEKLY"] = meta_keep_weekly
    env["BORG_KEEP_MONTHLY"] = meta_keep_monthly
    env["BORG_KEEP_YEARLY"] = meta_keep_yearly
    env.setdefault("LOCK_FILE", f"{env.get('LOCK_FILE_DIR', '/var/run')}/borg-backup-{job_key}.lock")
    env["BACKUP_PATHS_JSON"] = json.dumps(source_paths, ensure_ascii=False)
    env["BACKUP_EXCLUDE_PATHS_JSON"] = json.dumps(
        [str(path).strip() for path in exclude_paths if str(path).strip()],
        ensure_ascii=False,
    )
    env.setdefault("STATUS_DIR_OVERRIDE", env.get("STATUS_DIR", "/mnt/user/backup-status"))
    from borg_environment import UNKNOWN_UNENCRYPTED, apply_borg_environment

    env = apply_borg_environment(
        env, {"BACKUP_SCRIPTS_DIR": str(data_root)},
        encryption=repository_context.get("encryption", ""),
    )

    repo = env.get("BORG_REPO", "")
    from borg_ssh import configure_borg_ssh

    configure_borg_ssh(env, storage, repo)

    pass_file = str(repository_context.get("passphrase_ref") or "").strip()
    if repository_context.get("encryption") != "none":
        os.environ["BORG_PASSCOMMAND"] = f"cat {shlex.quote(pass_file)}"
    else:
        os.environ.pop("BORG_PASSCOMMAND", None)

    os.environ["BORG_REPO"] = env["BORG_REPO"]
    os.environ["BORG_CACHE_DIR"] = env["BORG_CACHE_DIR"]
    os.environ["BORG_KEYS_DIR"] = env["BORG_KEYS_DIR"]
    os.environ["BORG_SECURITY_DIR"] = env["BORG_SECURITY_DIR"]
    os.environ.pop(UNKNOWN_UNENCRYPTED, None)
    if UNKNOWN_UNENCRYPTED in env:
        os.environ[UNKNOWN_UNENCRYPTED] = env[UNKNOWN_UNENCRYPTED]
    os.environ["BORG_SCRIPT_DIR"] = str(backup_scripts_dir)
    os.environ["LC_ALL"] = "C"
    os.environ["LANG"] = "C"
    if env.get("BORG_RSH"):
        os.environ["BORG_RSH"] = str(env["BORG_RSH"])

    return env, meta


def _is_smb_mounted(mount_path: str) -> bool:
    if not mount_path:
        return False
    try:
        proc = subprocess.run(
            ["findmnt", "-T", mount_path, "-n", "-o", "FSTYPE"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        fs = (proc.stdout or "").strip().lower()
        return proc.returncode == 0 and fs in {"cifs", "smb3", "smbfs"}
    except Exception:
        return False


def _ensure_smb_mount(env: dict, meta: dict) -> SmbMountSession:
    sess = SmbMountSession()
    location = str(meta.get("location") or "").strip().lower()
    if location != "smb":
        return sess
    if not bool(meta.get("mount_before_run", True)):
        logging.info("SMB mount before run is disabled (mount_before_run=false)")
        return sess

    storage = meta.get("_resolved_storage") if isinstance(meta.get("_resolved_storage"), dict) else {}
    profile_key = str(storage.get("profile_key") or storage.get("storage_key") or "").strip()
    server = str(storage.get("server", "")).strip()
    share = str(storage.get("share", "")).strip().lstrip("/")
    mount_path = str(storage.get("mount_path") or storage.get("base_path") or "").strip()
    username = str(storage.get("username", "")).strip()
    password_file = str(storage.get("password_file", "")).strip()
    if not server or not share or not mount_path or not username or not password_file:
        raise ValueError(f"SMB storage target is incomplete: {profile_key}")

    mp = Path(mount_path)
    mp.mkdir(parents=True, exist_ok=True)
    sess.enabled = True
    sess.profile_key = profile_key
    sess.mount_path = mount_path
    sess.unmount_after_run = bool(meta.get("unmount_after_run", True)) and not bool(storage.get("keep_mounted", False))

    if _is_smb_mounted(mount_path):
        logging.info("SMB is already mounted: %s", mount_path)
        return sess

    src = f"//{server}/{share}"
    opts = build_smb_mount_options(storage, password_file)

    cmd = ["mount", "-t", "cifs", src, mount_path, "-o", ",".join(opts)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    if res.returncode != 0:
        technical = sanitize_smb_error(res.stderr or res.stdout or "SMB mount failed")
        _code, hint = classify_smb_mount_error(technical)
        raise RuntimeError(f"{hint} Technical details: {technical}")
    sess.mounted_by_runner = True
    logging.info("SMB mount succeeded: %s -> %s", src, mount_path)
    return sess


def _runtime_control_enabled_for_lock(meta: dict, kind: str) -> bool:
    raw = meta.get(f"{kind}_control") if isinstance(meta.get(f"{kind}_control"), dict) else {}
    features = meta.get("features") if isinstance(meta.get("features"), dict) else {}
    allowed_modes = {"all", "selected", "none"}
    if kind == "docker":
        allowed_modes.add("except_selected")
    mode = str(raw.get("mode") or "").strip().lower()
    if mode in allowed_modes:
        return mode != "none"
    return bool(features.get(kind, False))


def _build_resources(env: dict, meta: dict) -> list[str]:
    resources = [f"repo:{env.get('BORG_REPO', '')}"]
    location = str(meta.get("location") or "").strip().lower()
    if location == "smb":
        storage = meta.get("_resolved_storage") if isinstance(meta.get("_resolved_storage"), dict) else {}
        smb_key = str(storage.get("profile_key") or "").strip()
        if smb_key:
            resources.append(f"smb-mount:{smb_key}")
    if _runtime_control_enabled_for_lock(meta, "docker") or meta.get("database_profile_ids"):
        resources.append("docker-control")
    if _runtime_control_enabled_for_lock(meta, "vm"):
        resources.append("vm-control")
    return resources


def _runtime_control(meta: dict, kind: str) -> dict:
    raw = meta.get(f"{kind}_control") if isinstance(meta.get(f"{kind}_control"), dict) else {}
    features = meta.get("features") if isinstance(meta.get("features"), dict) else {}
    allowed_modes = {"all", "selected", "none"}
    if kind == "docker":
        allowed_modes.add("except_selected")
    mode = str(raw.get("mode") or "").strip().lower()
    if mode not in allowed_modes:
        mode = "all" if bool(features.get(kind, False)) else "none"
    def unique_names(key: str) -> list[str]:
        values = raw.get(key) if isinstance(raw.get(key), list) else []
        return list(dict.fromkeys(name for name in (str(item or "").strip() for item in values) if name))

    selected = unique_names("selected") if mode in {"selected", "except_selected"} else []
    return {"mode": mode, "selected": selected,
            **({"force_stop": raw.get("force_stop") is True} if kind == "vm" else {}),
            **({"order": unique_names("order") if mode != "none" else []} if kind == "docker" else {})}


def _resolve_usb_mount_path(meta: dict, backup_scripts_dir: Path) -> str:
    location = str(meta.get("location") or "").strip().lower()
    if location != "usb":
        return ""
    storage = meta.get("_resolved_storage") if isinstance(meta.get("_resolved_storage"), dict) else {}
    return str(storage.get("mount_path") or storage.get("base_path") or "").strip()


def main() -> int:
    _setup_stdout_logging()

    job_key = os.environ.get("BORG_UI_JOB_KEY", "").strip()
    run_id = os.environ.get("BORG_UI_RUN_ID", "").strip() or (
        f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{os.getpid()}"
    )
    borg_scripts_dir_raw = os.environ.get("BORG_UI_BORG_SCRIPTS_DIR", "").strip()
    backup_scripts_dir_raw = os.environ.get("BORG_SCRIPT_DIR", "").strip()
    if not job_key:
        logging.error("BORG_UI_JOB_KEY is missing")
        return 2
    if not borg_scripts_dir_raw or not backup_scripts_dir_raw:
        logging.error("Runner context is missing (BORG_UI_BORG_SCRIPTS_DIR / BORG_SCRIPT_DIR)")
        return 2

    from job_control import JobControl
    from database_profiles import DatabaseError

    control = JobControl(job_key, run_id)

    def set_phase(phase: str) -> None:
        recovery_phase = phase in {"recovering_docker", "recovering_vms", "unmounting", "post_script"}
        stopping_phase = phase in {"stopping_docker", "stopping_vms"}
        message_key = ""
        if phase == "stopping_docker":
            message_key = "jobs.cancelPendingDocker"
        elif phase == "stopping_vms":
            message_key = "jobs.cancelPendingVm"
        elif recovery_phase:
            message_key = "jobs.cancelUnavailableRecovery"
        control.update_phase(
            phase,
            cancel_allowed=not recovery_phase,
            cancellation_deferred=stopping_phase,
            message_key=message_key,
        )

    set_phase("preparing")

    borg_scripts_dir = Path(borg_scripts_dir_raw)
    backup_scripts_dir = Path(backup_scripts_dir_raw)
    try:
        borg_bin = _ensure_borg_available()
        logging.info("BorgBackup executable: %s", borg_bin)
        from python_runtime_info import runtime_log_line
        logging.info("%s", runtime_log_line())
        env, meta = _load_env_from_job(job_key, borg_scripts_dir, backup_scripts_dir)
    except Exception as exc:
        logging.error("Loading job failed: %s", exc)
        control.update_phase("failed", cancel_allowed=False, finished=True, exit_code=2)
        return 2

    _ensure_runtime_import_paths(backup_scripts_dir)
    from lib.backup_job import (  # type: ignore
        BackupJob,
        BackupJobConfig,
        RequiredSourcePathsMissing,
        UsbMountAccessError,
    )
    from lib.borg_runner import BorgConfig, BorgRunner, borg_job_exit_code, parse_borg_stats  # type: ignore
    from lib.notifications import MailConfig  # type: ignore
    from lib.docker_manager import DockerConfig, DockerInventoryError, DockerManager  # type: ignore
    from lib.vm_manager import VmConfig, VmManager, VmShutdownError  # type: ignore

    job_config = BackupJobConfig.from_config(env)
    _setup_full_logging(job_config.log_file)
    os.environ["BORG_UI_GROUP_LOG_FILE"] = str(job_config.retained_log_file or job_config.log_file)
    if job_config.retained_log_file:
        # Also avoid including the active log if a source covers /run itself.
        job_config.exclude_paths.append(job_config.log_file.parent)
    from lifecycle_log import emit_lifecycle
    borg_config = BorgConfig.from_config(env)
    from lib.job_workflow import JobWorkflow
    workflow = JobWorkflow.configured(
        hooks=meta.get("hooks"), docker=_runtime_control(meta, "docker")["mode"] != "none",
        vms=_runtime_control(meta, "vm")["mode"] != "none",
        prune=BorgRunner(borg_config).retention().get("mode") != "all", controller=control,
        databases=bool(meta.get("_database_profiles")),
    )
    mail_config = MailConfig.from_config(env)

    data_root = Path(str(env.get("BACKUP_SCRIPTS_DIR") or backup_scripts_dir))
    if data_root.name == "scripts":
        data_root = data_root.parent
    lock_dir = Path(env.get("BORG_RESOURCE_LOCK_DIR", str(data_root / "locks")))
    ttl_seconds = int(env.get("BORG_RESOURCE_LOCK_TTL_SECONDS", "7200") or "7200")
    grace_seconds = int(env.get("BORG_RESOURCE_LOCK_GRACE_SECONDS", "60") or "60")
    heartbeat_seconds = int(env.get("BORG_RESOURCE_LOCK_HEARTBEAT_SECONDS", "20") or "20")

    lock_set = ResourceLockSet(
        lock_dir=lock_dir,
        job_key=job_key,
        ttl_seconds=ttl_seconds,
        grace_seconds=grace_seconds,
        heartbeat_seconds=heartbeat_seconds,
        log_file=str(env.get("LOG_FILE") or ""),
        run_id=run_id,
        file_activity=borg_config.file_activity,
    )
    resources = _build_resources(env, meta)
    ok, reason = lock_set.acquire(resources)
    if not ok:
        skipped_job = BackupJob(job_config, mail_config=mail_config, notification_config=env)
        skipped_job.workflow = workflow
        workflow.finalize("not_run")
        skipped_job.record_prestart_skip(reason)
        logging.warning("Job is being skipped: %s", reason)
        control.update_phase("skipped", cancel_allowed=False, finished=True, exit_code=2)
        return 2
    emit_lifecycle(
        "JOB",
        "process_started",
        request_id=os.environ.get("BORG_UI_REQUEST_ID", ""),
        source=os.environ.get("BORG_UI_REQUEST_SOURCE", "manual"),
        actor=os.environ.get("BORG_UI_REQUEST_ACTOR", ""),
        job_key=job_key,
        run_id=run_id,
        pid=os.getpid(),
        log_file=str(job_config.log_file),
        status_dir=str(job_config.status_dir),
    )

    from job_scripts import snapshot_hooks, run_hook
    smb_session = SmbMountSession()
    result_code = 2
    exclusion_temp = None
    cleanup_done = False
    job = None
    hooks = {"post_when": "success"}
    scripts = {}

    def cover_scheduled_run():
        """Credit the server-validated slot only after successful backup and cleanup."""
        from schedule_api import record_early_backup
        try:
            offer = json.loads(os.environ["BORG_UI_EARLY_RUN"])
            if record_early_backup({"BACKUP_SCRIPTS_DIR": str(backup_scripts_dir)}, job_key, offer):
                logging.info("Successful manual backup covers scheduled run %s", offer["at"])
            else:
                logging.info("Schedule changed, leaving scheduled runs unchanged")
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            logging.warning("Could not save early backup completion. The scheduled run remains active.")

    early = os.environ.get("BORG_UI_REQUEST_SOURCE") == "manual" and os.environ.get("BORG_UI_EARLY_RUN")

    def complete_job(job):
        """Finish resource cleanup and Post before persisting the overall result."""
        nonlocal cleanup_done, exclusion_temp
        job.prepare_completion()
        if exclusion_temp is not None:
            try:
                exclusion_temp.cleanup()
            except OSError:
                logging.warning("Could not remove the temporary exclusion file")
            exclusion_temp = None
        set_phase("unmounting")
        try:
            smb_session.cleanup()
        except Exception:
            job.set_result(2, job._borg_stats, "Network share cleanup failed.")
            raise
        finally:
            cleanup_done = True
            if "post" in scripts and (hooks["post_when"] == "always" or
                    (job.exit_code < 2 and not job._skip_finish)):
                set_phase("post_script")
                outcome = "skipped" if job._skip_finish else (
                    "cancelled" if job._cancelled else
                    "success" if job.exit_code == 0 else "warning" if job.exit_code == 1 else "failed")
                with workflow.track("post_script"):
                    job.record_hook_result("post", run_hook(scripts["post"], "post", job_key, result=outcome))
            elif workflow.get("post_script") is not None:
                workflow.update("post_script", status="skipped", reason="post_condition")

    database_results = []

    def execute_backup(job):
        """Run backup and maintenance, persisting all DB proofs before local cleanup.

        Cleanup failures propagate and skip maintenance; runtime recovery remains
        the enclosing job context's responsibility.
        """
        nonlocal exclusion_temp, database_results
        set_phase("preparing")
        borg_config.exclude_if_present = meta.get("exclude_if_present", [])
        if meta.get("exclude_from"):
            import tempfile
            exclusion_temp = tempfile.TemporaryDirectory(prefix="bbui-exclusions-")
            pattern_file = Path(exclusion_temp.name) / "exclude.txt"
            pattern_file.write_bytes(meta["_exclude_file_bytes"])
            pattern_file.chmod(0o600)
            borg_config.exclude_from = str(pattern_file)
            logging.info("Exclusion file: %s; SHA-256 %s", meta["exclude_from"]["original_name"], meta["exclude_from"]["sha256"])
        if control.is_cancel_requested():
            job.set_cancelled()
            result_code = 130
            return result_code
        if abort_on_parity:
            logging.info("Parity check enabled (ABORT_ON_PARITY_CHECK=true)")
            job.check_parity()
        else:
            logging.info("Parity check disabled (ABORT_ON_PARITY_CHECK=false)")
        usb_mount_path = _resolve_usb_mount_path(meta, backup_scripts_dir)
        if usb_mount_path:
            logging.info("USB mount check enabled: %s", usb_mount_path)
            job.check_usb_mount(Path(usb_mount_path))
        job.check_prerequisites()
        job.cleanup_old_logs()
        if control.is_cancel_requested():
            job.set_cancelled()
            result_code = 130
            return result_code
        if meta.get("_database_profiles"):
            from database_backup import export_profiles, validate_sources, borg_artifact_paths
            validate_sources(meta["_database_profiles"], job_config.backup_paths)
            logging.info("Database backup phase started: %d profile(s); exports run before Docker/VM shutdown and Borg backup", len(meta["_database_profiles"]))
            set_phase("database_backup")
            with workflow.track("database_backup"):
                database_results = export_profiles(
                    {"BACKUP_SCRIPTS_DIR": str(data_root)}, meta["_database_profiles"], job_key, run_id,
                    control.is_cancel_requested,
                    progress=lambda result: workflow.update("database_backup", details={"results": database_results}),
                    results=database_results,
                )
                workflow.update("database_backup", details={"results": database_results})
            job_config.backup_paths.extend(borg_artifact_paths(database_results))
        if docker_mgr is not None:
            set_phase("stopping_docker")
            selected = docker_control["selected"]
            if docker_control["mode"] == "selected":
                job.stop_docker(selected)
            elif docker_control["mode"] == "except_selected":
                job.stop_docker(exclude_names=selected)
            else:
                job.stop_docker()
            if control.is_cancel_requested():
                logging.info("Cancellation requested; Docker stop completed and recovery starts now")
                job.set_cancelled()
                result_code = 130
                return result_code
        if vm_mgr is not None:
            set_phase("stopping_vms")
            selected = vm_control["selected"] if vm_control["mode"] == "selected" else None
            job.shutdown_vms(selected)
            if control.is_cancel_requested():
                logging.info("Cancellation requested; VM shutdown completed and recovery starts now")
                job.set_cancelled()
                result_code = 130
                return result_code

        runner = BorgRunner(
            borg_config,
            process_controller=control,
            phase_callback=set_phase,
            workflow=workflow,
        )
        job.borg_steps = runner.steps
        database_archive = archive_prefix + "-" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") if database_results else None
        create_options = {"archive_name": database_archive} if database_archive else {}
        raw_create_exit = runner.create(
            job_config.backup_paths,
            archive_prefix,
            exclude_paths=job_config.exclude_paths,
            **create_options,
        )
        job.backup_exit_code = raw_create_exit
        create_exit = borg_job_exit_code(raw_create_exit)
        if create_exit < 2:
            job.set_result(create_exit, parse_borg_stats(job_config.log_file))
        if control.is_cancel_requested():
            job.set_cancelled()
            result_code = 130
            return result_code
        if create_exit >= 2:
            job.set_result(create_exit, final_msg=f"borg create failed (exit {raw_create_exit})")
            result_code = create_exit
            return result_code

        job.recover_runtime()
        if database_results:
            from database_backup import verify_archive, cleanup_run, write_manifest
            try:
                logging.info("Database backup: verifying exported files in the Borg archive")
                verify_archive(borg_config.repo, database_archive, database_results, control.is_cancel_requested)
                logging.info("Database backup: exported files verified in the Borg archive (not a database restore test)")
                workflow.update("database_backup", details={"results": database_results})
                # Persist every archive proof before a cleanup can abort the job.
                for result in database_results:
                    write_manifest(result)
                for result, profile in zip(database_results, meta["_database_profiles"]):
                    if create_exit == 0 and profile['retention'] == 'after_archive':
                        logging.info("Database backup: automatic local cleanup started for profile %s", profile['id'])
                        try:
                            cleanup_run(result, profile, verified=True)
                        except Exception:
                            logging.error("Database backup: automatic local cleanup failed for profile %s; archive readback succeeded", profile['id'])
                            raise
                        logging.info("Database backup: automatic local cleanup completed for profile %s", profile['id'])
            except Exception:
                workflow.update("database_backup", status="error")
                raise
        if control.is_cancel_requested():
            job.set_cancelled()
            result_code = 130
            return result_code

        maint_exit = runner.maintenance(archive_prefix=archive_prefix)
        if control.is_cancel_requested():
            job.set_cancelled()
            result_code = 130
            return result_code
        exit_code = max(create_exit, maint_exit)
        job.set_result(exit_code, parse_borg_stats(job_config.log_file))
        result_code = exit_code
        return result_code

    try:
        docker_mgr = None
        vm_mgr = None
        docker_control = _runtime_control(meta, "docker")
        vm_control = _runtime_control(meta, "vm")
        if docker_control["mode"] != "none":
            docker_config = DockerConfig.from_config(env)
            docker_config.start_order = docker_control["order"]
            if docker_config.start_order:
                logging.info("Docker start order: %s", " -> ".join(docker_config.start_order))
            docker_mgr = DockerManager(docker_config)
        if vm_control["mode"] != "none":
            vm_config = VmConfig.from_config(env)
            vm_config.force_stop = vm_control.get("force_stop") is True
            vm_mgr = VmManager(vm_config)
        from archive_prefix import archive_prefix_from_metadata
        archive_prefix = archive_prefix_from_metadata(meta)
        abort_on_parity = _env_flag(env.get("ABORT_ON_PARITY_CHECK"), default=True)
        with BackupJob(
            job_config, docker_manager=docker_mgr, vm_manager=vm_mgr,
            mail_config=mail_config, notification_config=env,
            phase_callback=set_phase, completion_callback=complete_job,
            success_callback=cover_scheduled_run if early else None,
        ) as job:
            job.workflow = workflow
            if "docker-control" in resources:
                from database_backup import reconcile_operations
                reconcile_operations({"BACKUP_SCRIPTS_DIR": str(data_root)})
            hooks, scripts = snapshot_hooks({"BACKUP_SCRIPTS_DIR": str(data_root)}, meta.get("hooks"))
            if control.is_cancel_requested():
                job.set_cancelled()
            else:
                if "pre" in scripts:
                    set_phase("pre_script")
                    with workflow.track("pre_script"):
                        job.record_hook_result("pre", run_hook(scripts["pre"], "pre", job_key,
                                                               cancelled=control.is_cancel_requested))
                pre_ok = "pre" not in scripts or job.hook_results["pre"]["status"] == "success"
                if pre_ok and not control.is_cancel_requested():
                    set_phase("mounting")
                    smb_session = _ensure_smb_mount(env, meta)
                    try:
                        execute_backup(job)
                    except DatabaseError as exc:
                        workflow.update("database_backup", status="interrupted" if exc.reason == "cancelled" else "error",
                                        details={"results": database_results, "error_code": exc.api_code})
                        if exc.reason == "cancelled":
                            job.set_cancelled()
                        else:
                            job.set_result(2, final_msg=exc.api_code)
                elif control.is_cancel_requested():
                    job.set_cancelled()
        result_code = job.exit_code
        return result_code
    except SystemExit as exc:
        result_code = job.exit_code if exc.code == 0 else 2
        return result_code
    except DatabaseError as exc:
        logging.error("%s", exc.api_code)
        if exc.reason == "cancelled" and job is not None:
            job.set_cancelled()
            result_code = 130
            return 130
        result_code = 2
        return 2
    except (RequiredSourcePathsMissing, UsbMountAccessError, VmShutdownError, DockerInventoryError):
        result_code = 2
        return 2
    except Exception:
        result_code = 2
        raise
    finally:
        from database_backup import close_results
        close_results(database_results)
        try:
            if not cleanup_done:
                if exclusion_temp is not None:
                    exclusion_temp.cleanup()
                set_phase("unmounting")
                smb_session.cleanup()
        finally:
            try:
                lock_set.release()
            finally:
                terminal_phase = "cancelled" if result_code == 130 else (
                    "skipped" if job is not None and job._skip_finish else
                    "completed" if result_code < 2 else "failed")
                workflow.finalize("after_cancel" if result_code == 130 else "not_run")
                control.update_phase(terminal_phase, cancel_allowed=False, finished=True, exit_code=result_code)


if __name__ == "__main__":
    sys.exit(main())
