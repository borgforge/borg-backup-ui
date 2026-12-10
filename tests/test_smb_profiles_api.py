from job_fixtures import identified_job, job_id
from pathlib import Path
import json
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from smb_profiles_api import (
    generate_smb_mount_path,
    mount_startup_smb_profiles,
    normalize_smb_profile_rows,
    run_smb_profile_action,
    test_smb_profiles_status as check_smb_profiles_status,
    validate_smb_profile_usage_before_save,
)
from smb_protocol import build_smb_mount_options, normalize_smb_version
from repositories_api import write_repository_store
from storage_objects_api import write_storage_store


def test_smb_profile_normalization_derives_key_from_secret_path(tmp_path: Path):
    cred = tmp_path / ".smb-nas-a.cred"
    cred.write_text("username=backup\npassword=secret\n", encoding="utf-8")

    rows = normalize_smb_profile_rows([{
        "name": "NAS A",
        "server": "192.0.2.10",
        "share": "/backup",
        "mount_path": "/mnt/user/borg-backup-ui/remotes/nas-a",
        "username": "backup",
        "password_file": str(cred),
    }])

    assert rows == [{
        "key": "nas-a",
        "name": "NAS A",
        "server": "192.0.2.10",
        "share": "backup",
        "mount_path": "/mnt/user/borg-backup-ui/remotes/nas-a",
        "username": "backup",
        "vers": "auto",
        "sec": "",
        "password_file": str(cred),
        "smb_password": "",
        "password_set": "true",
        "mount_at_start": False,
        "keep_mounted": False,
    }]


def test_smb_profile_generates_managed_mount_path(tmp_path: Path, monkeypatch):
    import smb_profiles_api

    monkeypatch.setattr(smb_profiles_api, "SMB_MANAGED_MOUNT_BASE", tmp_path / "smb")
    monkeypatch.setattr(smb_profiles_api.uuid, "uuid4", lambda: type("Uuid", (), {"hex": "a4f9c2ffeedd"})())

    path = generate_smb_mount_path("Borg VM")

    assert path == str(tmp_path / "smb" / "Borg-VM-smb-a4f9c2")
    assert (tmp_path / "smb").is_dir()


def test_smb_profile_normalization_generates_missing_mount_path(tmp_path: Path, monkeypatch):
    import smb_profiles_api

    monkeypatch.setattr(smb_profiles_api, "SMB_MANAGED_MOUNT_BASE", tmp_path / "smb")
    monkeypatch.setattr(smb_profiles_api.uuid, "uuid4", lambda: type("Uuid", (), {"hex": "112233445566"})())

    rows = normalize_smb_profile_rows([{
        "name": "Borg VM",
        "server": "192.0.2.10",
        "share": "backup",
        "username": "backup",
        "mount_at_start": True,
        "keep_mounted": True,
        "password_set": True,
    }])

    assert rows[0]["mount_path"] == str(tmp_path / "smb" / "Borg-VM-smb-112233")
    assert rows[0]["mount_at_start"] is True
    assert rows[0]["keep_mounted"] is True


def test_smb_protocol_auto_omits_fixed_dialect_and_rejects_smb1():
    assert build_smb_mount_options({"vers": "auto"}, "/secret.cred") == [
        "credentials=/secret.cred",
        "iocharset=utf8",
    ]
    assert "vers=3.0" in build_smb_mount_options({"vers": "3.0"}, "/secret.cred")
    with pytest.raises(ValueError, match="SMB1 is not supported"):
        normalize_smb_version("1.0")


