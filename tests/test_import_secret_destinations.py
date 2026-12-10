"""Regression coverage for managed profile and repository credential imports."""

import base64
import json
import stat
from pathlib import Path

import pytest

from test_settings_transfer_repository_model import _canonical_source
import settings_transfer_api as transfer
from repositories_api import read_repository_store
from storage_objects_api import replace_all_profile_storages

PASSWORD = "synthetic-import-test"


def _config(root):
    return {"BACKUP_SCRIPTS_DIR": str(root)}


@pytest.fixture
def profiles(tmp_path):
    """Export a synthetic source with three custom paths outside the target root."""
    source = tmp_path / "source"
    source.mkdir()
    for name in ("credentials", "key", "key.pub"):
        (source / name).write_bytes(name.encode())
    config = _config(source)
    replace_all_profile_storages(config, {
        "smb_profiles": [{"key": "share", "name": "Share", "server": "nas", "share": "data",
                          "username": "backup", "mount_path": "/mnt/share", "password_file": str(source / "credentials")}],
        "storage_profiles": [{"key": "remote", "name": "Remote", "host": "example.invalid",
                              "user": "backup", "base_path": "/./backup", "ssh_key_path": str(source / "key")}],
    })
    return transfer.export_profile_secrets_backup(config, PASSWORD)["payload_b64"]


def test_profile_roundtrip_preview_skip_and_overwrite(tmp_path, profiles):
    root = tmp_path / "target"
    config = _config(root)
    directory = root / "secrets"
    preview = transfer.preview_profile_secrets_backup(config, PASSWORD, profiles)
    assert {Path(row["target_path"]).parent for row in preview["entries"]} == {directory}
    assert not directory.exists()
    result = transfer.import_profile_secrets_backup(config, PASSWORD, profiles)
    assert result["restored_count"] == 3
    stored = transfer._canonical_profile_payload(config)
    smb = Path(stored["smb_profiles"][0]["password_file"])
    ssh = Path(stored["storage_profiles"][0]["ssh_key_path"])
    for file, value in [(smb, b"credentials"), (ssh, b"key"), (Path(str(ssh) + ".pub"), b"key.pub")]:
        assert file.parent == directory and file.read_bytes() == value
        assert stat.S_IMODE(file.stat().st_mode) == 0o600
    smb.write_bytes(b"local")
    result = transfer.import_profile_secrets_backup(config, PASSWORD, profiles, mode="skip")
    assert result["restored_count"] == 0 and smb.read_bytes() == b"local"
    result = transfer.import_profile_secrets_backup(config, PASSWORD, profiles, mode="overwrite",
                                                    selected_entries=["smb:share:smb_cred"])
    assert result["restored_count"] == 1 and smb.read_bytes() == b"credentials"
    assert all(row["status"] == "present_match" for row in transfer.preview_profile_secrets_backup(
        config, PASSWORD, profiles)["entries"])


def test_profile_mapping_preserves_custom_paths_and_rejects_bad_keys(tmp_path, profiles):
    config = _config(tmp_path / "source")
    file = tmp_path / "source" / "credentials"
    file.write_bytes(b"existing")
    result = transfer.import_profile_secrets_backup(config, PASSWORD, profiles, mode="overwrite", settings_mode="ignore")
    assert result["restored_count"] == 0 and file.read_bytes() == b"existing"
    with pytest.raises(transfer.ImportSecretTargetError):
        transfer.import_profile_secrets_backup(config, PASSWORD, profiles, profile_map={"smb:share:smb_cred": "../bad"})
    result = transfer.import_profile_secrets_backup(config, PASSWORD, profiles, mode="overwrite",
                                                    per_profile_mode={"smb:share": "rename"})
    assert result["restored_count"] == 1 and file.read_bytes() == b"existing"
    assert (tmp_path / "source/secrets/.smb-share_2.cred").read_bytes() == b"credentials"


@pytest.mark.parametrize("name", ["", ".smb-share.cred", ".ssh-remote", ".ssh-remote.pub"])
def test_profile_link_rejected_before_profile_changes(tmp_path, profiles, name):
    root = tmp_path / "target"
    directory = root / "secrets"
    sentinel = tmp_path / "outside"
    sentinel.mkdir()
    if name:
        directory.mkdir(parents=True)
        (directory / name).symlink_to(sentinel / "missing")
    else:
        root.mkdir()
        directory.symlink_to(sentinel, target_is_directory=True)
    for operation in (transfer.preview_profile_secrets_backup, transfer.import_profile_secrets_backup):
        with pytest.raises(transfer.ImportSecretTargetError):
            operation(_config(root), PASSWORD, profiles)
    assert not list(sentinel.iterdir())
    assert not (root / "config/storages.json").exists()


@pytest.fixture
def jobs(tmp_path):
    """Produce a real encrypted bundle with a single canonical repository."""
    config, _ = _canonical_source(tmp_path / "source")
    return transfer.export_jobs_bundle_encrypted(config, PASSWORD)["payload_b64"]


