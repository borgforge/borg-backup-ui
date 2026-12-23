"""Explicit job settings, independent of the former backup type (#495)."""

import re
from decimal import Decimal

JOB_SETTINGS_SCHEMA = 5
DEFAULT_COMPRESSION = "lz4"
DEFAULT_RETENTION = {"daily": "7", "weekly": "4", "monthly": "6", "yearly": "3"}
DEFAULT_ICON = "archive"


class JobSettingsError(ValueError):
    api_code = "job_settings_invalid"


def upload_limit_kib(job: dict) -> int:
    """Return Borg's whole KiB/s for an SSH job, rounding down to respect the cap.

    Missing or null means unlimited. Reject malformed or sub-KiB/s limits so
    a requested cap cannot accidentally become Borg's unlimited rate (zero).
    """
    limit = job.get("upload_limit")
    if limit is None:
        return 0
    if (job.get("location") != "storagebox" or not isinstance(limit, dict)
            or set(limit) != {"unit", "value"}):
        raise JobSettingsError("Upload limits require an SSH target and a rate with a unit.")
    unit = limit.get("unit")
    value = str(limit.get("value"))
    factors = {"Mbit/s": 125_000, "MB/s": 1_000_000, "KiB/s": 1024}
    if not isinstance(unit, str) or unit not in factors or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,3})?", value):
        raise JobSettingsError("Invalid upload limit or unit.")
    rate = Decimal(value) * factors[unit] / 1024
    if rate < 1 or (unit == "KiB/s" and rate != int(rate)):
        raise JobSettingsError("Upload limit must be at least 1 KiB/s and integral for KiB/s.")
    return int(rate)


def explicit_job_settings(meta: dict) -> tuple[str, dict[str, str]]:
    compression = str(meta.get("compression") or "").strip()
    if not compression:
        raise JobSettingsError("Job compression is missing. Edit and save the job settings.")
    source = meta.get("retention")
    if not isinstance(source, dict):
        raise JobSettingsError("Job retention is missing. Edit and save the job settings.")
    from runtime.lib.retention_policy import normalize_retention
    return compression, normalize_retention(source)
