from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
API_ROOT = ROOT / "api"
RUNTIME_LIB = ROOT / "runtime" / "lib"
for path in (ROOT, API_ROOT, RUNTIME_LIB):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import apprise_profiles_api  # noqa: E402
from inventory_store import InventoryCorruptError  # noqa: E402


def _cfg(tmp_path: Path) -> dict:
    return {"BACKUP_SCRIPTS_DIR": str(tmp_path)}


def _ok_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        apprise_profiles_api,
        "validate_url",
        lambda url: type("Result", (), {"ok": bool(url), "message": "ok" if url else "empty"})(),
    )


def test_create_profile_writes_secret_and_returns_masked_metadata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)

    result = apprise_profiles_api.create_profile(config, {
        "id": "alerts-main",
        "name": "Alerts",
        "provider": "ntfy",
        "enabled": True,
        "selected_events": ["backup_failed", "restore_test_failed"],
        "timeout_seconds": 20,
        "retry_policy": {"attempts": 2, "backoff_seconds": 30},
        "priority": "high",
        "default": True,
        "url_template": "ntfy://{token}@{host}/{targets}",
        "url_fields": {"host": "example.test", "targets": "borg"},
        "apprise_url": "ntfy://token@example.test/borg",
    })

    profile = result["profile"]
    assert result["created"] is True
    assert profile["id"] == "alerts-main"
    assert profile["url_set"] is True
    assert "apprise_url" not in profile
    assert "ntfy://token" not in json.dumps(profile)
    assert profile["url_template"] == "ntfy://{token}@{host}/{targets}"
    assert profile["url_fields"] == {"host": "example.test", "targets": "borg"}

    secret = tmp_path / "secrets" / ".apprise-profile-alerts-main.url"
    assert secret.read_text(encoding="utf-8").strip() == "ntfy://token@example.test/borg"
    assert oct(secret.stat().st_mode & 0o777) == "0o600"

    store_text = (tmp_path / "config" / "apprise-profiles.json").read_text(encoding="utf-8")
    assert "ntfy://token" not in store_text
    assert json.loads(store_text)["profiles"][0]["provider"] == "ntfy"
    assert json.loads(store_text)["profiles"][0]["url_template"] == "ntfy://{token}@{host}/{targets}"
    assert json.loads(store_text)["profiles"][0]["url_fields"] == {"host": "example.test", "targets": "borg"}


def test_update_profile_preserves_write_only_secret_when_url_omitted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)
    apprise_profiles_api.create_profile(config, {
        "id": "alerts-main",
        "name": "Alerts",
        "apprise_url": "json://old-token@example.test",
    })

    updated = apprise_profiles_api.update_profile(config, "alerts-main", {
        "name": "New Alerts",
        "enabled": False,
        "url_template": "json://{token}@{host}",
        "url_fields": {"host": "example.test", "targets": "borg"},
    })

    assert updated["profile"]["name"] == "New Alerts"
    assert updated["profile"]["enabled"] is False
    assert updated["profile"]["url_set"] is True
    assert updated["profile"]["url_template"] == "json://{token}@{host}"
    assert updated["profile"]["url_fields"] == {"host": "example.test", "targets": "borg"}
    secret = tmp_path / "secrets" / ".apprise-profile-alerts-main.url"
    assert secret.read_text(encoding="utf-8").strip() == "json://old-token@example.test"


def test_profile_url_fields_are_sanitized_without_exposing_secret_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)

    result = apprise_profiles_api.create_profile(config, {
        "id": "alerts-main",
        "name": "Alerts",
        "provider": "ntfy",
        "url_template": "ntfy://{token}@{host}/{targets}",
        "url_fields": {
            "host": "ntfy.example.test",
            "targets": "borg",
            "token": "",
        },
        "apprise_url": "ntfy://secret-token@ntfy.example.test/borg",
    })

    profile = result["profile"]
    assert profile["url_template"] == "ntfy://{token}@{host}/{targets}"
    assert profile["url_fields"] == {"host": "ntfy.example.test", "targets": "borg"}
    assert "secret-token" not in json.dumps(profile)
    store_text = (tmp_path / "config" / "apprise-profiles.json").read_text(encoding="utf-8")
    assert "secret-token" not in store_text