def test_jobs_use_local_passphrase_and_preserve_conflict(tmp_path, jobs):
    root = tmp_path / "target"
    config = _config(root)
    target = root / "secrets/.borg-passphrase-repo_appdata"
    assert transfer.import_jobs_bundle_encrypted(config, PASSWORD, jobs)["restored_passphrases"] == 0
    assert not target.exists()
    result = transfer.import_jobs_bundle_encrypted(config, PASSWORD, jobs, dry_run=False)
    assert result["restored_passphrases"] == 1
    assert read_repository_store(config)["repositories"][0]["passphrase_ref"] == str(target)
    assert target.read_bytes() == b"secret\n" and stat.S_IMODE(target.stat().st_mode) == 0o600
    target.write_bytes(b"locally-changed")
    result = transfer.import_jobs_bundle_encrypted(config, PASSWORD, jobs, mode="overwrite", dry_run=False)
    assert result["passphrase_conflicts"] == ["repo_appdata"]
    assert result["restored_passphrases"] == 0 and target.read_bytes() == b"locally-changed"
    assert "locally-changed" not in json.dumps(result)
    assert not list(target.parent.glob(".import-*"))


def test_skipped_jobs_and_unmatched_selection_restore_nothing(tmp_path, jobs):
    root = tmp_path / "target"
    config = _config(root)
    target = root / "secrets/.borg-passphrase-repo_appdata"
    initial = transfer.import_jobs_bundle_encrypted(config, PASSWORD, jobs, dry_run=False, import_passphrases=False)
    key = initial["report"][0]["job_key"]
    for options in ({"mode": "overwrite", "per_job_mode": {key: "skip"}},
                    {"selected_jobs": ["absent"]}, {"import_jobs": False, "selected_jobs": ["absent"]}):
        result = transfer.import_jobs_bundle_encrypted(config, PASSWORD, jobs, dry_run=False, **options)
        assert not target.exists() and result["restored_passphrases"] == 0
    transfer.import_jobs_bundle_encrypted(config, PASSWORD, jobs, dry_run=False, import_jobs=False, selected_jobs=[key])
    assert target.read_bytes() == b"secret\n"


def test_passphrase_link_is_rejected_before_inventory_changes(tmp_path, jobs):
    root = tmp_path / "target"
    target = root / "secrets/.borg-passphrase-repo_appdata"
    target.parent.mkdir(parents=True)
    sentinel = tmp_path / "outside"
    sentinel.write_bytes(b"unchanged")
    target.symlink_to(sentinel)
    with pytest.raises(transfer.ImportSecretTargetError):
        transfer.import_jobs_bundle_encrypted(_config(root), PASSWORD, jobs, dry_run=False)
    assert sentinel.read_bytes() == b"unchanged"
    assert not (root / "config/repositories.json").exists()


def test_staging_failure_leaves_existing_file_untouched(tmp_path, monkeypatch):
    file = tmp_path / "original"
    file.write_bytes(b"old")
    def fail(_fd):
        raise OSError("synthetic write failure")
    monkeypatch.setattr(transfer.os, "fsync", fail)
    with pytest.raises(OSError):
        transfer._write_import_secret(file, b"new", overwrite=True)
    assert file.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [file]


def test_shared_repository_import_follows_applied_jobs(tmp_path):
    from job_fixtures import job_id
    source, _ = _canonical_source(tmp_path / "source")
    root = tmp_path / "target"
    config = _config(root)
    first = transfer.export_jobs_bundle_encrypted(source, PASSWORD)["payload_b64"]
    transfer.import_jobs_bundle_encrypted(config, PASSWORD, first, dry_run=False, import_passphrases=False)
    directory = tmp_path / "source/config/jobs"
    job = json.loads(next(directory.glob("*.json")).read_text())
    job.update(job_id=job_id("other"), job_key=job_id("other"), name="Other",
               archive_prefix="other-backup", archive_prefixes=["other-backup"])
    (directory / (job["job_id"] + ".json")).write_text(json.dumps(job))
    both = transfer.export_jobs_bundle_encrypted(source, PASSWORD)["payload_b64"]
    preview = transfer.preview_jobs_bundle_encrypted(config, PASSWORD, both)
    target = root / "secrets/.borg-passphrase-repo_appdata"
    assert all(row["passphrase"]["target_path"] == str(target) for row in preview["jobs"])
    assert all(row["passphrase"]["local"] is None for row in preview["jobs"])
    result = transfer.import_jobs_bundle_encrypted(config, PASSWORD, both, dry_run=False)
    assert result["imported_count"] == 1 and result["restored_passphrases"] == 1
    assert target.read_bytes() == b"secret\n"


def test_invalid_repository_key_and_traversal_reference(tmp_path):
    source, _ = _canonical_source(tmp_path / "source")
    config = _config(tmp_path / "target")
    bundle = transfer.export_jobs_bundle(source)["bundle"]
    bundle["repositories"][0]["passphrase_ref"] = "../outside"
    transfer.import_jobs_bundle(config, bundle, dry_run=False)
    expected = tmp_path / "target/secrets/.borg-passphrase-repo_appdata"
    assert read_repository_store(config)["repositories"][0]["passphrase_ref"] == str(expected)
    bundle["repositories"][0]["repository_key"] = bundle["jobs"][0]["repository_key"] = "../bad"
    with pytest.raises(transfer.ImportSecretTargetError):
        transfer.import_jobs_bundle(_config(tmp_path / "other"), bundle, dry_run=False)
    assert not (tmp_path / "other/config/repositories.json").exists()


def test_no_replace_handles_concurrent_creation(tmp_path, monkeypatch):
    file = tmp_path / "local"
    original = transfer._publish_new_secret

    def publish(directory, staging, name):
        file.write_bytes(b"concurrent")
        original(directory, staging, name)

    monkeypatch.setattr(transfer, "_publish_new_secret", publish)
    assert not transfer._write_import_secret(file, b"import")
    assert file.read_bytes() == b"concurrent"
    assert list(tmp_path.iterdir()) == [file]
