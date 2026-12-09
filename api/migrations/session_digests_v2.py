"""Invalidate browser credentials that could have been copied from older backups."""

from __future__ import annotations

import json
import uuid

from auth_store import SESSION_SCHEMA, default_sessions_store, sessions_file, write_sessions_store
from .audit import write_pending_state

MIGRATION_ID = "session_digests_v2"
INTRODUCED_IN = "2026.12.09"
RECHECK_AFTER_FINAL = True


def detect(config: dict) -> dict:
    """Identify restored or pre-upgrade session files without returning credentials.

    Unknown formats and read failures stop migration rather than overwriting data.
    """
    path = sessions_file(config)
    if path.is_symlink():
        raise ValueError("Browser session store must be a regular file")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"required": False}
    except ValueError:
        raise ValueError("Unreadable browser session store") from None
    if not isinstance(raw, dict) or not isinstance(raw.get("sessions"), list):
        raise ValueError("Invalid browser session store")
    schema = raw.get("schema_version", 1)
    if type(schema) is not int or schema not in (1, SESSION_SCHEMA):
        raise ValueError("Unsupported browser session store version")
    legacy = schema == 1 or any(isinstance(row, dict) and "sid" in row for row in raw["sessions"])
    return {"required": legacy, "affected_sessions": len(raw["sessions"]) if legacy else 0}


def apply(config: dict) -> dict:
    """Atomically expire legacy sessions without copying bearer credentials to a snapshot.

    Account data and passwords are untouched. A repeated run keeps new digest sessions.
    """
    plan = detect(config)
    if not plan["required"]:
        return {"status": "not_applicable"}
    run_id = str(uuid.uuid4())
    write_pending_state(config, migration_id=MIGRATION_ID, introduced_in=INTRODUCED_IN,
                        run_id=run_id, source_classification="legacy_browser_sessions")
    write_sessions_store(config, default_sessions_store())
    return {
        "status": "applied",
        "details": {
            "run_id": run_id,
            "affected_files": ["config/sessions.json"],
            "revoked_sessions": plan["affected_sessions"],
            "actions": ["Expired legacy browser sessions and initialized digest-only storage"],
        },
    }
