"""
api/auth_store.py - Auth-, User- und Session-Store-Helfer.

Dieses Modul kapselt persistente Auth-Dateien, Passwort-Hashing und kleine
Normalisierungshelfer. HTTP-spezifisches Verhalten bleibt in borg_backup_ui.py.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import secrets
from pathlib import Path


class UsersStoreError(RuntimeError):
    """Raised when an existing user store cannot be trusted."""


def data_root(config: dict) -> Path:
    return Path(str(config.get("BACKUP_SCRIPTS_DIR", "/boot/config/borg-backup")).strip() or "/boot/config/borg-backup")


def api_token_file(config: dict) -> Path:
    return data_root(config) / "config" / ".api-token"


def homepage_widget_token_file(config: dict) -> Path:
    return data_root(config) / "config" / ".homepage-widget-token"


def read_homepage_widget_token(config: dict) -> str:
    """Read the optional read-only widget token without creating one."""
    token_file = homepage_widget_token_file(config)
    if not token_file.is_file():
        return ""
    try:
        return token_file.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def homepage_widget_token_status(config: dict) -> dict:
    return {"configured": bool(read_homepage_widget_token(config))}


def rotate_homepage_widget_token(config: dict) -> str:
    """Create a new private widget token and atomically replace the old one.

    Returns the new token for the settings response. The token file is written
    with restrictive permissions; filesystem errors propagate.
    """
    token_file = homepage_widget_token_file(config)
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(32)
    tmp = token_file.with_name(f".{token_file.name}.{secrets.token_hex(8)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"{token}\n")
        os.replace(tmp, token_file)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
    try:
        os.chmod(token_file, 0o600)
    except OSError:
        pass
    return token


def revoke_homepage_widget_token(config: dict) -> bool:
    """Delete the optional widget token and report whether one existed."""
    token_file = homepage_widget_token_file(config)
    if not token_file.exists():
        return False
    token_file.unlink()
    return True


def load_or_create_api_token(config: dict) -> str:
    """Read the internal API token or create one if absent or empty.

    Token creation writes persistent state; file read/write errors during
    creation propagate to the caller.
    """
    token_file = api_token_file(config)
    token_file.parent.mkdir(parents=True, exist_ok=True)
    if token_file.exists():
        try:
            token = token_file.read_text(encoding="utf-8").strip()
            if token:
                return token
        except OSError:
            pass
    token = secrets.token_hex(32)
    token_file.write_text(f"{token}\n", encoding="utf-8")
    try:
        os.chmod(token_file, 0o600)
    except OSError:
        pass
    return token


def parse_cookie_header(raw_cookie: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in str(raw_cookie or "").split(";"):
        chunk = part.strip()
        if not chunk or "=" not in chunk:
            continue
        key, val = chunk.split("=", 1)
        out[key.strip()] = val.strip()
    return out


def users_file(config: dict) -> Path:
    return data_root(config) / "config" / "users.json"


def sessions_file(config: dict) -> Path:
    return data_root(config) / "config" / "sessions.json"


def default_users_store() -> dict:
    return {
        "schema_version": 1,
        "users": [],
        "security": {
            "session_timeout_minutes": 30,
            "password_policy": {"min_length": 12},
        },
    }


SESSION_SCHEMA = 2
_SESSION_FIELDS = frozenset({
    "sid_sha256", "mode", "username", "role", "session_version", "created_at", "last_seen_at", "expires_at",
})


def session_digest(cookie: str) -> str:
    """Return the lookup digest for a browser credential, or no key for an absent cookie."""
    return hashlib.sha256(cookie.encode("utf-8")).hexdigest() if cookie else ""


def default_sessions_store() -> dict:
    """Return a fresh empty digest-only browser session store."""
    return {"schema_version": SESSION_SCHEMA, "sessions": []}


def _valid_session_row(row: object) -> bool:
    """Reject legacy credentials, unexpected fields and malformed digest keys."""
    if not isinstance(row, dict) or not row.keys() <= _SESSION_FIELDS:
        return False
    digest = row.get("sid_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        return False
    for field in ("created_at", "last_seen_at", "expires_at"):
        value = row.get(field, 0)
        if type(value) not in (int, float) or not 0 <= value < math.inf:
            return False
    return all(isinstance(row.get(field), str) or row.get(field) is None
               for field in ("mode", "username", "role", "session_version"))


def read_users_store(config: dict) -> dict:
    """Read the authentication store or supply defaults when absent.

    Raises UsersStoreError for an existing unreadable or invalid store rather
    than replacing it.
    """
    fp = users_file(config)
    if not fp.exists():
        return default_users_store()
    try:
        raw = json.loads(fp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        raise UsersStoreError(
            f"Authentication user store is unreadable or invalid: {fp}"
        ) from exc

    if not isinstance(raw, dict):
        raise UsersStoreError(f"Authentication user store has an invalid structure: {fp}")
    if "users" not in raw:
        raise UsersStoreError(f"Authentication user store has no users list: {fp}")

    users = raw.get("users")
    security = raw.get("security", {})
    if not isinstance(users, list) or any(not isinstance(user, dict) for user in users):
        raise UsersStoreError(f"Authentication user store has an invalid users list: {fp}")
    if not isinstance(security, dict):
        raise UsersStoreError(f"Authentication user store has invalid security settings: {fp}")

    raw.setdefault("schema_version", 1)
    raw["users"] = users
    raw["security"] = security
    return raw


def write_users_store(config: dict, data: dict) -> None:
    fp = users_file(config)
    fp.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp = fp.with_suffix(".json.tmp")
    tmp.write_text(payload, encoding="utf-8")
    os.replace(tmp, fp)
    try:
        os.chmod(fp, 0o600)
    except OSError:
        pass


def read_sessions_store(config: dict) -> dict:
    """Load only version 2 session rows. Never authenticate via legacy identifiers."""
    try:
        raw = json.loads(sessions_file(config).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default_sessions_store()
    if (not isinstance(raw, dict) or raw.get("schema_version") != SESSION_SCHEMA
            or not isinstance(raw.get("sessions"), list)):
        return default_sessions_store()
    return {"schema_version": SESSION_SCHEMA, "sessions": [row for row in raw["sessions"] if _valid_session_row(row)]}


def write_sessions_store(config: dict, data: dict) -> None:
    """Atomically persist digest-only rows. Reject unsafe input before touching the store."""
    rows = data.get("sessions")
    if (data.get("schema_version") != SESSION_SCHEMA or not isinstance(rows, list)
            or not all(_valid_session_row(row) for row in rows)):
        raise ValueError("Invalid browser session store")
    if __package__:
        from .inventory_store import atomic_write_json
    else:
        from inventory_store import atomic_write_json

    atomic_write_json(sessions_file(config), {"schema_version": SESSION_SCHEMA, "sessions": rows})


def normalize_username(name: str) -> str:
    return str(name or "").strip().lower()


def has_active_admin(config: dict) -> bool:
    store = read_users_store(config)
    for u in store.get("users", []):
        if not isinstance(u, dict):
            continue
        if not bool(u.get("enabled", True)):
            continue
        if str(u.get("role", "")).strip().lower() == "admin":
            return True
    return False


def has_any_users(config: dict) -> bool:
    store = read_users_store(config)
    users = store.get("users", [])
    return isinstance(users, list) and len(users) > 0


def hash_password(password: str, *, salt: str | None = None, iterations: int = 200000) -> str:
    s = salt or secrets.token_hex(16)
    it = max(10000, int(iterations or 200000))
    dk = hashlib.pbkdf2_hmac("sha256", str(password or "").encode("utf-8"), s.encode("utf-8"), it)
    return f"pbkdf2_sha256${it}${s}${dk.hex()}"


def verify_password_hash(password: str, encoded: str) -> bool:
    raw = str(encoded or "")
    parts = raw.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    _, it_str, salt, _hash_hex = parts
    try:
        it = max(10000, int(it_str))
    except ValueError:
        return False
    probe = hash_password(password, salt=salt, iterations=it)
    return secrets.compare_digest(probe, raw)


def safe_user_view(u: dict) -> dict:
    return {
        "id": str(u.get("id", "")).strip(),
        "username": str(u.get("username", "")).strip(),
        "role": str(u.get("role", "")).strip().lower(),
        "enabled": bool(u.get("enabled", True)),
        "created_at": str(u.get("created_at", "")).strip(),
        "updated_at": str(u.get("updated_at", "")).strip(),
        "last_login_at": str(u.get("last_login_at", "")).strip(),
    }


def load_ui_auth_config(config: dict) -> dict:
    timeout_default = 30
    try:
        from config_api import read_expanded_conf
        conf = read_expanded_conf(config)
        timeout_default = int(str(conf.get("UI_SESSION_TIMEOUT_MINUTES", "30")).strip() or "30")
    except (ImportError, OSError, ValueError, TypeError, AttributeError):
        timeout_default = int(str(config.get("UI_SESSION_TIMEOUT_MINUTES", "30")).strip() or "30")

    return {
        "enabled": True,
        "password_hash": "",
        "salt": "",
        "iterations": 200000,
        "session_timeout_minutes": max(5, timeout_default),
    }
