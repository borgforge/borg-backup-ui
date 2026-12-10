from io import BytesIO
import json
from pathlib import Path
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from api.auth_store import (
    UsersStoreError,
    hash_password,
    parse_cookie_header,
    read_sessions_store,
    session_digest,
    read_users_store,
    verify_password_hash,
    write_sessions_store,
    write_users_store,
)
from api.admin_recovery import (
    create_admin_recovery_token,
    describe_admin_recovery_token,
    list_admin_users,
    load_control_page_config,
    recover_admin_access,
    recover_admin_access_with_token,
    recovery_tokens_file,
)
from borg_backup_ui import BackupUIHandler
from api.restore_api import _validate_target_dir
from startup_state import migration_maintenance_state, set_startup_state


def _make_handler() -> BackupUIHandler:
    h = BackupUIHandler.__new__(BackupUIHandler)
    h.headers = {}
    h.config = {}
    return h


def _render_auth_page(method_name: str) -> str:
    handler = _make_handler()
    handler.wfile = BytesIO()
    handler._bootstrap_required = lambda: method_name == "_serve_setup_admin_page"
    handler._ui_auth_enabled = lambda: True
    handler.send_response = lambda _status: None
    handler.send_header = lambda _name, _value: None
    handler.end_headers = lambda: None

    getattr(handler, method_name)()
    return handler.wfile.getvalue().decode("utf-8")


def test_verify_password_hash_accepts_valid_password():
    encoded = hash_password("secret-123")
    assert verify_password_hash("secret-123", encoded) is True


def test_verify_password_hash_rejects_invalid_password():
    encoded = hash_password("secret-123")
    assert verify_password_hash("wrong-password", encoded) is False


def test_parse_cookie_header_ignores_invalid_parts():
    assert parse_cookie_header("bbui_session=sid-1; invalid; theme=dark") == {
        "bbui_session": "sid-1",
        "theme": "dark",
    }


def test_login_page_uses_shared_language_preference_and_localized_error_codes():
    html = _render_auth_page("_serve_login_page")

    assert '/ui/js/components/i18n.js' in html
    assert 'data-i18n="auth.loginTitle"' in html
    assert 'data-i18n="auth.username"' in html
    assert "api.errors.${code}" in html
    assert "d.message" not in html
    assert "Login fehlgeschlagen" not in html


def test_setup_page_uses_shared_language_preference_and_localized_error_codes():
    html = _render_auth_page("_serve_setup_admin_page")

    assert '/ui/js/components/i18n.js' in html
    assert 'data-i18n="auth.setupTitle"' in html
    assert 'data-i18n="auth.passwordHint"' in html
    assert 'data-i18n="auth.passwordConfirm"' in html
    assert "auth.errors.passwordTooShort" in html
    assert "auth.errors.passwordMismatch" in html
    assert "api.errors.${code}" in html
    assert "d.message" not in html
    assert "Setup fehlgeschlagen" not in html