def test_delete_referenced_profile_returns_conflict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)
    apprise_profiles_api.create_profile(config, {
        "id": "alerts-main",
        "name": "Alerts",
        "apprise_url": "json://token@example.test",
    })
    monkeypatch.setattr(apprise_profiles_api, "active_profile_references", lambda _config: {"alerts-main"})

    with pytest.raises(apprise_profiles_api.AppriseProfileConflict):
        apprise_profiles_api.delete_profile(config, "alerts-main")

    assert apprise_profiles_api.get_profile(config, "alerts-main")["profile"]["url_set"] is True


def test_delete_profile_removes_secret_when_unreferenced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)
    apprise_profiles_api.create_profile(config, {
        "id": "alerts-main",
        "name": "Alerts",
        "apprise_url": "json://token@example.test",
    })

    result = apprise_profiles_api.delete_profile(config, "alerts-main")

    assert result == {"deleted": True, "profile_id": "alerts-main", "secret_deleted": True}
    assert not (tmp_path / "secrets" / ".apprise-profile-alerts-main.url").exists()
    assert apprise_profiles_api.list_profiles(config)["profiles"] == []


def test_corrupt_profile_store_fails_closed(tmp_path: Path) -> None:
    config = _cfg(tmp_path)
    path = tmp_path / "config" / "apprise-profiles.json"
    path.parent.mkdir(parents=True)
    path.write_text("{not-json", encoding="utf-8")

    with pytest.raises(InventoryCorruptError, match="malformed JSON"):
        apprise_profiles_api.list_profiles(config)


def test_concurrent_creates_do_not_lose_profiles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)

    def create_one(idx: int) -> None:
        apprise_profiles_api.create_profile(config, {
            "id": f"alerts-{idx}",
            "name": f"Alerts {idx}",
            "apprise_url": f"json://token-{idx}@example.test",
        })

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(create_one, range(12)))

    profiles = apprise_profiles_api.list_profiles(config)["profiles"]
    assert {row["id"] for row in profiles} == {f"alerts-{idx}" for idx in range(12)}


@pytest.mark.parametrize("saved", [True, False])
def test_validate_and_test_profile_do_not_return_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, saved) -> None:
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)
    apprise_profiles_api.create_profile(config, {
        "id": "alerts-main",
        "name": "Alerts",
        "apprise_url": "json://token@example.test",
        "timeout_seconds": 120,
    })
    captured = {}

    def fake_send(url: str, *, title: str, body: str, timeout_seconds):
        captured["url"] = url
        captured["title"] = title
        captured["body"] = body
        captured["timeout"] = timeout_seconds
        return type("Result", (), {"ok": True, "message": "sent"})()

    monkeypatch.setattr(apprise_profiles_api, "send_test_notification", fake_send)

    validation = apprise_profiles_api.validate_profile_payload(config, {"apprise_url": "json://token@example.test"})
    payload = ({"profile_id": "alerts-main"} if saved else {
        "apprise_url": "json://token@example.test", "timeout_seconds": 7,
    })
    tested = apprise_profiles_api.test_profile(config, payload)

    assert validation["success"] is True
    assert validation["url_set"] is True
    assert tested["success"] is True
    assert captured["url"] == "json://token@example.test"
    assert captured["timeout"] == tested["timeout_seconds"] == (120 if saved else 7)
    assert "json://token" not in json.dumps(validation)
    assert "json://token" not in json.dumps(tested)


