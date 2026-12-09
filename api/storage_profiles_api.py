"""
api/storage_profiles_api.py - Storagebox/SSH-Profilverwaltung.
"""
from __future__ import annotations

import ipaddress
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping

SSH_MODES = {"shell", "borg_serve"}


class SSHConnectionError(ValueError):
    """Report a field-specific validation error without echoing connection data."""

    def __init__(self, field: str):
        super().__init__({"user": "Invalid SSH user", "host": "Invalid SSH host",
                          "port": "SSH port must be a number from 1 to 65535"}[field])
        self.api_code = f"ssh_{field}_invalid"


def _ssh_host(host: str) -> str:
    """Return a bare IP or DNS name for SSH, rejecting malformed hosts and scoped addresses."""
    bracketed = host.startswith("[") and host.endswith("]")
    value = host[1:-1] if bracketed else host
    if ":" in value or bracketed:
        if "%" in value:
            raise SSHConnectionError("host")
        try:
            return str(ipaddress.IPv6Address(value))
        except ValueError:
            raise SSHConnectionError("host") from None
    if re.fullmatch(r"[0-9.]+", value):
        try:
            return str(ipaddress.IPv4Address(value))
        except ValueError:
            raise SSHConnectionError("host") from None
    name = value.removesuffix(".")
    if len(name) > 253 or not all(re.fullmatch(r"[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?", part)
                                  for part in name.split(".")):
        raise SSHConnectionError("host")
    return value


def ssh_connection(row: Mapping[str, object], *, default_port: str = "23", allow_incomplete: bool = False) -> tuple[str, str, str]:
    """Validate SSH fields and return user, bare host and decimal port.

    Drafts and partial transport metadata may omit user or host. Invalid values raise
    SSHConnectionError before any connection or persistence.
    """
    fields = {}
    for field in ("user", "host", "port"):
        raw = row.get(field, "")
        if field == "port" and type(raw) is int:
            raw = str(raw)
        if not isinstance(raw, str) or not raw.isprintable():
            raise SSHConnectionError(field)
        fields[field] = raw.strip()
    user, host, port = fields["user"], fields["host"], fields["port"] or default_port
    if (user or not allow_incomplete) and not re.fullmatch(r"[A-Za-z0-9._][A-Za-z0-9._-]{0,63}", user):
        raise SSHConnectionError("user")
    if host or not allow_incomplete:
        host = _ssh_host(host)
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise SSHConnectionError("port")
    return user, host, str(int(port))


def ssh_uri_authority(row: dict) -> str:
    """Build a validated Borg SSH authority with brackets around IPv6 addresses."""
    user, host, port = ssh_connection(row)
    return f"{user}@[{host}]:{port}" if ":" in host else f"{user}@{host}:{port}"


def normalize_ssh_mode(raw: str) -> str:
    value = str(raw or "").strip().lower().replace("-", "_")
    if value in {"borgserve", "borg_server", "borg_only", "restricted", "restricted_ssh"}:
        value = "borg_serve"
    return value if value in SSH_MODES else "shell"


def normalize_storage_base_path(raw: str) -> str:
    base = str(raw or "").strip()
    if not base:
        return "/./backup"
    if base.startswith("./"):
        return base
    if base.startswith("/./"):
        return base
    if "://" in base:
        return base
    if not base.startswith("/"):
        base = "/" + base
    if base != "/":
        base = base.rstrip("/")
    return base or "/./backup"


def storage_repo_base_path_for_uri(raw: str) -> str:
    base = str(raw or "").strip() or "/./backup"
    if base.startswith("./"):
        base = f"/{base}"
    elif not base.startswith("/"):
        base = f"/{base}"
    if base != "/":
        base = base.rstrip("/")
    return base or "/./backup"


def build_storage_repo_uri(profile: Dict[str, Any], type_id: str) -> str:
    user = str(profile.get("user") or "").strip()
    host = str(profile.get("host") or "").strip()
    base_path = storage_repo_base_path_for_uri(str(profile.get("base_path") or "/./backup"))
    type_part = re.sub(r"[^a-z0-9_]+", "-", str(type_id or "").strip().lower()).strip("-_")
    if not type_part:
        type_part = "job"
    if not user or not host:
        return ""
    return f"ssh://{ssh_uri_authority(profile)}{base_path}/borg-backup-{type_part}"