def test_smb_status_reports_actionable_protocol_error_without_secret(tmp_path: Path, monkeypatch):
    credential = tmp_path / ".smb-nas.cred"
    credential.write_text("username=backup\npassword=top-secret\n", encoding="utf-8")
    mount_path = tmp_path / "mount"
    calls = []

    class SocketContext:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr("socket.create_connection", lambda *_args, **_kwargs: SocketContext())

    def fake_run(command, **_kwargs):
        calls.append(command)
        if command[0] == "findmnt":
            return type("Result", (), {"returncode": 1, "stdout": "", "stderr": ""})()
        if command[0] == "mount":
            return type("Result", (), {
                "returncode": 32,
                "stdout": "",
                "stderr": "mount error(22): Invalid argument password=top-secret",
            })()
        raise AssertionError(command)

    monkeypatch.setattr("smb_profiles_api.subprocess.run", fake_run)
    result = check_smb_profiles_status([{
        "key": "nas",
        "name": "NAS",
        "server": "nas.example.test",
        "share": "backup",
        "mount_path": str(mount_path),
        "username": "backup",
        "password_file": str(credential),
        "vers": "auto",
    }])["results"][0]

    mount_command = next(command for command in calls if command[0] == "mount")
    assert "vers=" not in mount_command[-1]
    assert result["failure_code"] == "SMB_PROTOCOL_OR_OPTIONS_FAILED"
    assert "automatic SMB 2/3 negotiation" in result["failure_hint"]
    assert "top-secret" not in result["technical_details"]
    assert "password=***" in result["technical_details"]


def test_manual_smb_mount_uses_same_safe_diagnostics(tmp_path: Path, monkeypatch):
    import smb_profiles_api

    secret = tmp_path / ".smb-nas.cred"
    secret.write_text("username=backup\npassword=top-secret\n", encoding="utf-8")
    profile = {
        "key": "nas",
        "name": "NAS",
        "server": "nas.example.test",
        "share": "backup",
        "mount_path": str(tmp_path / "mount"),
        "username": "backup",
        "password_file": str(secret),
        "vers": "auto",
    }
    monkeypatch.setattr(smb_profiles_api, "get_smb_profiles_with_status", lambda _config: [profile])
    monkeypatch.setattr(smb_profiles_api, "_smb_secret_path", lambda _key: secret)

    def fake_run(command, **_kwargs):
        if command[0] == "findmnt":
            return type("Result", (), {"returncode": 1, "stdout": "", "stderr": ""})()
        if command[0] == "mount":
            assert "vers=" not in command[-1]
            return type("Result", (), {
                "returncode": 32,
                "stdout": "",
                "stderr": "mount error(13): Permission denied password=top-secret",
            })()
        raise AssertionError(command)

    monkeypatch.setattr(smb_profiles_api.subprocess, "run", fake_run)
    result = run_smb_profile_action({}, "nas", "mount")

    assert result["ok"] is False
    assert result["failure_code"] == "SMB_AUTH_OR_PERMISSION_FAILED"
    assert "top-secret" not in result["technical_details"]
    assert "password=***" in result["technical_details"]


def test_startup_smb_mounts_only_profiles_marked_for_start(monkeypatch):
    import smb_profiles_api

    actions = []
    monkeypatch.setattr(smb_profiles_api, "get_smb_profiles_with_status", lambda _config: [
        {"key": "nas-a", "mount_at_start": True},
        {"key": "nas-b", "mount_at_start": False},
    ])

    def fake_action(_config, key, action):
        actions.append((key, action))
        return {"ok": True, "message_code": "smb_mount_success"}

    monkeypatch.setattr(smb_profiles_api, "run_smb_profile_action", fake_action)

    result = mount_startup_smb_profiles({})

    assert actions == [("nas-a", "mount")]
    assert result["mounted"] == ["nas-a"]
    assert result["failed"] == []