def test_validate_profile_uses_stored_secret_when_url_is_omitted(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)
    apprise_profiles_api.create_profile(config, {
        "id": "alerts-main",
        "name": "Alerts",
        "apprise_url": "json://token@example.test",
    })
    captured = {}

    def fake_validate(url: str):
        captured["url"] = url
        return type("Result", (), {"ok": bool(url), "message": "ok" if url else "empty"})()

    monkeypatch.setattr(apprise_profiles_api, "validate_url", fake_validate)

    validation = apprise_profiles_api.validate_profile_payload(config, {"profile_id": "alerts-main"})

    assert validation["success"] is True
    assert validation["url_set"] is True
    assert captured["url"] == "json://token@example.test"
    assert "json://token" not in json.dumps(validation)


def test_apprise_profile_http_routes_are_wired() -> None:
    source = (ROOT / "borg_backup_ui.py").read_text(encoding="utf-8")

    for route in (
        '"/api/notification-profiles"',
        '"/api/notification-profiles/providers"',
        '"/api/notification-profiles/validate"',
        '"/api/notification-profiles/test"',
    ):
        assert route in source
    assert "p.startswith(\"/api/notification-profiles\")" in source


@pytest.mark.parametrize("scheme,warning_code", [
    ("napi", "apprise_notificationapi_retired"),
    ("notificationapi", "apprise_notificationapi_retired"),
    ("NaPi", "apprise_notificationapi_retired"),
    ("chime", "apprise_chime_retired"),
    ("ChImE", "apprise_chime_retired"),
])
def test_retired_profile_warning_preserves_metadata_and_secret(tmp_path, monkeypatch, scheme, warning_code):
    # Model an existing 1.x profile, including generic profiles.
    original_validate = apprise_profiles_api.validate_url
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)
    apprise_profiles_api.create_profile(config, {
        "id": "old-alerts", "name": "Alerts", "provider": "apprise",
        "apprise_url": f"{scheme}://fake-client:fake-secret@example.test",
    })
    monkeypatch.setattr(apprise_profiles_api, "validate_url", original_validate)
    paths = [apprise_profiles_api.profile_store_path(config),
             apprise_profiles_api.profile_secret_path(config, "old-alerts")]
    before = [(path.read_bytes(), path.stat().st_mtime_ns) for path in paths]

    for _ in range(2):
        profile = apprise_profiles_api.list_profiles(config)["profiles"][0]
        assert profile["warning_code"] == warning_code
        assert profile["url_set"] and profile["enabled"]
        assert "fake-secret" not in json.dumps(profile)
        for operation in (apprise_profiles_api.validate_profile_payload, apprise_profiles_api.test_profile):
            result = operation(config, {"profile_id": "old-alerts"})
            assert not result["success"]
            assert result["message_code"] == warning_code
            assert "fake-secret" not in json.dumps(result)
    assert [(path.read_bytes(), path.stat().st_mtime_ns) for path in paths] == before

    # Only an explicit edit replaces the URL; the compatibility warning clears.
    _ok_validation(monkeypatch)
    updated = apprise_profiles_api.update_profile(config, "old-alerts", {
        "provider": "ntfy", "apprise_url": "ntfy://example.test/bbui",
    })
    assert "warning_code" not in updated["profile"]


def test_unreadable_secret_does_not_hide_other_profiles(tmp_path, monkeypatch):
    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)
    for pid in ("first-alerts", "second-alerts"):
        apprise_profiles_api.create_profile(config, {"id": pid, "apprise_url": "ntfy://example.test/bbui"})
    read_secret = apprise_profiles_api._read_secret

    def read(config, pid):
        if pid == "first-alerts":
            raise apprise_profiles_api.InventoryAccessError("unreadable")
        return read_secret(config, pid)

    monkeypatch.setattr(apprise_profiles_api, "_read_secret", read)
    profiles = apprise_profiles_api.list_profiles(config)["profiles"]
    assert len(profiles) == 2
    assert profiles[0]["warning_code"] == "apprise_secret_unreadable"
    assert "warning_code" not in profiles[1]


