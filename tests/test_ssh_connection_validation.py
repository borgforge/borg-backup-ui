"""Offline regression checks for SSH connection fields across save, import and use."""

import shutil
import subprocess

import pytest

from test_settings_transfer_repository_model import _canonical_source
import repositories_api as repositories
import settings_transfer_api as transfer
import storage_objects_api as storage
import storagebox_api as box
from borg_ssh import configure_borg_ssh
from storage_profiles_api import (
    SSHConnectionError,
    build_storage_repo_uri,
    normalize_storage_profile_rows,
    ssh_connection,
)


PROFILE = {
    "key": "offsite", "name": "Offsite", "display_name": "Offsite",
    "storage_type": "ssh", "location": "storagebox", "base_path": "./backup",
    "user": "backup-1", "host": "box.example.test", "port": "23",
}


@pytest.mark.parametrize("field,value", [
    ("user", "-option"), ("user", "user@other"), ("user", "a" * 65), ("user", "x\n"),
    ("host", "-option"), ("host", "box:22"), ("host", "box name"), ("host", "x/y"),
    ("host", "x..test"), ("host", "999.0.0.1"), ("host", "[box]"), ("host", "::1%eth0"),
    ("port", "1.5"), ("port", 0), ("port", 65536), ("port", "-1"), ("port", True),
    ("port", "2_2"), ("port", "+22"), ("port", "22\n"),
])
def test_invalid_fields_rejected_before_save_or_command(tmp_path, field, value):
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    row = {**PROFILE, field: value}
    for action in (
        lambda: normalize_storage_profile_rows([row]),
        lambda: storage.replace_profile_storages(config, "storagebox", [row]),
        lambda: storage.create_storage_target(config, row),
        lambda: box._storagebox_ssh_base_cmd(row),
        lambda: repositories.effective_repository_path(row, "repo"),
        lambda: build_storage_repo_uri(row, "repo"),
        lambda: configure_borg_ssh({}, row),
    ):
        with pytest.raises(SSHConnectionError) as error:
            action()
        assert error.value.api_code == f"ssh_{field}_invalid"
    assert not storage.read_storage_store(config)["storages"]


@pytest.mark.parametrize("host,uri_host", [
    ("nas", "nas"), ("nas-01.example.test", "nas-01.example.test"),
    ("192.0.2.1", "192.0.2.1"), ("2001:db8::1", "[2001:db8::1]"),
    ("[2001:db8::1]", "[2001:db8::1]"),
])
@pytest.mark.parametrize("mode,port", [("shell", 1), ("borg_serve", 65535)])
def test_supported_targets_and_modes(tmp_path, host, uri_host, mode, port):
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    row = {**PROFILE, "host": host, "port": port, "ssh_mode": mode}
    saved = storage.create_storage_target(config, row)["storage"]
    assert saved["ssh_mode"] == mode
    user, bare, number = ssh_connection(saved)
    assert (user, bare, number) == ("backup-1", host.strip("[]"), str(port))
    cmd = box._storagebox_ssh_base_cmd(saved)
    assert cmd[-2:] == ["--", f"backup-1@{bare}"]
    uri = f"ssh://backup-1@{uri_host}:{port}/./backup/borg-backup-job"
    assert repositories.effective_repository_path(saved, "borg-backup-job") == uri
    assert build_storage_repo_uri(saved, "job") == uri
    assert "BORG_RSH" in configure_borg_ssh({}, saved, uri)


@pytest.mark.skipif(not shutil.which("ssh"), reason="OpenSSH client is unavailable")
@pytest.mark.parametrize("batch", [True, False])
def test_client_parses_destination_without_connecting(batch):
    cmd = box._storagebox_ssh_base_cmd(PROFILE, batch_mode=batch, force_tty=not batch)
    result = subprocess.run(["ssh", "-G", "-F", "/dev/null", *cmd[1:]], capture_output=True,
                            check=True, text=True, timeout=5)
    options = dict(line.split(" ", 1) for line in result.stdout.splitlines() if " " in line)
    assert (options["user"], options["hostname"], options["port"]) == ("backup-1", "box.example.test", "23")


@pytest.mark.parametrize("uri", ["ssh://%2Doption@box/repo", "ssh://-box/repo", "ssh://user@box:0/repo"])
def test_borg_destination_rejected_before_environment_changes(uri):
    env = {}
    with pytest.raises(SSHConnectionError):
        configure_borg_ssh(env, repository=uri)
    assert not env


def test_invalid_existing_profile_stays_editable_without_ssh(tmp_path, monkeypatch):
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    storage.write_storage_store(config, {"storages": [
        {**PROFILE, "storage_key": "bad", "profile_key": "bad", "user": "-option"},
        {**PROFILE, "storage_key": "good", "profile_key": "good"},
    ]})
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("unexpected SSH call"))
    assert box._storage_context(config, "good")["host"] == PROFILE["host"]
    rows = storage.settings_profiles_from_storages(config)["storage_profiles"]
    assert any(row["user"] == "-option" for row in normalize_storage_profile_rows(rows, validate=False))
    with pytest.raises(SSHConnectionError):
        box.storagebox_connection_test(config, "bad")
    with pytest.raises(SSHConnectionError):
        repositories.browse_repository_directories(config, "bad")


def test_job_inventory_validation_precedes_writes(tmp_path):
    source, _ = _canonical_source(tmp_path / "source")
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path / "target")}
    bundle = transfer.export_jobs_bundle(source)["bundle"]
    bundle["storages"][0].update({**PROFILE, "port": 0})
    with pytest.raises(SSHConnectionError):
        transfer.preview_jobs_bundle(config, bundle)
    with pytest.raises(SSHConnectionError):
        transfer.import_jobs_bundle(config, bundle, dry_run=False)
    assert not storage.read_storage_store(config)["storages"]
    assert not repositories.read_repository_store(config)["repositories"]


def test_encrypted_profile_validation_precedes_writes(tmp_path):
    source = {"BACKUP_SCRIPTS_DIR": str(tmp_path / "source")}
    target = {"BACKUP_SCRIPTS_DIR": str(tmp_path / "target")}
    storage.write_storage_store(source, {"storages": [
        {**PROFILE, "profile_key": "offsite", "storage_key": "offsite", "host": "-invalid"},
    ]})
    password = "synthetic-ssh-check"
    data = transfer.export_profile_secrets_backup(source, password)["payload_b64"]
    with pytest.raises(SSHConnectionError):
        transfer.preview_profile_secrets_backup(target, password, data)
    with pytest.raises(SSHConnectionError):
        transfer.import_profile_secrets_backup(target, password, data)
    assert not storage.read_storage_store(target)["storages"]


def test_key_argument_cannot_look_like_an_option():
    with pytest.raises(ValueError, match="SSH key path"):
        box._storagebox_ssh_base_cmd({**PROFILE, "ssh_key": "-option"})
