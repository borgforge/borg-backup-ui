"""
lib/backup_job.py - Borg Backup Job Infrastruktur
Version: 1.0.0

Ersetzt die Job-Infrastruktur aus lib/borg-common.sh:
- EXIT-Trap (cleanup_exit L520) → BackupJob.__exit__
- ERR-Trap (error_handler L589)  → Exception-Handling in __exit__
- validate_prerequisites() L190  → check_prerequisites()
- check_usb_mount() L85          → check_usb_mount()
- check_parity_status() L141     → check_parity()
- cleanup_old_logs() L605        → cleanup_old_logs()
- save_backup_status() L716      → _save_status() + BackupStatus.save()

Verbesserungen gegenüber Bash:
- Context Manager ersetzt EXIT/ERR-Traps (kein globaler Zustand)
- SystemExit(0) für Skip-Szenarien (USB/Parity) – sauber aus __exit__ erkennbar
- JSON-Escaping via json.dumps (kein manuelles String-Escaping)
- Repository-Größe via strukturiertem JSON-Parser statt grep -oP

Nur Python Standard-Library: dataclasses, datetime, json, logging, os,
                              pathlib, re, shutil, subprocess, time
"""

from __future__ import annotations

import json
import fcntl
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from lib.docker_manager import DockerManager, DockerStopResult
    from lib.vm_manager import VmManager, VmShutdownResult
    from lib.borg_runner import BorgStats
    from lib.notifications import MailConfig

from .borg_exec_log import BorgExecutionLog
from .docker_manager import DockerInventoryError
from .vm_manager import VmShutdownError
from .job_workflow import tracked_runtime_step

logger = logging.getLogger(__name__)

_HR = "━" * 80
REQUIRED_SOURCE_PATHS_MISSING = "required_source_paths_missing"
RUNTIME_RECOVERY_FAILED = "runtime_recovery_failed"
USER_CANCELLED = "user_cancelled"
USB_MOUNT_ACCESS_FAILED = "usb_mount_access_failed"
_RUNTIME_PREPARATION_FAILURES = {DockerInventoryError.failure_code, VmShutdownError.failure_code}


class RuntimeRestartError(RuntimeError):
    """A workload manager reported an incomplete restart after recording recovery.

    The message identifies affected workloads. Unexpected execution or recovery
    persistence errors must propagate as their original exception instead.
    """


def _path_uses_symlink(path: Path) -> bool:
    current = Path(path.anchor or "/")
    for part in path.parts[1:]:
        current = current / part
        try:
            if current.is_symlink():
                return True
        except OSError:
            return False
    return False


def _resolve_path_for_borg(path: Path) -> Path:
    try:
        if _path_uses_symlink(path):
            return path.resolve(strict=True)
    except OSError:
        return path
    return path


def _resolve_exclude_path_for_borg(
    path: Path,
    source_mappings: list[tuple[Path, Path]],
) -> Path:
    for original, resolved in source_mappings:
        if original == resolved:
            continue
        try:
            return resolved / path.relative_to(original)
        except ValueError:
            continue
    return _resolve_path_for_borg(path)


class RequiredSourcePathsMissing(RuntimeError):
    """Raised before runtime services or Borg are touched when sources are absent."""

    failure_code = REQUIRED_SOURCE_PATHS_MISSING

    def __init__(self, missing_paths: List[Path]) -> None:
        self.missing_paths = list(missing_paths)
        paths = ", ".join(str(path) for path in self.missing_paths)
        super().__init__(
            "Required backup source path(s) are missing. "
            "The backup was aborted before Docker, VMs, or Borg were changed. "
            f"Missing path(s): {paths}. "
            "Open the job in the Job Wizard and correct or remove the unavailable source path(s)."
        )


class UsbMountAccessError(RuntimeError):
    """USB preflight could not inspect the target; Borg must not be started."""

    failure_code = USB_MOUNT_ACCESS_FAILED

    def __init__(self, mount_path: Path, cause: OSError) -> None:
        super().__init__(
            f"USB drive is not accessible at {mount_path}: {cause}. "
            "Backup was not started. Check the USB connection and mount state."
        )


def _log_section(title: str) -> None:
    logger.info(_HR)
    logger.info("  %s", title)
    logger.info(_HR)


# ---------------------------------------------------------------------------
# Konfiguration
# ---------------------------------------------------------------------------

@dataclass
class BackupJobConfig:
    """
    Konfiguration für einen Backup-Job.

    Alle Werte kommen aus Umgebungsvariablen (identisch zu den Bash-Skripten).

    Beispiel:
        cfg = BackupJobConfig.from_config(os.environ)
        with BackupJob(cfg) as job:
            job.check_prerequisites()
            ...
    """

    job_name: str
    backup_type: str
    backup_location: str
    lock_file: Path
    log_dir: Path
    log_file: Path
    backup_paths: List[Path]
    borg_cache_dir: Path
    date_tag: str
    exclude_paths: List[Path] = field(default_factory=list)
    log_retention_days: int = 30
    status_dir: Path = Path("/mnt/user/backup-status")
    runtime_recovery_file: Path = Path("/boot/config/borg-backup/config/runtime-recovery.json")
    borg_repo: str = ""
    borg_check_flag_file: Optional[Path] = None
    borg_check_interval_days: int = 30
    borg_compression: str = "lz4"
    retention_policy: Optional[dict] = None
    borg_keep_daily: int = 7
    borg_keep_weekly: int = 4
    borg_keep_monthly: int = 6
    borg_keep_yearly: int = 3

    retained_log_file: Optional[Path] = None
    job_id: str = ""

    @classmethod
    def from_config(cls, env: dict) -> "BackupJobConfig":
        """Build job configuration from the runner's environment mapping.

        Requires a canonical job UUID and absolute source paths (or resolved database profiles) in
        ``BACKUP_PATHS_JSON``. Symlinked sources and matching exclusions are
        resolved for Borg. Invalid required fields raise ValueError; malformed
        optional exclusion JSON is ignored with a warning.
        """
        from job_identity import validate_job_id
        job_id = validate_job_id(env.get("BORG_UI_JOB_KEY"))
        try:
            raw_paths = json.loads(env.get("BACKUP_PATHS_JSON", "") or "")
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ValueError("BACKUP_PATHS_JSON is missing or invalid") from exc
        if not isinstance(raw_paths, list) or (not raw_paths and env.get("BORG_UI_DATABASE_PROFILES") != "1"):
            raise ValueError("BACKUP_PATHS_JSON must contain at least one source path")
        backup_paths: List[Path] = []
        source_mappings: list[tuple[Path, Path]] = []
        for index, raw_path in enumerate(raw_paths):
            if not isinstance(raw_path, str) or not raw_path.strip():
                raise ValueError(f"BACKUP_PATHS_JSON entry {index + 1} is invalid")
            if any(character in raw_path for character in ("\x00", "\n", "\r")):
                raise ValueError(f"BACKUP_PATHS_JSON entry {index + 1} contains control characters")
            path = Path(raw_path.strip())
            if not path.is_absolute():
                raise ValueError(f"BACKUP_PATHS_JSON entry {index + 1} is not absolute")
            resolved_path = _resolve_path_for_borg(path)
            if resolved_path != path:
                logger.info(
                    "Resolved symlinked backup source for Borg: %s -> %s",
                    path,
                    resolved_path,
                )
            backup_paths.append(resolved_path)
            source_mappings.append((path, resolved_path))
        exclude_paths: List[Path] = []
        try:
            raw_excludes = json.loads(env.get("BACKUP_EXCLUDE_PATHS_JSON", "[]") or "[]")
            if isinstance(raw_excludes, list):
                exclude_paths = [
                    _resolve_exclude_path_for_borg(Path(str(path).strip()), source_mappings)
                    for path in raw_excludes
                    if str(path).strip()
                ]
        except (json.JSONDecodeError, TypeError, ValueError):
            logger.warning("Invalid BACKUP_EXCLUDE_PATHS_JSON; no paths will be excluded")

        status_dir_str = (
            env.get("STATUS_DIR_OVERRIDE")
            or env.get("STATUS_DIR")
            or "/mnt/user/backup-status"
        )

        flag_str = env.get("BORG_CHECK_FLAG_FILE", "")
        check_flag_file = Path(flag_str) if flag_str else None

        data_root = Path(env.get("BACKUP_SCRIPTS_DIR", "/boot/config/borg-backup") or "/boot/config/borg-backup")
        if data_root.name == "scripts":
            data_root = data_root.parent
        runtime_recovery_file = Path(
            env.get("RUNTIME_RECOVERY_FILE", "")
            or str(data_root / "config" / "runtime-recovery.json")
        )

        return cls(
            job_id=job_id,
            job_name=env.get("JOB_NAME", "Borg Backup"),
            backup_type="",
            backup_location=env.get("BACKUP_LOCATION") or env.get("LOCATION", "unknown"),
            lock_file=Path(env.get("LOCK_FILE", "/tmp/borg-backup.lock")),
            log_dir=Path(env.get("LOG_DIR", "/tmp")),
            log_file=Path(env.get("LOG_FILE", "/tmp/borg-backup.log")),
            retained_log_file=Path(env["BORG_UI_RETAINED_LOG"]) if env.get("BORG_UI_RETAINED_LOG") else None,
            backup_paths=backup_paths,
            exclude_paths=exclude_paths,
            borg_cache_dir=Path(env.get("BORG_CACHE_DIR", "/tmp/borg-cache")),
            date_tag=env.get("DATE_TAG", datetime.now().strftime("%Y-%m-%d")),
            log_retention_days=int(env.get("LOG_RETENTION_DAYS", "30") or "30"),
            status_dir=Path(status_dir_str),
            runtime_recovery_file=runtime_recovery_file,
            borg_repo=env.get("BORG_REPO", ""),
            borg_check_flag_file=check_flag_file,
            borg_check_interval_days=int(
                env.get("BORG_CHECK_INTERVAL_DAYS", "30") or "30"
            ),
            borg_compression=env.get("BORG_COMPRESSION", "lz4") or "lz4",
            retention_policy=json.loads(env["BORG_RETENTION_JSON"]) if "BORG_RETENTION_JSON" in env else None,
            borg_keep_daily=int(env.get("BORG_KEEP_DAILY", "7") or "7"),
            borg_keep_weekly=int(env.get("BORG_KEEP_WEEKLY", "4") or "4"),
            borg_keep_monthly=int(env.get("BORG_KEEP_MONTHLY", "6") or "6"),
            borg_keep_yearly=int(env.get("BORG_KEEP_YEARLY", "3") or "3"),
        )