def test_smb_profile_usage_blocks_delete_when_job_references_profile(tmp_path: Path, monkeypatch):
    import config_api
    import jobs_api

    scripts_dir = tmp_path / "scripts"
    data_root = tmp_path / "data"
    meta_dir = data_root / "config" / "jobs"
    meta_dir.mkdir(parents=True)
    (meta_dir / (job_id('job1') + ".json")).write_text(
        json.dumps({"job_id": job_id('job1'), "archive_prefix": "job1-backup",
            "schema_version": 2,
            "job_key": job_id('job1'),
            "name": "Job 1",
            "location": "smb",
            "repository_key": "repo_job1",
        }) + "\n",
        encoding="utf-8",
    )
    profiles = [{
        "key": "nas-a",
        "name": "NAS A",
        "server": "192.0.2.10",
        "share": "backup",
        "mount_path": "/mnt/user/borg-backup-ui/remotes/nas-a",
        "username": "backup",
        "password_file": "/boot/config/borg-backup/secrets/.smb-nas-a.cred",
    }]

    config = {"BACKUP_SCRIPTS_DIR": str(data_root)}
    write_storage_store(config, {"storages": [{
        "storage_key": "storage_nas_a",
        "display_name": "NAS A",
        "storage_type": "smb",
        "location": "smb",
        "identity": "smb-profile:nas-a",
        "profile_key": "nas-a",
        "base_path": "/mnt/user/borg-backup-ui/remotes/nas-a",
        "mount_path": "/mnt/user/borg-backup-ui/remotes/nas-a",
    }]})
    write_repository_store(config, {"repositories": [{
        "repository_key": "repo_job1",
        "display_name": "Job 1",
        "storage_key": "storage_nas_a",
        "relative_path": "borg-backup-job1",
        "path_raw": "/mnt/user/borg-backup-ui/remotes/nas-a/borg-backup-job1",
        "encryption": "none",
    }]})
    monkeypatch.setattr(config_api, "get_conf_file", lambda _cfg: scripts_dir / "config" / "backup.conf")
    monkeypatch.setattr(config_api, "read_expanded_conf", lambda _cfg: {
        "SMB_PROFILES_JSON": json.dumps(profiles),
        "GLOBAL_DATA_DIR": str(data_root),
    })

    with pytest.raises(ValueError, match="SMB profile cannot be deleted"):
        validate_smb_profile_usage_before_save(config, [])


@pytest.mark.parametrize("filesystem,options,expected", [
    ("cifs", "rw", "mounted"), ("cifs", "ro", "read_only"),
    ("xfs", "rw", "not_mounted"), ("tmpfs", "rw", "not_mounted"),
])
def test_passive_smb_status_reads_only_kernel_table(monkeypatch, filesystem, options, expected):
    from smb_profiles_api import observe_smb_mount_status
    from borg_backup_ui import BackupUIHandler
    import subprocess

    reads = []

    def read_kernel(path, **kwargs):
        assert str(path) == "/proc/self/mountinfo"
        reads.append(str(path))
        return ("1 0 0:1 / / rw - rootfs rootfs rw\n"
                f"2 1 0:2 / /mnt/borg-backup-ui/smb/NAS\\040Backup {options} - {filesystem} //nas/share {options}\n")

    def forbidden(*args, **kwargs):
        raise AssertionError("Passive status must not touch targets, config or subprocesses")

    handler = BackupUIHandler.__new__(BackupUIHandler)
    with monkeypatch.context() as guard:
        guard.setattr(Path, 'read_text', read_kernel)
        guard.setattr(Path, 'stat', forbidden)
        guard.setattr(Path, 'mkdir', forbidden)
        guard.setattr(Path, 'resolve', forbidden)
        guard.setattr(subprocess, 'run', forbidden)
        result = handler._get_smb_mount_status('mount_path=%2Fmnt%2Fborg-backup-ui%2Fsmb%2FNAS%20Backup')
        missing = observe_smb_mount_status('/mnt/borg-backup-ui/smb/missing')
    assert result['mount_state'] == expected
    assert missing['mount_state'] == 'not_mounted'
    assert len(reads) == 2


def test_passive_smb_status_unreadable_table_is_unknown(monkeypatch):
    from smb_profiles_api import observe_smb_mount_status
    from runtime.lib import usb_storage

    def unavailable():
        raise OSError("unavailable")

    monkeypatch.setattr(usb_storage, '_read_mounts', unavailable)
    assert observe_smb_mount_status('/mnt/borg-backup-ui/smb/nas')['is_mounted'] is None


@pytest.mark.parametrize('path', ['', 'relative', '/etc/passwd', '/mnt/../etc', '/mnt/a\x00b', '/mnt/' + 'a' * 4096])
def test_passive_smb_status_rejects_invalid_paths(path):
    from smb_profiles_api import observe_smb_mount_status
    with pytest.raises(ValueError):
        observe_smb_mount_status(path)