def test_compatibility_warnings_check_all_profiles_without_writes_or_delivery(tmp_path, monkeypatch):
    from apprise_adapter import AppriseDeliveryResult

    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)
    urls = {
        'native-active': 'https://example.test/notify/fake-secret',
        'native-disabled': 'https://example.test/hooks/fake-secret',
        'optional': 'mqtt://example.test/topic',
        'valid': 'jsons://example.test/notify',
    }
    for pid, url in urls.items():
        apprise_profiles_api.create_profile(config, {
            'id': pid, 'name': pid, 'apprise_url': url,
            'enabled': pid != 'native-disabled', 'default': pid == 'native-active',
            'selected_events': ['backup_failed'], 'timeout_seconds': 23,
            'retry_policy': {'attempts': 2, 'backoff_seconds': 7},
        })
    paths = [apprise_profiles_api.profile_store_path(config)] + [
        apprise_profiles_api.profile_secret_path(config, pid) for pid in urls]
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in paths}
    checked = []

    def validate(url):
        checked.append(url)
        code = ('apprise_native_url_rejected' if url.startswith('https:') else
                'apprise_provider_unavailable' if url.startswith('mqtt:') else '')
        return AppriseDeliveryResult(not code, 'safe', code)

    monkeypatch.setattr(apprise_profiles_api, 'validate_url', validate)
    monkeypatch.setattr(apprise_profiles_api, 'send_test_notification',
                        lambda *_a, **_kw: pytest.fail('Compatibility inspection sent a notification'))
    for _ in range(2):
        rows = apprise_profiles_api.list_profiles(config)['profiles']
        assert rows[0]['warning_code'] == rows[1]['warning_code'] == 'apprise_native_url_rejected'
        assert rows[1]['enabled'] is False
        assert rows[2]['warning_code'] == 'apprise_provider_unavailable'
        assert 'warning_code' not in rows[3]
        assert all(row['timeout_seconds'] == 23 and row['retry_policy']['attempts'] == 2 for row in rows)
        assert rows[0]['default'] is True
        assert 'fake-secret' not in json.dumps(rows)
    assert checked == list(urls.values()) * 2
    assert before == {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in paths}

    # Metadata-only edits retain an incompatible URL and its warning.
    edited = apprise_profiles_api.update_profile(config, 'native-active', {'name': 'Renamed'})['profile']
    assert edited['warning_code'] == 'apprise_native_url_rejected'
    secret = apprise_profiles_api.profile_secret_path(config, 'native-active')
    assert (secret.read_bytes(), secret.stat().st_mtime_ns) == before[secret]
    with pytest.raises(ValueError):
        apprise_profiles_api.update_profile(config, 'native-active', {'apprise_url': urls['native-active']})
    assert (secret.read_bytes(), secret.stat().st_mtime_ns) == before[secret]
    corrected = 'apprises://example.test/fake-secret?version=1'
    result = apprise_profiles_api.update_profile(config, 'native-active', {'apprise_url': corrected})
    assert 'warning_code' not in result['profile']
    assert secret.read_text().strip() == corrected
    assert result['profile']['id'] == 'native-active' and result['profile']['default'] is True


def test_missing_secret_and_runtime_failure_remain_visible_without_leaks(tmp_path, monkeypatch):
    from apprise_adapter import AppriseDeliveryResult

    _ok_validation(monkeypatch)
    config = _cfg(tmp_path)
    for pid in ('missing', 'unavailable'):
        apprise_profiles_api.create_profile(config, {'id': pid, 'apprise_url': 'jsons://example.test/secret'})
    apprise_profiles_api.profile_secret_path(config, 'missing').unlink()

    def validate(url):
        if not url:
            return AppriseDeliveryResult(False, 'Missing', 'apprise_url_missing')
        raise apprise_profiles_api.AppriseAdapterError('Runtime unavailable')

    monkeypatch.setattr(apprise_profiles_api, 'validate_url', validate)
    rows = apprise_profiles_api.list_profiles(config)['profiles']
    assert rows[0]['warning_code'] == 'apprise_url_missing' and not rows[0]['url_set']
    assert rows[1]['warning_code'] == 'apprise_runtime_unavailable'
    assert 'example.test' not in json.dumps(rows)
