"""Central startup migration coverage for browser session credentials."""

import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))

from auth_store import read_sessions_store, session_digest, sessions_file, write_sessions_store
from migrations import registry, session_digests_v2 as migration


@pytest.fixture
def session_config(tmp_path, monkeypatch):
    """Run the registered session migration against an isolated legacy store."""
    assert migration in registry.MIGRATIONS
    monkeypatch.setattr(registry, "MIGRATIONS", [migration])
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    path = sessions_file(config)
    path.parent.mkdir()
    path.write_text(json.dumps({"schema_version": 1, "sessions": [
        {"sid": "synthetic-legacy-credential", "username": "anna", "expires_at": 9999999999},
    ]}))
    return config


def test_upgrade_retires_old_sessions_once_without_copying_tokens(session_config):
    config = session_config
    path = sessions_file(config)
    original = path.read_bytes()
    assert read_sessions_store(config)["sessions"] == []
    result = registry.run_startup_migrations(config)
    assert result["applied"] == [migration.MIGRATION_ID]
    assert json.loads(path.read_text()) == {"schema_version": 2, "sessions": []}
    assert result["results"][migration.MIGRATION_ID]["details"]["revoked_sessions"] == 1
    assert "synthetic-legacy-credential" not in json.dumps(result)
    assert all(b"synthetic-legacy-credential" not in f.read_bytes()
               for f in path.parent.rglob("*") if f.is_file())
    state = registry.read_central_migration_state(config)["migrations"][migration.MIGRATION_ID]
    assert state["state"] == "applied" and state["applied_at"]
    write_sessions_store(config, {"schema_version": 2, "sessions": [{"sid_sha256": session_digest("new")}]})
    before = path.stat()
    assert registry.run_startup_migrations(config)["applied"] == []
    assert migration.apply(config)["status"] == "not_applicable"
    assert path.stat().st_ino == before.st_ino
    assert read_sessions_store(config)["sessions"][0]["sid_sha256"] == session_digest("new")
    path.write_bytes(original)
    assert registry.run_startup_migrations(config)["applied"] == [migration.MIGRATION_ID]


def test_migration_write_failure_keeps_original_and_blocks_later_steps(session_config, monkeypatch):
    config = session_config
    path = sessions_file(config)
    before = path.read_bytes()

    class Later:
        MIGRATION_ID = "later"
        INTRODUCED_IN = "test"

        @staticmethod
        def detect(config):
            pytest.fail("Later migration ran after failure")

    def fail_write(*args):
        raise OSError("Storage unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(registry, "MIGRATIONS", [migration, Later])
        patch.setattr(migration, "write_sessions_store", fail_write)
        result = registry.run_startup_migrations(config)
    assert result["failed"] == [migration.MIGRATION_ID] and result["blocked"] == ["later"]
    assert path.read_bytes() == before
    assert "synthetic-legacy-credential" not in json.dumps(result)
    assert registry.run_startup_migrations(config)["applied"] == [migration.MIGRATION_ID]


@pytest.mark.parametrize("data", ["invalid", '{"schema_version": 3, "sessions": []}'])
def test_unknown_format_stops_without_overwrite(session_config, data):
    path = sessions_file(session_config)
    path.write_text(data)
    result = registry.run_startup_migrations(session_config)
    assert result["failed"] == [migration.MIGRATION_ID]
    assert path.read_text() == data


def test_no_session_file_needs_no_migration(tmp_path):
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    assert not migration.detect(config)["required"]
    assert not sessions_file(config).exists()