def test_passive_smb_status_http_auth_and_validation(monkeypatch, tmp_path):
    import http.client
    import threading
    import borg_backup_ui
    from borg_backup_ui import BackupUIHandler, ThreadedHTTPServer

    monkeypatch.setattr(borg_backup_ui, '_log', lambda *_: None)

    class Handler(BackupUIHandler):
        def _auth_store_failure(self): return ''
        def _ui_auth_enabled(self): return False
        def _get_api_token(self): return 'smb-status-test'
        def _get_current_role(self): return 'viewer'
        def _security_audit(self, *_args, **_kwargs): pass

    Handler.config = {'BACKUP_SCRIPTS_DIR': str(tmp_path)}
    handler = Handler.__new__(Handler)
    assert not handler._should_log_api_success('GET', '/api/storage/smb-mount-status', 1, 100)
    server = ThreadedHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for query, token, status in [
            ('mount_path=/mnt/borg-backup-ui/smb/missing', '', 401),
            ('mount_path=/mnt/borg-backup-ui/smb/missing', 'smb-status-test', 200),
            ('', 'smb-status-test', 400),
            ('mount_path=/mnt/a&mount_path=/mnt/b', 'smb-status-test', 400),
        ]:
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port)
            conn.request('GET', '/api/storage/smb-mount-status?' + query,
                         headers={'Authorization': 'Bearer ' + token} if token else {})
            response = conn.getresponse()
            assert response.status == status
            if status == 200:
                assert response.getheader('Content-Type').startswith('text/event-stream')
                assert response.readline().startswith(b'retry:')
                assert response.readline() == b'\n'
                body = json.loads(response.readline().removeprefix(b'data: '))
                assert body['mount_state'] == 'not_mounted'
            else:
                response.read()
            conn.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize('expired', [False, True])
def test_passive_stream_does_not_reread_unchanged_stores(monkeypatch, tmp_path, expired):
    import io
    import time
    from types import SimpleNamespace
    import borg_backup_ui as app
    import smb_profiles_api

    handler = app.BackupUIHandler.__new__(app.BackupUIHandler)
    from api.auth_store import write_users_store
    handler.config = {'BACKUP_SCRIPTS_DIR': str(tmp_path)}
    handler._stream_uses_session = True
    handler.headers = {'Cookie': 'bbui_session=mount-stream-test'}
    write_users_store(handler.config, {'users': [{'username': 'anna', 'role': 'viewer'}]})
    identity = {'username': 'anna', 'role': 'viewer', 'session_version': None}
    assert handler._session_matches_account(identity)
    handler._current_request_id = 'test'
    handler._refreshed_session_cookie = ''
    handler.wfile = io.BytesIO()
    handler.send_response = lambda *_: None
    handler.send_header = lambda *_: None
    handler.end_headers = lambda: None
    reads = []

    def observe(path):
        reads.append(path)
        if len(reads) > 2:
            raise BrokenPipeError()
        return {'mount_path': path, 'mount_state': 'mounted', 'is_mounted': True}

    def forbidden(*args, **kwargs):
        raise AssertionError('A connected stream must not read authentication files')

    monkeypatch.setattr(smb_profiles_api, 'observe_smb_mount_status', observe)
    monkeypatch.setattr(app, '_read_users_store', forbidden)
    monkeypatch.setattr(app, '_read_sessions_store', forbidden)
    monkeypatch.setattr(app, 'time', SimpleNamespace(time=time.time, monotonic=time.monotonic, sleep=lambda _: None))
    monkeypatch.setattr(app.BackupUIHandler, '_UI_SESSIONS', {app._session_digest('mount-stream-test'): {
        **identity, 'expires_at': time.time() + (-10 if expired else 100), 'created_at': time.time(),
    }})
    handler._handle_smb_mount_status_stream('mount_path=/mnt/borg-backup-ui/smb/nas')
    output = handler.wfile.getvalue()
    if expired:
        assert b'event: expired' in output
        assert b'mount_state' not in output
        assert len(reads) == 1
    else:
        assert output.count(b'data: ') == 1
        assert b': mount-status heartbeat' in output
        assert len(reads) == 3