def test_auth_store_writes_users_and_sessions_atomically(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    write_users_store(cfg, {"schema_version": 1, "users": [{"username": "admin"}]})
    write_sessions_store(cfg, {"schema_version": 2, "sessions": [{"sid_sha256": session_digest("s1")}]})

    assert read_users_store(cfg)["users"][0]["username"] == "admin"
    assert read_sessions_store(cfg)["sessions"][0]["sid_sha256"] == session_digest("s1")
    assert (tmp_path / "config" / "users.json").stat().st_mode & 0o777 == 0o600
    assert (tmp_path / "config" / "sessions.json").stat().st_mode & 0o777 == 0o600


def test_admin_recovery_resets_existing_admin_and_invalidates_sessions(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    write_users_store(cfg, {
        "schema_version": 1,
        "users": [{
            "id": "u_existing",
            "username": "admin",
            "password_hash": hash_password("old-password-value"),
            "role": "admin",
            "enabled": True,
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
            "last_login_at": "2026-01-02T00:00:00Z",
        }],
        "security": {"session_timeout_minutes": 30, "password_policy": {"min_length": 12}},
    })
    write_sessions_store(cfg, {"schema_version": 2, "sessions": [{"sid_sha256": session_digest("s1"), "username": "admin"}]})

    result = recover_admin_access(cfg, "Admin", "new-password-value")

    store = read_users_store(cfg)
    user = store["users"][0]
    assert result["ok"] is True
    assert result["action"] == "reset"
    assert result["username"] == "admin"
    assert verify_password_hash("new-password-value", user["password_hash"]) is True
    assert user["role"] == "admin"
    assert user["enabled"] is True
    assert read_sessions_store(cfg)["sessions"] == []
    backup_file = Path(result["backup_file"])
    assert backup_file.is_file()
    assert backup_file.stat().st_mode & 0o777 == 0o600
    assert "new-password-value" not in (tmp_path / "config" / "users.json").read_text(encoding="utf-8")


def test_admin_recovery_rejects_missing_admin_user(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}

    with pytest.raises(ValueError, match="Admin user was not found"):
        recover_admin_access(cfg, "owner.user", "created-password-value")


def test_admin_recovery_lists_existing_admin_users(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    write_users_store(cfg, {
        "schema_version": 1,
        "users": [
            {"username": "viewer", "role": "viewer", "enabled": True},
            {"username": "Root.Admin", "role": "admin", "enabled": False},
            {"username": "admin", "role": "admin", "enabled": True},
        ],
        "security": {"session_timeout_minutes": 30},
    })

    assert list_admin_users(cfg) == [
        {"username": "admin", "enabled": True},
        {"username": "root.admin", "enabled": False},
    ]


@pytest.mark.parametrize(
    ("username", "password", "message"),
    [
        ("root user", "valid-password-value", "Username is invalid"),
        ("admin", "short", "Password must contain at least 12 characters"),
    ],
)
def test_admin_recovery_validates_inputs(tmp_path: Path, username: str, password: str, message: str):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}

    with pytest.raises(ValueError, match=message):
        recover_admin_access(cfg, username, password)


def test_admin_recovery_token_resets_password_once_without_storing_plain_token(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    write_users_store(cfg, {
        "schema_version": 1,
        "users": [{
            "id": "u_existing",
            "username": "admin",
            "password_hash": hash_password("old-password-value"),
            "role": "admin",
            "enabled": True,
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
            "last_login_at": "",
        }],
        "security": {"session_timeout_minutes": 30, "password_policy": {"min_length": 12}},
    })
    write_sessions_store(cfg, {"schema_version": 2, "sessions": [{"sid_sha256": session_digest("s1"), "username": "admin"}]})

    token_result = create_admin_recovery_token(cfg, "admin")
    token = token_result["token"]

    token_store = recovery_tokens_file(cfg).read_text(encoding="utf-8")
    assert token not in token_store
    assert token_result["username"] == "admin"
    token_info = describe_admin_recovery_token(cfg, token)
    assert token_info["valid"] is True
    assert token_info["username"] == "admin"

    result = recover_admin_access_with_token(cfg, token, "new-password-value")

    assert result["ok"] is True
    assert result["username"] == "admin"
    assert result["token_consumed"] is True
    assert verify_password_hash("new-password-value", read_users_store(cfg)["users"][0]["password_hash"]) is True
    assert read_sessions_store(cfg)["sessions"] == []

    with pytest.raises(ValueError, match="Admin recovery link is invalid or expired"):
        recover_admin_access_with_token(cfg, token, "another-password-value")


def test_admin_recovery_token_rejects_expired_link(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    write_users_store(cfg, {
        "schema_version": 1,
        "users": [{"username": "admin", "password_hash": hash_password("old-password-value"), "role": "admin", "enabled": True}],
        "security": {"session_timeout_minutes": 30},
    })
    token = create_admin_recovery_token(cfg, "admin")["token"]
    store_path = recovery_tokens_file(cfg)
    store = json.loads(store_path.read_text(encoding="utf-8"))
    store["tokens"][0]["expires_at"] = 1
    store_path.write_text(json.dumps(store), encoding="utf-8")

    with pytest.raises(ValueError, match="Admin recovery link is invalid or expired"):
        recover_admin_access_with_token(cfg, token, "new-password-value")


def test_control_page_config_loader_reads_data_root(tmp_path: Path):
    plugin_dir = tmp_path / "plugin"
    plugin_dir.mkdir()
    (plugin_dir / "borg_backup_ui.conf").write_text(
        'PORT=8765\nBACKUP_SCRIPTS_DIR="/mnt/user/borg-data"\n',
        encoding="utf-8",
    )

    cfg = load_control_page_config(plugin_dir)

    assert cfg["BACKUP_SCRIPTS_DIR"] == "/mnt/user/borg-data"


def test_admin_recovery_page_posts_token_to_public_api_and_shows_admin(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    write_users_store(cfg, {
        "schema_version": 1,
        "users": [{"username": "admin", "password_hash": hash_password("old-password-value"), "role": "admin", "enabled": True}],
        "security": {"session_timeout_minutes": 30},
    })
    token = create_admin_recovery_token(cfg, "admin")["token"]
    handler = _make_handler()
    handler.config = cfg
    handler.wfile = BytesIO()
    handler._bootstrap_required = lambda: False
    handler.send_response = lambda _status: None
    handler.send_header = lambda _name, _value: None
    handler.end_headers = lambda: None

    handler._serve_admin_recovery_page(f"token={token}")
    html = handler.wfile.getvalue().decode("utf-8")

    assert "auth.recoveryTitle" in html
    assert "auth.recoveryAccount" in html
    assert "/api/auth/admin-recovery" in html
    assert "admin" in html
    assert token not in html
    assert 'new URLSearchParams(window.location.search).get("token")' in html
    assert "current_password" not in html


def test_admin_recovery_api_consumes_token_and_clears_live_sessions(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    write_users_store(cfg, {
        "schema_version": 1,
        "users": [{"username": "admin", "password_hash": hash_password("old-password-value"), "role": "admin", "enabled": True}],
        "security": {"session_timeout_minutes": 30},
    })
    token = create_admin_recovery_token(cfg, "admin")["token"]
    handler = _make_handler()
    handler.config = cfg
    handler._read_json_body = lambda: {
        "token": token,
        "password": "new-password-value",
        "password_confirm": "new-password-value",
    }
    handler._security_audit = lambda *args, **kwargs: None
    handler._extra_response_headers = []
    type(handler)._UI_SESSIONS = {"sid1": {"username": "admin"}}

    result = handler._post_auth_admin_recovery()

    assert result == {"ok": True, "username": "admin", "sessions_invalidated": True}
    assert type(handler)._UI_SESSIONS == {}
    assert verify_password_hash("new-password-value", read_users_store(cfg)["users"][0]["password_hash"]) is True


@pytest.mark.parametrize(
    "payload",
    [
        "{invalid-json",
        "[]",
        "{}",
        '{"users": {"admin": true}}',
        '{"users": [], "security": []}',
    ],
)
def test_existing_invalid_users_store_fails_closed(tmp_path: Path, payload: str):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    users_path = tmp_path / "config" / "users.json"
    users_path.parent.mkdir(parents=True)
    users_path.write_text(payload, encoding="utf-8")

    with pytest.raises(UsersStoreError, match="Authentication user store"):
        read_users_store(cfg)


def test_missing_users_store_still_requires_initial_admin_setup(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    h = _make_handler()
    h.config = cfg

    assert read_users_store(cfg)["users"] == []
    assert h._bootstrap_required() is True
    assert h._ui_auth_enabled() is False


def test_existing_empty_users_store_does_not_reopen_bootstrap(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    users_path = tmp_path / "config" / "users.json"
    users_path.parent.mkdir(parents=True)
    users_path.write_text('{"schema_version": 1, "users": [], "security": {}}', encoding="utf-8")
    h = _make_handler()
    h.config = cfg

    assert h._bootstrap_required() is False
    assert h._ui_auth_enabled() is True


def test_corrupt_users_store_blocks_bootstrap_sessions_and_api(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    users_path = tmp_path / "config" / "users.json"
    users_path.parent.mkdir(parents=True)
    users_path.write_text("{broken", encoding="utf-8")
    h = _make_handler()
    h.config = cfg
    h.command = "GET"
    errors = []
    h._send_api_error = lambda status, code, message, *, request_id: errors.append(
        (status, code, message, request_id)
    )

    assert h._bootstrap_required() is False
    assert h._ui_auth_enabled() is True
    assert h._is_ui_session_valid() is False
    assert h._authorize_api_request("/api/status", "req-corrupt") is False
    assert errors[0][0:2] == (503, "auth_store_unavailable")


def test_static_file_serving_rejects_paths_outside_ui_root(tmp_path: Path):
    ui_root = tmp_path / "ui"
    ui_root.mkdir()
    outside = tmp_path / "private.txt"
    outside.write_text("private", encoding="utf-8")
    h = _make_handler()
    h.wfile = BytesIO()
    errors = []
    h.send_error = lambda status, message: errors.append((status, message))

    h._serve_file(outside, allowed_root=ui_root)

    assert errors == [(404, "Not found")]
    assert h.wfile.getvalue() == b""


def test_static_file_serving_rejects_symlink_escape(tmp_path: Path):
    ui_root = tmp_path / "ui"
    ui_root.mkdir()
    outside = tmp_path / "private.txt"
    outside.write_text("private", encoding="utf-8")
    linked_asset = ui_root / "linked.txt"
    linked_asset.symlink_to(outside)
    h = _make_handler()
    h.wfile = BytesIO()
    errors = []
    h.send_error = lambda status, message: errors.append((status, message))

    h._serve_file(linked_asset, allowed_root=ui_root)

    assert errors == [(404, "Not found")]
    assert h.wfile.getvalue() == b""


def test_static_file_serving_allows_regular_ui_asset(tmp_path: Path):
    ui_root = tmp_path / "ui"
    ui_root.mkdir()
    asset = ui_root / "app.js"
    asset.write_text("console.log('ok');", encoding="utf-8")
    h = _make_handler()
    h.wfile = BytesIO()
    status = []
    headers = []
    h.send_response = lambda value: status.append(value)
    h.send_header = lambda name, value: headers.append((name, value))
    h.end_headers = lambda: None
    h.send_error = lambda _status, _message: pytest.fail("valid UI asset was rejected")

    h._serve_file(asset, allowed_root=ui_root)

    assert status == [200]
    assert ("Content-Type", "application/javascript") in headers
    assert h.wfile.getvalue() == b"console.log('ok');"


def test_license_api_serves_only_whitelisted_license_files():
    h = _make_handler()

    project = h._get_license_file("id=project")
    third_party = h._get_license_file("id=third-party")

    assert project["path"] == "LICENSE"
    assert project["format"] == "text"
    assert project["content"].startswith("MIT License")
    assert third_party["path"] == "runtime/licenses/THIRD-PARTY-NOTICES.md"
    assert third_party["format"] == "markdown"
    assert "# Third-party license notices" in third_party["content"]


def test_license_api_rejects_unknown_license_file():
    h = _make_handler()

    with pytest.raises(ValueError) as exc:
        h._get_license_file("id=../../borg_backup_ui.py")

    assert getattr(exc.value, "api_code") == "unknown_license_file"
    assert getattr(exc.value, "api_status") == 404


def test_api_success_logging_suppresses_routine_fast_gets():
    h = _make_handler()
    h.config = {}

    assert h._should_log_api_success("GET", "/api/status", 20, 100) is False
    assert h._should_log_api_success("GET", "/api/system-health", 120, 94735) is False
    assert h._should_log_api_success("GET", "/api/jobs?x=1", 120, 18000) is False


def test_api_success_logging_keeps_write_slow_large_and_nonroutine_gets():
    h = _make_handler()
    h.config = {}

    assert h._should_log_api_success("POST", "/api/jobs/run", 20, 100) is True
    assert h._should_log_api_success("GET", "/api/status", 500, 100) is True
    assert h._should_log_api_success("GET", "/api/status", 20, 262144) is True
    assert h._should_log_api_success("GET", "/api/custom", 20, 100) is True


def test_raw_http_access_logging_is_suppressed_except_errors(monkeypatch):
    calls = []
    monkeypatch.setattr("borg_backup_ui._log", calls.append)
    h = _make_handler()
    h.config = {}

    h.log_message('"GET /api/status HTTP/1.1" 200 -')
    assert calls == []

    h.log_message('"GET /missing HTTP/1.1" 404 -')
    assert calls == ['"GET /missing HTTP/1.1" 404 -']


def test_verbose_access_log_keeps_raw_http_and_api_success(monkeypatch):
    calls = []
    monkeypatch.setattr("borg_backup_ui._log", calls.append)
    h = _make_handler()
    h.config = {"LOG_VERBOSE_ACCESS": "true"}

    assert h._should_log_api_success("GET", "/api/status", 1, 10) is True
    h.log_message('"GET /api/status HTTP/1.1" 200 -')

    assert calls == ['"GET /api/status HTTP/1.1" 200 -']


def test_security_audit_can_log_fresh_login_actor_without_existing_session(monkeypatch):
    calls = []
    monkeypatch.setattr("borg_backup_ui._log", calls.append)
    h = _make_handler()
    h.headers = {}
    h.client_address = ("192.0.2.10", 12345)
    h.path = "/api/auth/login"
    h._current_request_id = "req-login"
    h._get_current_session_meta = lambda: None

    h._security_audit("auth_login", "ok", actor_user="admin", actor_role="admin")

    assert len(calls) == 1
    assert "SECURITY event=auth_login result=ok" in calls[0]
    assert "user=admin" in calls[0]
    assert "role=admin" in calls[0]
    assert "endpoint=/api/auth/login" in calls[0]
    assert "target= " in calls[0]


@pytest.mark.parametrize(
    ("path", "handler_name"),
    [
        ("/api/jobs/log/stream?job=flash_local", "_handle_sse"),
        ("/api/jobs/log/download?job=flash_local&run=20260905T120000Z-abcdef", "_download_activity_log"),
        ("/api/restore-tests/log/stream", "_handle_sse"),
        ("/api/restore/download?job=x&archive=y&path=z", "_handle_restore_download"),
        ("/api/storage/check/stream", "_handle_check_sse"),
    ],
)
def test_direct_stream_and_download_routes_use_api_authorization(path: str, handler_name: str):
    h = _make_handler()
    h.path = path
    h.command = "GET"
    calls = []
    h._handle_direct_api = lambda _fn: calls.append("authorized-wrapper")
    setattr(h, handler_name, lambda *_args: pytest.fail("route bypassed authorization wrapper"))

    h.do_GET()

    assert calls == ["authorized-wrapper"]


def test_direct_api_authorization_rejects_missing_credentials():
    h = _make_handler()
    h.command = "GET"
    h._auth_store_failure = lambda: ""
    h._is_api_authorized = lambda: False
    errors = []
    h._send_api_error = lambda status, code, message, *, request_id: errors.append(
        (status, code, message, request_id)
    )

    assert h._authorize_api_request("/api/jobs/log/stream", "req-stream") is False
    assert errors[0][0:2] == (401, "unauthorized")


@pytest.mark.parametrize("signed_in_accounts", ["viewer", "operator", "admin"], indirect=True)
def test_archive_access_role_matrix(signed_in_accounts):
    h, _, _ = signed_in_accounts
    h.command = "GET"
    errors = []
    h._send_api_error = lambda status, code, message, *, request_id: errors.append((status, code))
    for path in ("/api/repositories", "/api/repositories/archives", "/api/restore/archives",
                 "/api/restore/repo-stats", "/api/restore-tests", "/api/restore-tests/running"):
        assert h._authorize_api_request(path, "req-overview") is True
    allowed = h._get_current_role() != "viewer"
    for path in ("/api/repositories/browse", "/api/repositories/archive-files", "/api/restore/files",
                 "/api/restore/download-check", "/api/restore/download", "/api/restore/target-dirs",
                 "/api/restore/runs", "/api/restore/state", "/api/restore/history", "/api/restore/history/detail"):
        errors.clear()
        assert h._authorize_api_request(path, "req-content") is allowed
        assert errors == ([] if allowed else [(403, "forbidden")])
    h.command = "DELETE"
    h.headers.update(Host="bbui.test", Origin="http://bbui.test")
    assert h._authorize_api_request("/api/repositories/archive", "req-delete") is (h._get_current_role() == "admin")


@pytest.mark.parametrize("signed_in_accounts", ["viewer"], indirect=True)
def test_viewer_rejected_before_archive_handlers(signed_in_accounts):
    h, _, _ = signed_in_accounts
    h.command = "GET"
    errors = []
    h._send_api_error = lambda status, code, message, *, request_id: errors.append((status, code))
    for path, handler in (
        ("/api/repositories/archive-files", "_get_repository_archive_files"),
        ("/api/restore/files", "_get_restore_files"),
        ("/api/restore/download-check", "_get_restore_download_check"),
        ("/api/restore/download", "_handle_restore_download"),
    ):
        h.path = path + "?archive=example"
        setattr(h, handler, lambda *_: pytest.fail("content handler called for viewer"))
        errors.clear()
        h.do_GET()
        assert errors == [(403, "forbidden")]


def test_is_api_authorized_accepts_header_token_when_ui_session_not_required():
    h = _make_handler()
    h.headers = {"X-API-Token": "tok-1"}
    h._ui_auth_enabled = lambda: False
    h._is_ui_session_valid = lambda: False
    h._get_api_token = lambda: "tok-1"
    assert h._is_api_authorized() is True


def test_is_api_authorized_rejects_api_token_cookie_without_valid_ui_session():
    h = _make_handler()
    h.headers = {"Cookie": "bbui_api_token=tok-1; bbui_session=sid-1"}
    h._ui_auth_enabled = lambda: True
    h._is_ui_session_valid = lambda: False
    h._get_api_token = lambda: "tok-1"
    assert h._is_api_authorized() is False


def test_is_api_authorized_ignores_api_token_cookie_for_automation_auth():
    h = _make_handler()
    h.headers = {"Cookie": "bbui_api_token=tok-1"}
    h._ui_auth_enabled = lambda: False
    h._is_ui_session_valid = lambda: False
    h._get_api_token = lambda: "tok-1"
    assert h._is_api_authorized() is False


def test_repository_request_context_contains_safe_lifecycle_fields():
    h = _make_handler()
    h.path = "/api/repositories"
    h.command = "DELETE"
    h._last_json_body = {
        "repository_key": "repo_photos_local_12345678",
        "mode": "delete",
        "confirmation_phrase": "DELETE",
    }

    context = h._extract_request_context()
    context = h._augment_context_from_response(
        h.path,
        {
            "repository_key": "repo_photos_local_12345678",
            "mode": "delete",
            "repository_deleted": True,
            "secret_deleted": True,
        },
        context,
    )

    assert context["repository_key"] == "repo_photos_local_12345678"
    assert context["repository_mode"] == "delete"
    assert context["phase"] == "delete"
    assert context["source"] == "manual"
    assert context["repository_deleted"] is True
    assert context["secret_deleted"] is True
    assert "confirmation_phrase" not in context


def test_job_run_request_context_contains_action_source_and_response_run_id():
    h = _make_handler()
    h.path = "/api/jobs/run"
    h.command = "POST"
    h._last_json_body = {"job_key": "appdata_local"}

    context = h._extract_request_context()
    context = h._augment_context_from_response(
        h.path,
        {"started": True, "job_key": "appdata_local", "run_id": "run-123"},
        context,
    )

    assert context == {
        "job_key": "appdata_local",
        "phase": "run",
        "source": "manual",
        "run_id": "run-123",
    }


def test_auth_login_request_context_contains_safe_username_only():
    h = _make_handler()
    h.path = "/api/auth/login"
    h.command = "POST"
    h._last_json_body = {"username": "tsteinbe", "password": "super-secret"}

    context = h._extract_request_context()

    assert context == {
        "source": "manual",
        "auth_user": "tsteinbe",
    }
    assert "password" not in context
    assert "super-secret" not in json.dumps(context)


def test_slow_restore_repo_stats_context_contains_job_and_phase():
    h = _make_handler()
    h.path = "/api/restore/repo-stats?job=flash_local"
    h.command = "GET"
    h._last_json_body = {}

    context = h._extract_request_context()

    assert context == {
        "job_key": "flash_local",
        "phase": "repo-stats",
        "source": "manual",
    }


def test_restore_test_request_context_contains_selected_jobs_and_level():
    h = _make_handler()
    h.path = "/api/restore-tests/run"
    h.command = "POST"
    h._last_json_body = {"job_keys": ["photos_local", "appdata_local"], "level": "2", "scheduled": True}

    context = h._extract_request_context()

    assert context["selected_jobs"] == ["photos_local", "appdata_local"]
    assert context["level"] == "2"
    assert context["phase"] == "restore-test-run"
    assert context["source"] == "schedule"


def test_apprise_profile_request_context_loads_safe_profile_metadata(tmp_path: Path):
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "apprise-profiles.json").write_text(json.dumps({
        "schema_version": 1,
        "profiles": [
            {
                "id": "alerts-main",
                "name": "Critical Alerts",
                "enabled": True,
                "provider": "ntfy",
                "selected_events": ["backup_failed"],
                "timeout_seconds": 15,
                "retry_policy": {"attempts": 1, "backoff_seconds": 0},
                "priority": "default",
                "default": True,
                "created_at": "2026-07-22T00:00:00Z",
                "updated_at": "2026-07-22T00:00:00Z",
            }
        ],
    }), encoding="utf-8")
    h = _make_handler()
    h.config = cfg
    h.path = "/api/notification-profiles/test"
    h.command = "POST"
    h._last_json_body = {"profile_id": "alerts-main"}

    context = h._extract_request_context()

    assert context["profile_id"] == "alerts-main"
    assert context["profile_name"] == "Critical Alerts"
    assert context["provider"] == "ntfy"
    assert context["phase"] == "test"
    assert "apprise_url" not in context
    assert "secret-token" not in json.dumps(context)


def test_storage_and_repository_context_contains_operation_identifiers():
    h = _make_handler()
    h.path = "/api/storage/check/run"
    h.command = "POST"
    h._last_json_body = {
        "repository_key": "repo_photos_smb",
        "storage_key": "nas-smb",
        "storage_type": "smb",
        "action": "check",
        "mode": "verify_data",
        "password": "super-secret",
    }

    context = h._extract_request_context()

    assert context["repository_key"] == "repo_photos_smb"
    assert context["storage_key"] == "nas-smb"
    assert context["storage_type"] == "smb"
    assert context["action"] == "check"
    assert context["mode"] == "verify_data"
    assert context["phase"] == "check"
    assert "password" not in context
    assert "super-secret" not in json.dumps(context)


def test_migration_maintenance_error_context_contains_failure_details():
    cfg = {}
    set_startup_state(cfg, migration_maintenance_state({
        "failed": ["beta_upgrade_v1"],
        "results": {
            "beta_upgrade_v1": {
                "details": {
                    "failed_phase": "storage_profile_validation",
                    "error_type": "ValueError",
                    "error": "SMB mount path must be a dedicated directory below /mnt",
                }
            }
        },
    }))
    h = _make_handler()
    h.config = cfg

    context = h._startup_migration_context()

    assert context["migration_id"] == "beta_upgrade_v1"
    assert context["phase"] == "storage_profile_validation"
    assert context["status"] == "startup_migration_failed"
    assert context["reason"] == "SMB mount path must be a dedicated directory below /mnt"


def test_repository_delete_passes_authenticated_actor_to_audit(monkeypatch):
    import repositories_api

    captured = {}

    def fake_apply(_config, payload, *, audit_context=None):
        captured["payload"] = payload
        captured["audit_context"] = audit_context
        return {"ok": True}

    monkeypatch.setattr(repositories_api, "apply_repository_lifecycle", fake_apply)
    h = _make_handler()
    h._current_request_id = "request-456"
    h._read_json_body = lambda: {"repository_key": "repo_photos", "mode": "delete"}
    h._get_current_session_meta = lambda: {"username": "Admin.User", "role": "admin"}
    h._has_valid_api_token_header = lambda: False

    assert h._delete_repository() == {"ok": True}
    assert captured["audit_context"] == {
        "actor": "admin.user",
        "actor_role": "admin",
        "auth_method": "session",
        "request_id": "request-456",
    }


def test_ui_session_expired_is_invalid_and_removed():
    h = _make_handler()
    h.headers = {"Cookie": "bbui_session=sid-expired"}
    h._ui_auth_enabled = lambda: True
    h._persist_sessions = lambda: None
    h._session_idle_timeout_seconds = lambda: 1800
    h._session_absolute_timeout_seconds = lambda: 43200
    BackupUIHandler._UI_SESSIONS = {
        session_digest("sid-expired"): {
            "created_at": time.time() - 7200,
            "expires_at": time.time() - 5,
            "last_seen_at": time.time() - 60,
        }
    }
    assert h._is_ui_session_valid() is False
    assert session_digest("sid-expired") not in BackupUIHandler._UI_SESSIONS


def test_valid_ui_session_refreshes_browser_cookie(tmp_path):
    h = _make_handler()
    h.config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    write_users_store(h.config, {"users": [{"username": "anna", "role": "viewer"}]})
    h.headers = {"Cookie": "bbui_session=sid-active"}
    h._ui_auth_enabled = lambda: True
    h._persist_sessions = lambda: None
    h._session_idle_timeout_seconds = lambda: 900
    h._session_absolute_timeout_seconds = lambda: 43200
    now = time.time()
    BackupUIHandler._UI_SESSIONS = {
        session_digest("sid-active"): {
            "username": "anna", "role": "viewer", "session_version": None,
            "created_at": now - 60,
            "expires_at": now + 60,
            "last_seen_at": now - 30,
        }
    }

    assert h._is_ui_session_valid() is True
    assert "bbui_session=sid-active" in h._refreshed_session_cookie
    assert "Max-Age=900" in h._refreshed_session_cookie
    assert BackupUIHandler._UI_SESSIONS[session_digest("sid-active")]["expires_at"] > now + 800


def test_validate_target_dir_rejects_path_outside_allowed_roots(tmp_path: Path, monkeypatch):
    import config_api
    import api.restore_api as restore_api

    allowed = tmp_path / "allowed"
    other = tmp_path / "other"
    allowed.mkdir()
    other.mkdir()
    monkeypatch.setattr(config_api, "read_expanded_conf", lambda _cfg: {"RESTORE_ALLOWED_ROOTS": str(allowed)})
    monkeypatch.setattr(restore_api, "_is_safe_restore_root_text", lambda _raw: True)
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    with pytest.raises(ValueError, match="outside"):
        _validate_target_dir(str(other), cfg)


def test_validate_target_dir_rejects_nonexistent_directory(tmp_path: Path, monkeypatch):
    import config_api
    import api.restore_api as restore_api

    allowed = tmp_path / "allowed"
    allowed.mkdir()
    missing = allowed / "missing-dir"
    monkeypatch.setattr(config_api, "read_expanded_conf", lambda _cfg: {"RESTORE_ALLOWED_ROOTS": str(allowed)})
    monkeypatch.setattr(restore_api, "_is_safe_restore_root_text", lambda _raw: True)
    cfg = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    with pytest.raises(ValueError, match="does not exist"):
        _validate_target_dir(str(missing), cfg)


def test_restore_allowed_roots_filter_broad_mount_collections(monkeypatch):
    import config_api
    from api.restore_api import list_allowed_target_roots

    monkeypatch.setattr(
        config_api,
        "read_expanded_conf",
        lambda _cfg: {
            "RESTORE_ALLOWED_ROOTS": "/mnt/user,/mnt/data,/mnt,/mnt/disks,/mnt/disks/USB1,/mnt/remotes,/mnt/remotes/storagebox1,/boot"
        },
    )

    assert list_allowed_target_roots({}) == [
        "/mnt/user",
        "/mnt/data",
        "/mnt/disks/USB1",
        "/mnt/remotes/storagebox1",
    ]


@pytest.fixture
def signed_in_accounts(tmp_path, monkeypatch, request):
    """Sign in two browsers for a selected role and one for a separate administrator."""
    account_role = getattr(request, "param", "operator")
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    password = "initial-test-password"
    write_users_store(config, {"users": [
        {"username": name, "role": role, "enabled": True,
         "password_hash": hash_password(password, iterations=10000)}
        for name, role in (("anna", account_role), ("root", "admin"))
    ]})
    monkeypatch.setattr(BackupUIHandler, "_UI_SESSIONS", {})
    monkeypatch.setattr(BackupUIHandler, "_LOGIN_FAILURES", {})

    def login(name):
        handler = _make_handler()
        handler.config = config
        handler._extra_response_headers = []
        handler._security_audit = lambda *args, **kwargs: None
        handler._read_json_body = lambda: {"username": name, "password": password}
        handler._post_auth_login()
        handler.headers["Cookie"] = handler._extra_response_headers[0][1].split(";")[0]
        assert handler._is_ui_session_valid()
        return handler

    return login("anna"), login("anna"), login("root")


@pytest.mark.parametrize("operation", ["demote", "disable", "reset", "delete", "self_change"])
def test_account_changes_revoke_only_expected_sessions(signed_in_accounts, operation):
    first, second, admin = signed_in_accounts
    if operation in ("demote", "disable"):
        changes = {"role": "viewer"} if operation == "demote" else {"enabled": False}
        admin._read_json_body = lambda: {"username": "anna", **changes}
        admin._put_auth_user_update()
    elif operation == "reset":
        admin._read_json_body = lambda: {"username": "anna", "password": "replacement-test-password"}
        admin._post_auth_user_password_reset()
    elif operation == "delete":
        admin._read_json_body = lambda: {"username": "anna"}
        admin._delete_auth_user()
    else:
        first._read_json_body = lambda: {"current_password": "initial-test-password",
                                        "new_password": "replacement-test-password",
                                        "new_password_confirm": "replacement-test-password"}
        first._post_auth_change_password()

    for _ in range(2):
        assert first._is_ui_session_valid() == (operation == "self_change")
        assert second._get_current_session_meta() is None
        assert second._is_ui_session_valid() is False
        assert admin._get_current_role() == "admin"
        assert admin._is_ui_session_valid()
        BackupUIHandler._UI_SESSIONS.clear()  # Repeat after reloading the persisted state.


def test_unchanged_permissions_keep_session_but_legacy_session_needs_login(signed_in_accounts):
    first, second, admin = signed_in_accounts
    admin._read_json_body = lambda: {"username": "anna", "enabled": True, "role": "operator"}
    admin._put_auth_user_update()
    assert first._is_ui_session_valid()
    del BackupUIHandler._UI_SESSIONS[session_digest(second._session_cookie())]["session_version"]
    assert second._is_ui_session_valid() is False


def test_recovery_revokes_cached_sessions_for_every_user(signed_in_accounts):
    first, _, admin = signed_in_accounts
    recover_admin_access(admin.config, "root", "new-recovery-password")
    assert admin._is_ui_session_valid() is False
    assert first._is_ui_session_valid() is False


def test_open_log_stream_stops_before_next_event(signed_in_accounts, monkeypatch):
    import jobs_api
    stream, _, admin = signed_in_accounts
    assert stream._is_api_authorized()
    stream.wfile = BytesIO()
    stream.send_response = lambda status: None
    stream.send_header = lambda *args: None
    stream.end_headers = lambda: None

    def chunks(*args):
        yield "data: first\n\n"
        admin._read_json_body = lambda: {"username": "anna", "enabled": False}
        admin._put_auth_user_update()
        yield "data: second\n\n"

    monkeypatch.setattr(jobs_api, "stream_job_output", chunks)
    stream._handle_sse("job")
    assert stream.wfile.getvalue() == b"data: first\n\n"


def _account_post(handler, action, body, origin="http://bbui.test"):
    """Run a same-origin account POST through routing, returning status, JSON and session cookies."""
    handler.path = f"/api/auth/{action}"
    handler.command = "POST"
    handler.headers.update(Host="bbui.test", Origin=origin)
    handler._read_json_body = lambda: body
    handler.wfile = BytesIO()
    statuses, headers = [], []
    handler.send_response = statuses.append
    handler.send_header = lambda key, value: headers.append((key, value))
    handler.end_headers = lambda: None
    handler.do_POST()
    cookies = [value for key, value in headers if key == "Set-Cookie" and value.startswith("bbui_session=")]
    return statuses[0], json.loads(handler.wfile.getvalue()), cookies


@pytest.mark.parametrize("signed_in_accounts", ["viewer", "operator", "admin"], indirect=True)
@pytest.mark.parametrize("scope", ["single", "current", "all"])
def test_account_logout_role_matrix(signed_in_accounts, scope):
    first, second, unrelated = signed_in_accounts
    allowed = scope != "all" or first._get_current_role() == "admin"
    action = "logout" if scope == "single" else "logout-all-sessions"
    status, data, cookies = _account_post(first, action, {"scope": scope, "username": "root"})
    if allowed:
        assert status == 200 and data["ok"]
        assert len(cookies) == 1 and cookies[0].startswith("bbui_session=; Path=/; Max-Age=0;")
        if scope != "single":
            assert data["removed_sessions"] == (3 if scope == "all" else 2)
    else:
        assert status == 403 and data["code"] == "forbidden"
        assert not cookies
    for _ in range(2):
        assert first._is_ui_session_valid() == (not allowed)
        assert second._is_ui_session_valid() == (not allowed or scope == "single")
        assert unrelated._is_ui_session_valid() == (not allowed or scope != "all")
        BackupUIHandler._UI_SESSIONS.clear()


@pytest.mark.parametrize("signed_in_accounts", ["viewer", "operator", "admin"], indirect=True)
def test_account_password_role_matrix(signed_in_accounts):
    first, second, unrelated = signed_in_accounts
    new_password = "test-replacement-password"
    body = {"username": "root", "current_password": "incorrect",
            "new_password": new_password, "new_password_confirm": new_password}
    assert _account_post(first, "change-password", body)[0] == 403
    assert second._is_ui_session_valid()
    body["current_password"] = "initial-test-password"
    status, data, _ = _account_post(first, "change-password", body)
    assert status == 200 and data["password_changed"] == "anna"
    assert first._verify_user_credentials("anna", new_password)
    assert first._verify_user_credentials("root", "initial-test-password")
    assert first._is_ui_session_valid() and unrelated._is_ui_session_valid()
    assert not second._is_ui_session_valid()


@pytest.mark.parametrize("signed_in_accounts", ["viewer"], indirect=True)
def test_self_service_keeps_authentication_origin_and_admin_checks(signed_in_accounts):
    viewer, _, _ = signed_in_accounts
    for path in ("users", "users/password-reset"):
        assert _account_post(viewer, path, {})[0] == 403
    for path in ("logout", "logout-all-sessions", "change-password"):
        status, data, _ = _account_post(viewer, path, {}, origin="https://other.test")
        assert status == 403 and data["code"] == "csrf_origin_mismatch"
    assert viewer._is_ui_session_valid()
    viewer.headers.clear()
    for path in ("logout", "logout-all-sessions", "change-password"):
        assert _account_post(viewer, path, {})[0] == 401


def test_failed_logout_preserves_session_for_retry(signed_in_accounts, monkeypatch):
    first, second, unrelated = signed_in_accounts

    def fail_write(*args):
        raise OSError("Session store unavailable")

    monkeypatch.setattr("borg_backup_ui._write_sessions_store", fail_write)
    for action in ("logout", "logout-all-sessions"):
        status, _, cookies = _account_post(first, action, {})
        assert status == 500 and not cookies
        assert first._is_ui_session_valid() and second._is_ui_session_valid()
        assert unrelated._is_ui_session_valid()


def test_session_digest_is_not_a_credential_after_restart(signed_in_accounts, tmp_path):
    import hashlib

    first, second, admin = signed_in_accounts
    raw = first._session_cookie()
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    stored = (tmp_path / "config/sessions.json").read_text()
    assert json.loads(stored)["schema_version"] == 2
    assert {row["sid_sha256"] for row in json.loads(stored)["sessions"]} == {
        session_digest(handler._session_cookie()) for handler in (first, second, admin)
    }
    assert '"sid"' not in stored and raw not in stored
    assert digest in BackupUIHandler._UI_SESSIONS and raw not in repr(BackupUIHandler._UI_SESSIONS)
    BackupUIHandler._UI_SESSIONS.clear()
    first.headers["Cookie"] = f"bbui_session={digest}"
    assert not first._is_ui_session_valid()
    first.headers["Cookie"] = f"bbui_session={raw}"
    assert first._is_ui_session_valid()
    assert first._refreshed_session_cookie.startswith(f"bbui_session={raw};")
    status = json.dumps(first._get_auth_status())
    assert raw not in status and digest not in status
    first._post_auth_logout()
    BackupUIHandler._UI_SESSIONS.clear()
    assert not first._is_ui_session_valid()
    assert second._is_ui_session_valid() and admin._is_ui_session_valid()


def test_session_store_rejects_plaintext_and_malformed_digests(tmp_path):
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    path = tmp_path / "config/sessions.json"
    write_sessions_store(config, {"schema_version": 2, "sessions": []})
    before = path.read_bytes()
    for row in [{"sid": "synthetic"}, {"sid_sha256": "x" * 64},
                {"sid_sha256": session_digest("test"), "sid": "synthetic"}]:
        with pytest.raises(ValueError, match="Invalid browser session store"):
            write_sessions_store(config, {"schema_version": 2, "sessions": [row]})
        assert path.read_bytes() == before


def test_failed_login_write_does_not_add_a_live_session(signed_in_accounts, monkeypatch):
    first, _, _ = signed_in_accounts
    before = set(BackupUIHandler._UI_SESSIONS)
    first._extra_response_headers = []

    def fail_write(*args):
        raise OSError("Session store unavailable")

    monkeypatch.setattr("borg_backup_ui._write_sessions_store", fail_write)
    with pytest.raises(OSError):
        first._post_auth_login()
    assert not first._extra_response_headers
    assert set(BackupUIHandler._UI_SESSIONS) == before


def test_session_credentials_are_masked_in_diagnostics(capsys):
    from api.security_utils import mask_secrets
    from api.support_bundle_api import sanitize_data, sanitize_text
    from borg_backup_ui import _log

    marker = "synthetic-cookie-value"
    for text in [f"Cookie: bbui_session={marker}; other=1", f"sid={marker}",
                 json.dumps({"sid": marker}), f"/some-path?session_id={marker}&x=1"]:
        assert marker not in mask_secrets(text)
        assert marker not in sanitize_text(text)
        _log(text)
    assert marker not in capsys.readouterr().out
    assert marker not in json.dumps(sanitize_data({"sessions": [{"sid": marker, "bbui_session": marker}]}))