# ---------------------------------------------------------------------------
# Haupt-Klasse
# ---------------------------------------------------------------------------

class BackupJob:
    """
    Context manager for backup lifecycle, cleanup and status persistence.

    Entering logs the run and acquires its lock. Call ``recover_runtime`` after
    archive creation to restore Docker/VM services before maintenance. Exiting
    attempts any remaining recovery, persists the run or skip status, releases
    the lock and refreshes the dashboard cache. A SystemExit(0) from USB/parity preflight marks a
    skipped run. Original failures are not suppressed; cleanup failure raises
    RuntimeError when there was no original failure.
    """

    def __init__(
        self,
        config: BackupJobConfig,
        docker_manager: Optional["DockerManager"] = None,
        vm_manager: Optional["VmManager"] = None,
        mail_config: Optional["MailConfig"] = None,
        notification_config: Optional[Dict[str, str]] = None,
        phase_callback: Optional[Callable[[str], None]] = None,
        completion_callback: Optional[Callable[["BackupJob"], None]] = None,
        success_callback: Optional[Callable[[], None]] = None,
    ) -> None:
        self.config = config
        self.docker_manager = docker_manager
        self.vm_manager = vm_manager
        self.mail_config = mail_config
        self.notification_config = notification_config
        self.phase_callback = phase_callback
        self.completion_callback = completion_callback
        self.success_callback = success_callback
        self.hook_results: dict = {}
        self.workflow = None
        # Shared runner ledger; saved with the final report after service recovery.
        self.borg_steps: dict = {name: {"status": "pending"} for name in ("create", "prune", "compact", "check")}
        self.backup_exit_code: int | None = None
        self._completion_repo_info = None

        self._start_time: float = 0.0
        self._borg_exit: int = 99
        self._final_msg: str = ""
        self._borg_stats: Optional["BorgStats"] = None
        self._docker_stop_result: Optional["DockerStopResult"] = None
        self._docker_recovery_id: str = ""
        self._docker_restarted: bool = False
        self._vm_shutdown_result: Optional["VmShutdownResult"] = None
        self._vm_recovery_id: str = ""
        self._vms_restarted: bool = False
        self._final_sent: bool = False
        self._skip_finish: bool = False
        self._skip_reason: str = ""
        self._skip_reason_code: str = ""
        self._skip_status_written: bool = False
        self._failure_code: str = ""
        self._runtime_recovery_warning: str = ""
        self._cancelled: bool = False
        self._missing_source_paths: List[str] = []
        self._last_status_file: Path | None = None
        self._lock_fd = None

    # ------------------------------------------------------------------
    # Context Manager
    # ------------------------------------------------------------------

    def __enter__(self) -> "BackupJob":
        """Start the run, log effective settings and acquire its lock."""
        self._start_time = time.time()
        self._log_startup_banner()
        self._create_lock()
        return self

    def _log_startup_banner(self) -> None:
        cfg = self.config
        _log_section("BACKUP START")
        logger.info("Job:   %s", cfg.job_name)
        if cfg.job_id:
            logger.info("Job ID: %s", cfg.job_id)
        logger.info("Date: %s", cfg.date_tag)
        logger.info("Log:   %s", cfg.log_file)
        logger.info("")
        logger.info("Effective configuration:")
        logger.info("  Repository:  %s", cfg.borg_repo or os.environ.get("BORG_REPO", ""))
        logger.info("  Compression: %s", cfg.borg_compression)
        logger.info("  Exclusions:  %s", ", ".join(str(path) for path in cfg.exclude_paths) or "none")
        from .retention_policy import retention_description
        policy = cfg.retention_policy if cfg.retention_policy is not None else {
            period: getattr(cfg, f"borg_keep_{period}") for period in ("daily", "weekly", "monthly", "yearly")
        }
        logger.info("  Retention:   %s", retention_description(policy))
        logger.info("  Log-Dir:     %s (%d days)", cfg.log_dir, cfg.log_retention_days)
        logger.info("  Cache:       %s", cfg.borg_cache_dir)
        logger.info("  Borg security: %s", os.environ.get("BORG_SECURITY_DIR", ""))
        if self.mail_config and self.mail_config.recipient:
            mail_events = "backup_failed"
            if self.notification_config:
                mail_events = str(self.notification_config.get("NOTIFY_EMAIL_EVENTS", "backup_failed") or "backup_failed")
            logger.info("  Mail:        %s (events: %s)", self.mail_config.recipient, mail_events)
        if self.vm_manager is not None:
            logger.info("  VM Timeout:  %ds", self.vm_manager.config.shutdown_timeout)
        logger.info("")

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Finalize status, recover stopped services and release the run lock.

        The optional completion callback runs after recovery and before status/notifications.
        The success callback runs only after a successful create and finalization,
        before refreshing the widget so it can reflect any schedule change.
        Returns False so an original exception propagates. Cleanup failures
        raise RuntimeError only when no original failure is being propagated.
        """
        cleanup_errors: List[Tuple[str, Exception]] = []
        original_exception = exc_type is not None
        original_failure = original_exception and not (
            exc_type is SystemExit and getattr(exc_val, "code", None) == 0
        )

        try:
            # Skip-Szenarien (USB/Parity): als Warning-Status speichern, dann sauber beenden
            if exc_type is SystemExit and getattr(exc_val, "code", None) == 0:
                self._skip_finish = True

            # Unbehandelte Exceptions: Exit-Code auf 2 setzen
            if original_exception and not self._skip_finish:
                if self._borg_exit < 2 or self._borg_exit == 99:
                    self._borg_exit = 2
                if isinstance(exc_val, RequiredSourcePathsMissing):
                    self._failure_code = exc_val.failure_code
                    self._missing_source_paths = [
                        str(path) for path in exc_val.missing_paths
                    ]
                    self._final_msg = str(exc_val)
                if isinstance(exc_val, (UsbMountAccessError, VmShutdownError, DockerInventoryError)):
                    self._failure_code = exc_val.failure_code
                    self._final_msg = str(exc_val)
                    logger.error("%s", exc_val)
                else:
                    logger.error("Job aborted by exception: %s", exc_val)
                    if self._runtime_recovery_warning:
                        self._final_msg = (
                            f"Backup job aborted by exception ({exc_type.__name__}); check the backup log. "
                            + self._final_msg
                        )

            if not self._skip_finish:
                _log_section("PHASE 5: CLEANUP & COMPLETION")

            self._run_cleanup_step(
                "runtime recovery", self.recover_runtime, cleanup_errors
            )

            if self.completion_callback is not None:
                self._run_cleanup_step("job completion hooks", lambda: self.completion_callback(self), cleanup_errors)

            if self.workflow is not None:
                self.workflow.finalize("after_cancel" if self._cancelled else "not_run")

            if self._skip_finish:
                self._run_cleanup_step(
                    "skipped status persistence",
                    self._persist_skip_status_once,
                    cleanup_errors,
                )
            else:
                self._run_cleanup_step(
                    "backup completion", self._do_finish, cleanup_errors
                )
        except Exception as cleanup_exc:
            self._record_cleanup_error(
                "backup finalization", cleanup_exc, cleanup_errors
            )
        finally:
            try:
                self._remove_lock()
            except Exception as lock_exc:
                self._record_cleanup_error(
                    "lock release", lock_exc, cleanup_errors
                )
            finally:
                if (self.success_callback and not original_exception and not cleanup_errors
                        and not self._skip_finish and not self._cancelled
                        and self.backup_exit_code == 0 and self.exit_code == 0):
                    self.success_callback()
                self._refresh_unraid_dashboard_widget_cache(
                    self._last_status_file,
                    "backup finalization",
                )

        if cleanup_errors and not original_failure:
            raise RuntimeError(
                "Backup cleanup failed. Check the backup log and runtime recovery status."
            ) from None
        return False

    @staticmethod
    def _record_cleanup_error(
        step: str,
        exc: Exception,
        errors: List[Tuple[str, Exception]],
    ) -> None:
        errors.append((step, exc))
        logger.error(
            "Backup cleanup step failed: %s (%s). Check preceding component logs.",
            step,
            type(exc).__name__,
        )

    def _run_cleanup_step(
        self,
        step: str,
        action: Callable[[], None],
        errors: List[Tuple[str, Exception]],
    ) -> bool:
        try:
            action()
            return False
        except Exception as exc:
            self._record_cleanup_error(step, exc, errors)
            return True

    # ------------------------------------------------------------------
    # Öffentliche Methoden
    # ------------------------------------------------------------------

    def set_result(
        self,
        borg_exit: int,
        borg_stats: Optional["BorgStats"] = None,
        final_msg: str = "",
    ) -> None:
        """Set Borg outcome/stats, retaining preparation failures and restart warnings.

        A recorded restart warning raises successful results to job exit 1,
        without changing the separately stored create exit or masking errors.
        """
        self._borg_exit = max(2, borg_exit) if self._failure_code in _RUNTIME_PREPARATION_FAILURES else borg_exit
        self._borg_stats = borg_stats
        if self._failure_code in _RUNTIME_PREPARATION_FAILURES:
            self._final_msg = " ".join(filter(None, (self._final_msg, final_msg)))
        else:
            self._final_msg = final_msg
        if self._runtime_recovery_warning:
            self._borg_exit = max(1, self._borg_exit)
            if borg_exit >= 2 and not self._final_msg:
                self._final_msg = f"Borg operation failed (exit {borg_exit})."
            elif borg_exit == 1 and not self._final_msg:
                self._final_msg = "Borg completed with warnings (exit 1)."
            if self._runtime_recovery_warning not in self._final_msg:
                self._final_msg = " ".join(filter(None, (self._final_msg, self._runtime_recovery_warning)))

    @property
    def exit_code(self) -> int:
        """Return the overall result after runtime cleanup and hooks."""
        return 0 if self._skip_finish else self._borg_exit

    def prepare_completion(self) -> None:
        """Cache repository statistics before unmounting and running Post.

        Failed Pre hooks and skipped jobs must not contact the repository.
        """
        if self._skip_finish or self.backup_exit_code is None:
            self._completion_repo_info = (0, ("unknown", "unknown", "unknown"))
        else:
            self._completion_repo_info = (self._get_repository_size(), self._get_repo_check_info())

    def record_hook_result(self, phase: str, outcome: dict) -> None:
        """Record a hook outcome without discarding archive statistics or prior errors.

        A failed Pre explicitly reports that backup preparation never started;
        non-cancellation failures retain the script exit separately from job exit 2.
        """
        self.hook_results[phase] = outcome
        if self.workflow is not None:
            details = {"exit_code": outcome.get("exit_code"), "hook_status": outcome["status"]}
            try:
                from security_utils import mask_secrets
                details["script_name"] = mask_secrets(str(outcome.get("name", "")))
            except ImportError:
                pass
            self.workflow.update(phase + "_script", details=details, exit_code=outcome.get("exit_code"),
                                 status={"success": "success", "cancelled": "cancelled"}.get(outcome["status"], "error"))
        if outcome["status"] == "success":
            return
        if outcome["status"] == "cancelled":
            self.set_cancelled()
            return
        self._borg_exit = 2
        self._cancelled = False
        self._skip_finish = False
        if self._failure_code not in _RUNTIME_PREPARATION_FAILURES:
            self._failure_code = f"{phase.upper()}_SCRIPT_FAILED"
        message = f"{phase.title()} script {outcome['status']} (exit {outcome['exit_code']})."
        if phase == "pre":
            message += " Backup was not started."
        self._final_msg = (self._final_msg + " " + message).strip()

    def set_cancelled(self, message: str = "Backup cancelled by user request.") -> None:
        """Mark cancellation without hiding preparation or unresolved restart failures."""
        if self._failure_code in _RUNTIME_PREPARATION_FAILURES:
            return
        if self._runtime_recovery_warning:
            self._cancelled = False
            self._borg_exit = 2
            self._failure_code = RUNTIME_RECOVERY_FAILED
            self._final_msg = f"{message} {self._runtime_recovery_warning}"
            return
        self._cancelled = True
        self._borg_exit = 130
        self._failure_code = USER_CANCELLED
        self._final_msg = message

    def _emit_phase(self, phase: str) -> None:
        if self.phase_callback is not None:
            self.phase_callback(phase)

    @tracked_runtime_step("stop_docker")
    def stop_docker(
        self,
        selected_names: Optional[List[str]] = None,
        exclude_names: Optional[List[str]] = None,
    ) -> None:
        """Stop configured containers and record their pending recovery state.

        ``exclude_names`` selects the stop-except path; otherwise
        ``selected_names`` limits stopping, and None stops all containers.
        """
        if self.docker_manager is not None:
            log_file = str(self.config.log_file)
            before_stop = self._record_docker_recovery_state
            if exclude_names is not None:
                self._docker_stop_result = self.docker_manager.stop_except_selected(
                    exclude_names, log_file, before_stop=before_stop,
                )
            elif selected_names is None:
                self._docker_stop_result = self.docker_manager.stop_all(log_file, before_stop=before_stop)
            else:
                self._docker_stop_result = self.docker_manager.stop_selected(
                    selected_names, log_file, before_stop=before_stop,
                )
            if self.workflow is not None:
                result = self._docker_stop_result
                self.workflow.update("stop_docker", details={"target_count": result.count_before,
                                     **({"completed_count": result.count_before} if result.success else {})},
                                     **({"status": "skipped", "reason": "unavailable"} if not result.available else
                                        {"status": "error"} if not result.success else {}))

    def recover_runtime(self) -> None:
        """Restart this job's stopped workloads before repository maintenance.

        Also used by ``__exit__`` after errors or cancellation. Each workload
        type is attempted independently and at most once. Emits recovery phases
        and uses the start methods to update persistent recovery records.
        Reported restart failures after create exit 0/1 become job warnings and
        leave maintenance enabled. Recovery records remain pending. Unexpected
        errors, preparation failures and recovery after failure/cancellation
        remain fatal; both workload types are attempted before RuntimeError.
        """
        cleanup_errors: List[Tuple[str, Exception]] = []
        recovery_failures: List[str] = []
        warnings: List[str] = []
        allow_warning = (
            self.backup_exit_code in (0, 1) and self._borg_exit in (0, 1)
            and not self._cancelled and not self._skip_finish
        )
        for kind, pending, phase, step, action in (
            ("Docker", not self._docker_restarted and self._docker_stop_result is not None,
             "recovering_docker", "start_docker", self.start_docker),
            ("VM", not self._vms_restarted and self._vm_shutdown_result is not None,
             "recovering_vms", "start_vms", self.start_vms),
        ):
            if not pending:
                continue
            self._emit_phase(phase)
            try:
                action()
            except Exception as exc:
                if allow_warning and isinstance(exc, RuntimeRestartError):
                    warnings.append(str(exc))
                    logger.warning("%s Recovery remains pending; repository maintenance may continue.", exc)
                    if self.workflow is not None:
                        self.workflow.update(step, status="warning")
                else:
                    self._record_cleanup_error(f"{kind} recovery", exc, cleanup_errors)
                    recovery_failures.append(kind)

        if warnings:
            self._runtime_recovery_warning = (
                "Runtime recovery warning: " + " ".join(warnings)
                + " Check the runtime recovery status and backup log."
            )
            self._failure_code = RUNTIME_RECOVERY_FAILED
            self.set_result(self._borg_exit, self._borg_stats, self._final_msg)

        if recovery_failures and not self._skip_finish:
            self._borg_exit = 2
            self._cancelled = False
            if self._failure_code not in _RUNTIME_PREPARATION_FAILURES:
                self._failure_code = RUNTIME_RECOVERY_FAILED
            recovery_message = (
                "Runtime recovery failed for "
                + " and ".join(recovery_failures)
                + ". Check the runtime recovery status and backup log."
            )
            self._final_msg = " ".join(
                part for part in (self._final_msg.strip(), recovery_message) if part
            )
        if cleanup_errors:
            raise RuntimeError(
                "Runtime recovery failed. Check the backup log and runtime recovery status."
            ) from None

    @tracked_runtime_step("start_docker")
    def start_docker(self) -> None:
        """Attempt Docker restart once and persist its result.

        Raise RuntimeRestartError for reported restart failures; execution and
        persistence exceptions propagate unchanged.
        """
        if (
            self.docker_manager is not None
            and self._docker_stop_result is not None
            and not self._docker_restarted
        ):
            self._docker_restarted = True
            start_result = self.docker_manager.start_all(self._docker_stop_result)
            if self.workflow is not None:
                self.workflow.update("start_docker", details={"target_count": start_result.count_before,
                                     "completed_count": max(0, start_result.count_before - len(start_result.failed_ids))},
                                     **({"status": "skipped", "reason": "unavailable"}
                                        if not self._docker_stop_result.available else {}))
            names = dict(zip(self._docker_stop_result.container_ids, self._docker_stop_result.container_names))
            failed_names = ", ".join(names.get(cid) or cid for cid in start_result.failed_ids) or "unknown"
            message = (
                "Docker containers restarted successfully."
                if start_result.success
                else f"{len(start_result.failed_ids)} Docker container(s) could not be restarted: {failed_names}."
            )
            if set(start_result.failed_ids).intersection(self._docker_stop_result.pending_stop_ids):
                message = f"Check Docker container(s) after a stop timeout: {failed_names}."
            self._mark_runtime_restarted(
                self._docker_recovery_id,
                success=bool(start_result.success),
                message=message,
                failed_ids=start_result.failed_ids,
            )
            if not start_result.success:
                raise RuntimeRestartError(message)

    @tracked_runtime_step("stop_vms")
    def shutdown_vms(self, selected_names: Optional[List[str]] = None) -> None:
        """Persist initially active targets before shutdown and retain partial progress.

        Persistence failures prevent shutdown. VmShutdownError propagates to
        finalization, which restarts confirmed stops and retains unresolved work.
        """
        def before_shutdown(result: "VmShutdownResult") -> None:
            self._record_vm_recovery_state(result)
            self._vm_shutdown_result = result

        if self.vm_manager is not None:
            try:
                if selected_names is None:
                    self._vm_shutdown_result = self.vm_manager.shutdown_all(before_shutdown=before_shutdown)
                else:
                    self._vm_shutdown_result = self.vm_manager.shutdown_selected(selected_names, before_shutdown=before_shutdown)
            finally:
                result = self._vm_shutdown_result
                if self.workflow is not None and result is not None:
                    self.workflow.update("stop_vms", details={"target_count": len(result.target_vms),
                                         "completed_count": len(result.stopped_vms), "forced_count": len(result.forced_vms)},
                                         **({"status": "warning"} if result.forced_vms else {}))

    @tracked_runtime_step("start_vms")
    def start_vms(self) -> None:
        """Attempt VM restart once and persist its result.

        Raise RuntimeRestartError for reported restart failures; execution and
        persistence exceptions propagate unchanged.
        """
        if (
            self.vm_manager is not None
            and self._vm_shutdown_result is not None
            and not self._vms_restarted
        ):
            self._vms_restarted = True
            start_result = self.vm_manager.start_all(self._vm_shutdown_result)
            if self.workflow is not None:
                self.workflow.update("start_vms", details={"target_count": start_result.count_before,
                                     "completed_count": start_result.count_after})
            if start_result.success:
                message = f"All {start_result.count_after} VM(s) restarted successfully."
            else:
                failed_names = ", ".join(start_result.failed_vms) or "unknown"
                message = (
                    f"{len(start_result.failed_vms)} VM(s) could not be restarted: "
                    f"{failed_names}."
                )
            self._mark_runtime_restarted(
                self._vm_recovery_id,
                success=bool(start_result.success),
                message=message,
            )
            if not start_result.success:
                raise RuntimeRestartError(message)

    def check_usb_mount(self, mount_path: Path) -> None:
        """
        Prüft Mount, Verzeichnis und Schreibrechte vor dem Backup.

        Fehlende/unbeschreibbare Mounts werden übersprungen; Zugriffsfehler
        brechen den Lauf mit UsbMountAccessError ab.
        """
        from lib.usb_storage import inspect_usb_storage

        try:
            storage = inspect_usb_storage(mount_path)
        except OSError as exc:
            raise UsbMountAccessError(mount_path, exc) from exc

        logger.info("USB storage check: path=%s; mount=%s; result=%s",
                    mount_path, storage.detected_mount or "none", storage.code)
        if not storage.is_mounted:
            self._write_mini_log(
                "USB_NOT_MOUNTED",
                [
                    f"Borg Backup ({self.config.job_name}) - Skipped because the USB drive is missing",
                    f"Storage path: {mount_path}",
                    f"Detected mount: {storage.detected_mount or 'none'}",
                    f"Status: {storage.code}",
                    "Reason: USB drive or configured storage directory is unavailable",
                ],
            )
            self._skip_reason = f"USB is not mounted: {mount_path}"
            self._persist_skip_status_once()
            raise SystemExit(0)

        if not storage.writable:
            self._write_mini_log(
                "USB_NOT_WRITABLE",
                [
                    f"Borg Backup ({self.config.job_name}) - Skipped because the USB drive is read-only",
                    f"Mount path: {mount_path}",
                    "Status: not writable",
                    "Reason: USB drive is read-only or lacks write permissions",
                ],
            )
            self._skip_reason = f"USB is not writable: {mount_path}"
            self._persist_skip_status_once()
            raise SystemExit(0)

    def check_parity(self) -> None:
        """
        Prüft ob Unraid Parity-Sync läuft.

        Sendet Notification und löst SystemExit(0) aus wenn Parity aktiv ist.
        Kein mdcmd → kein Unraid → Backup läuft normal.
        """
        if not shutil.which("mdcmd"):
            return

        try:
            result = subprocess.run(
                ["mdcmd", "status"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            output = result.stdout
        except (subprocess.TimeoutExpired, OSError):
            return

        if not output:
            return

        def _get_field(key: str) -> str:
            for line in output.splitlines():
                if line.startswith(f"{key}="):
                    return line.split("=", 1)[1]
            return ""

        resync_action = _get_field("mdResyncAction")
        resync_pos = int(_get_field("mdResyncPos") or 0)
        resync_size = int(_get_field("mdResyncSize") or 0)

        if resync_action and resync_action != "idle" and resync_pos > 0:
            progress = (resync_pos * 100 // resync_size) if resync_size > 0 else 0
            logger.info(
                "Parity operation active (%s %d%%); backup will be skipped.",
                resync_action,
                progress,
            )
            self._write_mini_log(
                "SKIPPED_PARITY",
                [
                    f"Borg Backup ({self.config.job_name}) - Skipped because a parity operation is running",
                    f"Operation: {resync_action}",
                    f"Progress: {progress}% ({resync_pos}/{resync_size})",
                    "Reason: Preserve system performance during the parity operation",
                ],
            )
            self._skip_reason = f"Parity operation active: {resync_action} ({progress}%)"
            self._persist_skip_status_once()
            raise SystemExit(0)

    def check_prerequisites(self) -> None:
        """
        Prüft Backup-Voraussetzungen: Pfade, borg-Installation, Cache-Verzeichnis.

        Lock-File wird NICHT hier erstellt – das übernimmt __enter__.
        Fehlende UD-Quellmounts speichern den Skip-Grund und beenden mit
        SystemExit(0). Andere fehlende Backup-Pfade loesen
        RequiredSourcePathsMissing aus; Mount-/Zugriffsfehler bleiben OSError.
        Die Pruefung erfolgt vor Docker/VM und Borg-Backups. Der Borg-Versionsaufruf
        wird mit maskierten Argumenten und Prozess-Exit-Code protokolliert.
        """
        _log_section("PHASE 1: VALIDATION")
        logger.info("Validating prerequisites...")

        logger.info("  [1/3] Checking backup paths...")
        from .source_availability import inspect_backup_sources
        availability = inspect_backup_sources(self.config.backup_paths)
        missing = availability.missing
        existing_count = len(self.config.backup_paths) - len(missing)
        if missing:
            logger.error("  ERROR: %d required source path(s) do not exist:", len(missing))
            for p in missing:
                logger.error("    - %s", p)
            logger.error(
                "  Backup aborted before Docker, VMs, borg create, prune, or compact."
            )
            raise RequiredSourcePathsMissing(missing)
        if availability.unmounted:
            roots = availability.unmounted
            kinds = {path.parts[2] for path in roots}
            self._skip_reason_code = (
                "source_disk_not_mounted" if kinds == {"disks"} else
                "source_remote_not_mounted" if kinds == {"remotes"} else
                "source_mounts_not_mounted"
            )
            self._skip_reason = "Backup source mount(s) are not mounted: " + ", ".join(map(str, roots))
            logger.info("%s. Entire backup skipped before service changes or Borg.", self._skip_reason)
            self._persist_skip_status_once()
            raise SystemExit(0)
        logger.info(
            "  OK - %d/%d paths found", existing_count, len(self.config.backup_paths)
        )

        logger.info("  [2/3] Checking Borg Backup installation...")
        if not shutil.which("borg"):
            logger.error("  ERROR: borg command not found")
            raise SystemExit(1)
        command = ["borg", "--version"]
        execution_log = BorgExecutionLog(command, logger.info)
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=10)
            execution_log.finished(proc.returncode)
            borg_version = proc.stdout.strip().splitlines()[0] if proc.stdout else "unknown"
        except (subprocess.TimeoutExpired, OSError) as exc:
            execution_log.failed(exc)
            borg_version = "unknown"
        logger.info("  OK - %s", borg_version)

        logger.info("  [3/3] Checking cache directory...")
        self.config.borg_cache_dir.mkdir(parents=True, exist_ok=True)
        logger.info("  OK - %s", self.config.borg_cache_dir)

        logger.info("Validation completed successfully")

    def cleanup_old_logs(self) -> None:
        """Löscht Backup-Logs älter als log_retention_days."""
        _log_section("PHASE 2: PREPARATION")
        if not self.config.log_dir.is_dir() or self.config.log_retention_days <= 0:
            return
        logger.info(
            "Removing logs older than %d days...", self.config.log_retention_days
        )
        cutoff = time.time() - (self.config.log_retention_days * 86400)
        if self.config.job_id:
            from job_identity import job_log_paths
            paths = job_log_paths(self.config.log_dir, self.config.job_id)
        else:
            paths = self.config.log_dir.glob(f"Borg-Backup_{self.config.backup_type}--*.log")
        for log_path in paths:
            try:
                if log_path.stat().st_mtime < cutoff:
                    log_path.unlink()
                    logger.debug("Deleted log: %s", log_path)
            except OSError as exc:
                logger.warning("Could not delete log %s: %s", log_path, exc)

    # ------------------------------------------------------------------
    # Interne Methoden
    # ------------------------------------------------------------------

    def _create_lock(self) -> None:
        """Erstellt atomaren Prozess-Lock via flock und schreibt aktuelle PID."""
        self.config.lock_file.parent.mkdir(parents=True, exist_ok=True)

        # Read stale PID info only for diagnostics/cleanup messaging.
        stale_pid = ""
        if self.config.lock_file.exists():
            try:
                stale_pid = self.config.lock_file.read_text(encoding="utf-8").strip()
                if stale_pid:
                    try:
                        os.kill(int(stale_pid), 0)
                    except (ValueError, ProcessLookupError):
                        logger.warning(
                            "Found stale lock file (PID: %s); replacing lock.",
                            stale_pid,
                        )
                    except PermissionError:
                        # Process exists but belongs to another user/context.
                        pass
            except OSError:
                stale_pid = ""

        fd = open(self.config.lock_file, "a+", encoding="utf-8")
        try:
            fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            holder_pid = ""
            try:
                fd.seek(0)
                holder_pid = fd.read().strip()
            except OSError:
                holder_pid = stale_pid
            fd.close()
            logger.error(
                "ERROR: Backup is already running (PID: %s, lock: %s)",
                holder_pid or "?",
                self.config.lock_file,
            )
            raise SystemExit(1)

        fd.seek(0)
        fd.truncate()
        fd.write(f"{os.getpid()}\n")
        fd.flush()
        self._lock_fd = fd
        logger.info("Created lock file (PID: %d)", os.getpid())

    def _remove_lock(self) -> None:
        """Entfernt Lock-File."""
        fd = self._lock_fd
        self._lock_fd = None
        errors: List[OSError] = []
        if fd is not None:
            try:
                fcntl.flock(fd.fileno(), fcntl.LOCK_UN)
            except OSError as exc:
                errors.append(exc)
            try:
                fd.close()
            except OSError as exc:
                errors.append(exc)
        try:
            self.config.lock_file.unlink(missing_ok=True)
        except OSError as exc:
            errors.append(exc)
        if errors:
            raise errors[0]

    def _record_docker_recovery_state(self, result: "DockerStopResult") -> None:
        """Persist the attempted targets before allowing the next Docker stop command."""
        try:
            from lib.runtime_recovery import record_runtime_stopped
        except ImportError:
            from runtime_recovery import record_runtime_stopped  # type: ignore

        targets = []
        names = getattr(result, "container_names", []) or []
        for idx, cid in enumerate(result.container_ids):
            name = names[idx] if idx < len(names) else cid
            targets.append({"id": cid, "name": name})
        self._docker_recovery_id = record_runtime_stopped(
            self.config.runtime_recovery_file,
            kind="docker",
            shutdown_intent=True,
            entry_id=self._docker_recovery_id,
            targets=targets,
            job_name=self.config.job_name,
            job_id=self.config.job_id,
            backup_type=self.config.backup_type,
            backup_location=self.config.backup_location,
            log_file=str(self.config.log_file),
        )
        self._docker_stop_result = result
        if self._docker_recovery_id:
            logger.info("Runtime recovery state recorded for Docker: %s", self._docker_recovery_id)

    def _record_vm_recovery_state(self, result: Optional["VmShutdownResult"] = None) -> None:
        """Persist VM recovery intent before issuing any shutdown request."""
        result = result if result is not None else self._vm_shutdown_result
        if result is None or not (result.target_vms or result.stopped_vms):
            return
        try:
            from lib.runtime_recovery import record_runtime_stopped
        except ImportError:
            from runtime_recovery import record_runtime_stopped  # type: ignore

        self._vm_recovery_id = record_runtime_stopped(
            self.config.runtime_recovery_file,
            kind="vm",
            shutdown_intent=True,
            targets=[{"id": name, "name": name} for name in (result.target_vms or result.stopped_vms)],
            job_name=self.config.job_name,
            job_id=self.config.job_id,
            backup_type=self.config.backup_type,
            backup_location=self.config.backup_location,
            log_file=str(self.config.log_file),
        )
        if self._vm_recovery_id:
            logger.info("Runtime recovery state recorded for VMs: %s", self._vm_recovery_id)

    def _mark_runtime_restarted(self, recovery_id: str, *, success: bool, message: str,
                                failed_ids: Optional[List[str]] = None) -> None:
        if not recovery_id:
            return
        try:
            from lib.runtime_recovery import mark_runtime_restarted
        except ImportError:
            from runtime_recovery import mark_runtime_restarted  # type: ignore
        mark_runtime_restarted(
            self.config.runtime_recovery_file,
            recovery_id,
            failed_ids=failed_ids,
            success=success,
            message=message,
        )

    def _do_finish(self) -> None:
        """Persist status and notify once, logging script causes and the final outcome."""
        if self._final_sent:
            return
        self._final_sent = True

        from lib.notifications import (
            BACKUP_NOTIFICATION_TITLES,
            build_backup_notification_context,
            build_backup_notification_message,
        )

        exit_code = self._borg_exit
        duration = max(0, int(time.time() - self._start_time))

        if not self._final_msg:
            self._final_msg = f"Backup finished (borg exit {exit_code})."

        if self._cancelled:
            logger.info("Backup was cancelled by the user after safe runtime recovery")
        elif exit_code == 0:
            logger.info("Borg backup completed successfully (exit 0)")
            details = self._backup_notification_details("Successful", duration)
            self._send_notification_event(
                "backup_success",
                BACKUP_NOTIFICATION_TITLES["backup_success"],
                build_backup_notification_message(**details),
                "info",
                duration,
                exit_code,
                build_backup_notification_context(**details, exit_code=exit_code),
            )
        elif exit_code == 1:
            logger.info("Backup job completed with warnings (job exit 1)")
            warning = self._final_msg if self._runtime_recovery_warning else "Borg exited with warning status 1."
            details = self._backup_notification_details("Warning", duration, warning)
            self._send_notification_event(
                "backup_warning",
                BACKUP_NOTIFICATION_TITLES["backup_warning"],
                build_backup_notification_message(**details),
                "warning",
                duration,
                exit_code,
                build_backup_notification_context(**details, exit_code=exit_code),
            )
        else:
            failed_hooks = {
                phase: outcome for phase, outcome in self.hook_results.items()
                if outcome.get("status") in {"failed", "timeout", "launch_failed"}
            }
            if failed_hooks:
                logger.info("Backup job failed (job exit %d)", exit_code)
                for phase, outcome in failed_hooks.items():
                    logger.info("%s script %s (exit %s)", phase.title(), outcome["status"], outcome["exit_code"])
                if "pre" in failed_hooks:
                    logger.info("Backup was not started")
            elif self._failure_code == DockerInventoryError.failure_code:
                logger.info("Backup aborted during Docker preparation (exit %d); Borg backup was not started", exit_code)
            elif self._failure_code == VmShutdownError.failure_code:
                logger.info("Backup aborted during VM preparation (exit %d); Borg backup was not started", exit_code)
            elif self._failure_code == USB_MOUNT_ACCESS_FAILED:
                logger.info("Backup aborted during USB preflight (exit %d); Borg backup was not started", exit_code)
            else:
                logger.info("Borg backup failed (exit %d)", exit_code)
            details = self._backup_notification_details("Error", duration, self._final_msg or f"Borg exit {exit_code}")
            self._send_notification_event(
                "backup_failed",
                BACKUP_NOTIFICATION_TITLES["backup_failed"],
                build_backup_notification_message(**details),
                "alert",
                duration,
                exit_code,
                build_backup_notification_context(**details, exit_code=exit_code),
            )

        status_file = self._save_status(duration)
        self._last_status_file = status_file
        self._emit_lifecycle_finished(
            status=self._result_status(exit_code),
            exit_code=exit_code,
            duration=duration,
            status_file=status_file,
            reason=self._extract_error_message(exit_code) if exit_code != 0 else "",
        )

        logger.info("End: %s", self.config.job_name)
        _log_section({
            "success": "BACKUP COMPLETED",
            "warning": "BACKUP COMPLETED WITH WARNINGS",
            "cancelled": "BACKUP CANCELLED",
            "failed": "BACKUP FAILED",
        }[self._result_status(exit_code)])

    def _refresh_unraid_dashboard_widget_cache(self, status_file: Path | None, reason: str) -> None:
        """Refresh the Unraid dashboard cache after an event changed status files."""
        if status_file is None:
            return
        try:
            plugin_dir = self._widget_plugin_dir()
            for import_path in (
                plugin_dir / "api",
                plugin_dir / "runtime",
                plugin_dir / "runtime" / "lib",
            ):
                raw = str(import_path)
                if raw not in sys.path:
                    sys.path.insert(0, raw)

            from unraid_dashboard_widget import write_unraid_dashboard_widget_status_file_cache

            effective = {
                "BACKUP_SCRIPTS_DIR": (
                    os.environ.get("BACKUP_SCRIPTS_DIR")
                    or os.environ.get("BORG_UI_DATA_ROOT")
                    or "/boot/config/borg-backup"
                ),
                "PLUGIN_DIR": str(plugin_dir),
                "STATUS_DIR": str(self.config.status_dir),
                "RESTORE_TEST_STATUS_DIR": os.environ.get("RESTORE_TEST_STATUS_DIR", ""),
            }
            widget_file = str(os.environ.get("UNRAID_DASHBOARD_WIDGET_FILE") or "").strip()
            if widget_file:
                effective["UNRAID_DASHBOARD_WIDGET_FILE"] = widget_file
            write_unraid_dashboard_widget_status_file_cache(
                effective,
                app_version=os.environ.get("BORG_UI_APP_VERSION", ""),
            )
            logger.info("Unraid dashboard widget cache updated (%s)", reason)
        except Exception as exc:
            logger.warning("Unraid dashboard widget cache update skipped (%s): %s", reason, exc)

    @staticmethod
    def _widget_plugin_dir() -> Path:
        configured = (
            os.environ.get("BORG_UI_PLUGIN_DIR")
            or os.environ.get("PLUGIN_DIR")
            or ""
        ).strip()
        if configured:
            return Path(configured)
        return Path(__file__).resolve().parents[2]

    def _result_status(self, exit_code: int) -> str:
        if self._cancelled:
            return "cancelled"
        if exit_code == 0:
            return "success"
        if exit_code == 1:
            return "warning"
        return "failed"

    def record_prestart_skip(self, reason: str) -> None:
        """Persist a resource conflict without entering preparation or stopping services."""
        self._start_time = time.time()
        self._skip_reason = reason
        self._persist_skip_status_once()
        self._refresh_unraid_dashboard_widget_cache(self._last_status_file, "backup skipped")

    def _save_skip_status(self) -> None:
        """Speichert Skip-Läufe als Warning in den normalen Status-Dateien (History sichtbar)."""
        from lib.status import BackupStatus

        duration = max(0, int(time.time() - self._start_time))
        reason = self._skip_reason or "Backup was skipped"
        reason_low = reason.lower()
        if self._skip_reason_code:
            reason_code = self._skip_reason_code
        elif reason_low.startswith("resource locked"):
            reason_code = "resource_lock_unavailable"
        elif reason_low.startswith("parity operation active"):
            reason_code = "parity_active"
        elif reason_low.startswith("usb is not mounted"):
            reason_code = "usb_not_mounted"
        elif reason_low.startswith("usb is not writable"):
            reason_code = "usb_not_writable"
        else:
            reason_code = "skipped"
        logger.info("Saving skipped status: %s", reason)
        bs = BackupStatus(
            job_id=self.config.job_id,
            job_name=self.config.job_name,
            run_id=os.environ.get("BORG_UI_RUN_ID", ""),
            group_id=os.environ.get("BORG_UI_GROUP_ID", ""),
            group_name=os.environ.get("BORG_UI_GROUP_NAME", ""),
            group_run_id=os.environ.get("BORG_UI_GROUP_RUN_ID", ""),
            file_activity=bool(self.config.retained_log_file),
            backup_type=self.config.backup_type,
            location=self.config.backup_location,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            duration_seconds=duration,
            exit_code=0,
            status="skipped",
            hook_results=self.hook_results,
            borg_steps=self.borg_steps,
            job_steps=self.workflow.steps if self.workflow is not None else [],
            error_message=f"Skipped: {reason}",
            skip_reason_code=reason_code,
            skip_reason_text=reason,
            log_file=str(self.config.retained_log_file or self.config.log_file),
            archive_name="",
            original_size=0,
            compressed_size=0,
            deduplicated_size=0,
            files_count=0,
            repository_size=0,
            transfer_speed_bytes_per_sec=0,
            repository_check_date="unknown",
            repository_check_status="unknown",
            repository_next_check="unknown",
        )
        try:
            status_file = bs.save(self.config.status_dir)
            self._skip_status_written = True
        except OSError as exc:
            logger.warning("Could not save skipped status: %s", exc)
            status_file = None
        self._last_status_file = status_file
        self._emit_lifecycle_finished(
            status="skipped",
            exit_code=0,
            duration=duration,
            status_file=status_file,
            reason=reason,
            failure_code=reason_code,
        )

    def _persist_skip_status_once(self) -> None:
        if self.completion_callback is not None and self._completion_repo_info is None:
            return
        if self._skip_status_written:
            return
        self._save_skip_status()
        from lib.notifications import (
            BACKUP_NOTIFICATION_TITLES,
            build_backup_notification_context,
            build_backup_notification_message,
        )

        duration = max(0, int(time.time() - self._start_time))
        reason = self._skip_reason or "Backup was skipped"
        details = self._backup_notification_details("Skipped", duration, reason)
        details["archive_name"] = ""  # Skipped runs never create an archive.
        self._send_notification_event(
            "backup_skipped",
            BACKUP_NOTIFICATION_TITLES["backup_skipped"],
            build_backup_notification_message(**details),
            "warning",
            duration,
            0,
            build_backup_notification_context(**details, exit_code=0),
        )

    def _backup_notification_details(self, status: str, duration: int, error_message: str = "") -> dict:
        """Return backup facts shared by the default and the custom notification text."""
        return {
            "job_name": self.config.job_name,
            "status": status,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "duration_seconds": duration,
            "repository": self.config.borg_repo or os.environ.get("BORG_REPO", ""),
            "backup_location": self.config.backup_location,
            "archive_name": self._borg_stats.archive_name if self._borg_stats else "",
            "error_message": error_message,
        }

    def _send_notification_event(
        self,
        event_type: str,
        title: str,
        message: str,
        severity: str,
        duration: int,
        exit_code: int,
        template_context: Optional[Dict[str, str]] = None,
    ) -> None:
        """Send a backup event best-effort; ``template_context`` enables custom texts."""
        try:
            from lib.notification_events import NotificationEvent, send_event

            send_event(
                self.notification_config or os.environ,
                NotificationEvent(
                    event_type=event_type,
                    title=title,
                    message=message,
                    severity=severity,
                    job_name=self.config.job_name,
                    job_key=self.config.job_id,
                    status=event_type,
                    duration_seconds=duration,
                    repository=self.config.borg_repo or os.environ.get("BORG_REPO", ""),
                    log_file=str(self.config.log_file),
                    backup_type=self.config.backup_type,
                    date_tag=self.config.date_tag,
                    exit_code=exit_code,
                    source="backup_job",
                    template_context=dict(template_context or {}),
                ),
                mail_config=self.mail_config,
            )
        except Exception as exc:  # noqa: BLE001 - notifications are best-effort
            logger.warning("Notification event failed: %s", exc)

    def _save_status(self, duration: int) -> Path | None:
        """Save the final status including measured Borg steps; return its path or None on I/O failure."""
        from lib.status import BackupStatus

        exit_code = self._borg_exit
        if self._cancelled:
            status_str = "cancelled"
        elif exit_code == 0:
            status_str = "success"
        elif exit_code == 1:
            status_str = "warning"
        else:
            status_str = "error"

        stats = self._borg_stats
        if self._completion_repo_info is not None:
            repo_size, (repo_check_date, repo_check_status, repo_next_check) = self._completion_repo_info
        elif self._failure_code in {REQUIRED_SOURCE_PATHS_MISSING, USB_MOUNT_ACCESS_FAILED, *_RUNTIME_PREPARATION_FAILURES}:
            repo_size = 0
            repo_check_date, repo_check_status, repo_next_check = (
                "unknown",
                "unknown",
                "unknown",
            )
        else:
            repo_size = self._get_repository_size()
            repo_check_date, repo_check_status, repo_next_check = self._get_repo_check_info()
        error_msg = self._extract_error_message(exit_code)

        transfer_speed = 0
        if stats and stats.deduplicated_size > 0 and duration > 0:
            transfer_speed = stats.deduplicated_size // duration

        bs = BackupStatus(
            job_id=self.config.job_id,
            job_name=self.config.job_name,
            run_id=os.environ.get("BORG_UI_RUN_ID", ""),
            group_id=os.environ.get("BORG_UI_GROUP_ID", ""),
            group_name=os.environ.get("BORG_UI_GROUP_NAME", ""),
            group_run_id=os.environ.get("BORG_UI_GROUP_RUN_ID", ""),
            file_activity=bool(self.config.retained_log_file),
            backup_type=self.config.backup_type,
            location=self.config.backup_location,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            duration_seconds=duration,
            exit_code=exit_code,
            status=status_str,
            failure_code=self._failure_code,
            missing_source_paths=self._missing_source_paths,
            hook_results=self.hook_results,
            borg_steps=self.borg_steps,
            job_steps=self.workflow.steps if self.workflow is not None else [],
            backup_exit_code=self.backup_exit_code,
            error_message=error_msg,
            log_file=str(self.config.retained_log_file or self.config.log_file),
            archive_name=stats.archive_name if stats else "",
            original_size=stats.original_size if stats else 0,
            compressed_size=stats.compressed_size if stats else 0,
            deduplicated_size=stats.deduplicated_size if stats else 0,
            files_count=stats.files if stats else 0,
            repository_size=repo_size,
            transfer_speed_bytes_per_sec=transfer_speed,
            repository_check_date=repo_check_date,
            repository_check_status=repo_check_status,
            repository_next_check=repo_next_check,
        )

        try:
            return bs.save(self.config.status_dir)
        except OSError as exc:
            logger.warning("Could not save status: %s", exc)
            return None

    def _emit_lifecycle_finished(
        self,
        *,
        status: str,
        exit_code: int,
        duration: int,
        status_file: Path | None,
        reason: str = "",
        failure_code: str = "",
    ) -> None:
        try:
            from lifecycle_log import emit_lifecycle

            emit_lifecycle(
                "JOB",
                "finished",
                request_id=os.environ.get("BORG_UI_REQUEST_ID", ""),
                source=os.environ.get("BORG_UI_REQUEST_SOURCE", "backup_job"),
                actor=os.environ.get("BORG_UI_REQUEST_ACTOR", ""),
                job_key=self.config.job_id,
                run_id=os.environ.get("BORG_UI_RUN_ID", ""),
                group_id=os.environ.get("BORG_UI_GROUP_ID", ""),
                group_name=os.environ.get("BORG_UI_GROUP_NAME", ""),
                group_run_id=os.environ.get("BORG_UI_GROUP_RUN_ID", ""),
                status=status,
                exit_code=exit_code,
                duration_seconds=duration,
                log_file=str(self.config.retained_log_file or self.config.log_file),
                status_file=str(status_file or ""),
                failure_code=failure_code or self._failure_code,
                reason=reason,
            )
        except Exception:
            return

    def _get_repository_size(self) -> int:
        """
        Ermittelt Repository-Größe via 'borg info --json', mit Aufruf-/Exit-Log.

        Gibt cache.stats.unique_size zurück (deduplizierte Gesamtgröße).
        Fallback: 0 (bei fehlendem BORG_REPO oder Fehler).
        """
        if not self.config.borg_repo:
            return 0
        command = ["borg", "info", "--json", self.config.borg_repo]
        execution_log = BorgExecutionLog(command, logger.info)
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=30,
                env=os.environ.copy(),
            )
            execution_log.finished(result.returncode)
            if result.returncode == 0 and result.stdout:
                data = json.loads(result.stdout)
                return int(
                    data.get("cache", {}).get("stats", {}).get("unique_size", 0) or 0
                )
        except (subprocess.TimeoutExpired, OSError) as exc:
            execution_log.failed(exc)
        except (json.JSONDecodeError, ValueError):
            pass
        return 0

    def _get_repo_check_info(self) -> tuple:
        """Liest Repository-Check-Informationen aus dem Flag-File."""
        flag = self.config.borg_check_flag_file
        if flag is None or not flag.is_file():
            return "unknown", "unknown", "unknown"
        try:
            last_ts = flag.stat().st_mtime
            last_date = datetime.fromtimestamp(last_ts).strftime("%Y-%m-%d %H:%M:%S")
            interval_sec = self.config.borg_check_interval_days * 86400
            next_ts = last_ts + interval_sec
            next_date = datetime.fromtimestamp(next_ts).strftime("%Y-%m-%d")
            check_status = "overdue" if time.time() > next_ts else "ok"
            return last_date, check_status, next_date
        except OSError:
            return "unknown", "unknown", "unknown"

    def _extract_error_message(self, exit_code: int) -> str:
        """Extrahiert Fehlermeldung aus Log-Datei (max. 500 Zeichen)."""
        if exit_code == 0:
            return ""

        if self._final_msg:
            return self._final_msg[:500]

        if self.config.log_file.is_file():
            try:
                lines = self.config.log_file.read_text(encoding="utf-8").splitlines()
                pattern = re.compile(
                    r"(error|failed|warning|timeout|permission denied|lock|repository.*not found)",
                    re.IGNORECASE,
                )
                matches = [
                    re.sub(r"^\[.*?\]\s*", "", line)
                    for line in lines[-200:]
                    if pattern.search(line)
                ][:3]
                if matches:
                    return " ".join(matches)[:500]
            except OSError:
                pass

        fallback = {
            1: "Backup completed with warnings (check log for details)",
            2: "Backup failed with errors (check log for details)",
        }
        return fallback.get(exit_code, f"Backup failed with exit code {exit_code}")

    def _write_mini_log(self, suffix: str, lines: List[str]) -> None:
        """Schreibt einen kleinen Informations-Log für Skip-Szenarien."""
        try:
            self.config.log_dir.mkdir(parents=True, exist_ok=True)
            if self.config.job_id:
                from job_identity import job_log_filename
                filename = job_log_filename(self.config.job_name, self.config.backup_location,
                                            self.config.job_id, f"{self.config.date_tag}_{suffix}")
            else:
                filename = f"Borg-Backup_{self.config.backup_type}--{self.config.date_tag}_{suffix}.log"
            mini_log = self.config.log_dir / filename
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if self.config.job_id:
                lines = [f"Job: {self.config.job_name}", f"Job ID: {self.config.job_id}", *lines]
            content = "\n".join(f"[{ts}] {line}" for line in lines) + "\n"
            mini_log.write_text(content, encoding="utf-8")
        except OSError as exc:
            logger.warning("Could not write mini log: %s", exc)


# ---------------------------------------------------------------------------
# CLI (Smoke-Test / Diagnose)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    parser = argparse.ArgumentParser(
        description="backup_job.py - diagnostics and smoke test"
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("info", help="Show current configuration from environment variables")
    subparsers.add_parser(
        "check-parity", help="Check parity status (exit 0 when active)"
    )
    check_usb = subparsers.add_parser(
        "check-usb", help="Check USB mount (exit 0 when unavailable)"
    )
    check_usb.add_argument("mount_path", help="Path to the USB mount")

    args = parser.parse_args()

    cfg = BackupJobConfig.from_config(os.environ)

    if args.command == "info":
        print(f"job_name:            {cfg.job_name}")
        print(f"job_id:              {cfg.job_id}")
        print(f"backup_location:     {cfg.backup_location}")
        print(f"lock_file:           {cfg.lock_file}")
        print(f"log_dir:             {cfg.log_dir}")
        print(f"log_file:            {cfg.log_file}")
        print(f"backup_paths:        {[str(p) for p in cfg.backup_paths]}")
        print(f"exclude_paths:       {[str(p) for p in cfg.exclude_paths]}")
        print(f"borg_cache_dir:      {cfg.borg_cache_dir}")
        print(f"log_retention_days:  {cfg.log_retention_days}")
        print(f"status_dir:          {cfg.status_dir}")
        print(f"borg_repo:           {cfg.borg_repo or '(from BORG_REPO environment variable)'}")
        print(f"check_flag_file:     {cfg.borg_check_flag_file}")
        print(f"check_interval_days: {cfg.borg_check_interval_days}")
    elif args.command == "check-parity":
        job = BackupJob(cfg)
        job.check_parity()
        print("No active parity operation found.")
    elif args.command == "check-usb":
        job = BackupJob(cfg)
        job.check_usb_mount(Path(args.mount_path))
        print(f"USB-Mount OK: {args.mount_path}")
    else:
        parser.print_help()