def normalize_storage_profile_rows(rows: List[Dict[str, Any]], *, validate: bool = True) -> List[Dict[str, str]]:
    """Normalize profile drafts. Read-only views may display invalid stored values for correction."""
    out: List[Dict[str, str]] = []
    seen: set[str] = set()
    for idx, row in enumerate(rows or []):
        if not isinstance(row, dict):
            continue
        key = str(row.get("key", "")).strip().lower()
        name = str(row.get("name", "")).strip()
        if not name and not key:
            continue
        if not key:
            key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or f"storage-{idx + 1}"
        if not name:
            name = key
        while key in seen:
            key = f"{key}-{idx + 1}"
        seen.add(key)
        if validate:
            user, host, port = ssh_connection(row, allow_incomplete=True)
        else:
            host = str(row.get("host", "")).strip()
            user = str(row.get("user", "")).strip()
            port = str(row.get("port", "23")).strip() or "23"
        base_path = normalize_storage_base_path(str(row.get("base_path", "/./backup")))
        target_type = str(row.get("target_type", "storagebox")).strip().lower() or "storagebox"
        ssh_mode = "borg_serve" if target_type == "borg_server" else normalize_ssh_mode(str(row.get("ssh_mode") or "shell"))
        if ssh_mode == "borg_serve":
            target_type = "borg_server"
        ssh_key_path = str(row.get("ssh_key_path", "")).strip()
        out.append({
            "key": key,
            "name": name,
            "host": host,
            "port": port,
            "user": user,
            "base_path": base_path,
            "target_type": target_type,
            "ssh_mode": ssh_mode,
            "ssh_key_path": ssh_key_path,
        })
    return out


def get_storage_profile_job_refs(ui_config: dict) -> Dict[str, List[str]]:
    from repository_context import profile_job_references
    return profile_job_references(ui_config, "storagebox")


def validate_storage_profile_usage_before_save(ui_config: dict, next_rows: List[Dict[str, str]]) -> None:
    refs = get_storage_profile_job_refs(ui_config)
    next_by_key = {
        str(r.get("key") or "").strip().lower(): r
        for r in next_rows
        if str(r.get("key") or "").strip()
    }
    for key, jobs in refs.items():
        if not jobs:
            continue
        row = next_by_key.get(key)
        if row is None:
            raise ValueError(
                f"Storage profile '{key}' cannot be removed because it is still used by {len(jobs)} job(s)."
            )
        missing = [
            label for field, label in (
                ("host", "Host"),
                ("user", "user"),
                ("base_path", "base path"),
            )
            if not str(row.get(field) or "").strip()
        ]
        if missing:
            raise ValueError(
                f"Storage profile '{key}' is still used by {len(jobs)} job(s) and cannot be saved incomplete. "
                f"Missing: {', '.join(missing)}."
            )


def validate_storage_profiles_complete_before_save(next_rows: List[Dict[str, str]]) -> None:
    for row in next_rows or []:
        key = str(row.get("key") or "").strip() or str(row.get("name") or "").strip() or "unknown"
        missing = [
            label for field, label in (
                ("name", "Name"),
                ("host", "Host"),
                ("user", "user"),
                ("base_path", "base path"),
            )
            if not str(row.get(field) or "").strip()
        ]
        if missing:
            raise ValueError(
                f"Storage profile '{key}' is incomplete. Missing: {', '.join(missing)}."
            )


def resolve_storage_profile(ui_config: dict, profile_key: str = "") -> dict:
    from storage_objects_api import settings_profiles_from_storages
    settings_payload = settings_profiles_from_storages(ui_config)
    rows = normalize_storage_profile_rows(
        settings_payload.get("storage_profiles") if isinstance(settings_payload.get("storage_profiles"), list) else [],
        validate=False,
    )
    if not rows:
        return {}
    wanted = str(profile_key or "").strip().lower()
    if wanted:
        for row in rows:
            if str(row.get("key", "")).strip().lower() == wanted:
                return row
    return rows[0]
