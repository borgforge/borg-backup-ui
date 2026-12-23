from job_fixtures import identified_job, job_id
from pathlib import Path
import json
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
API_ROOT = ROOT / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from repositories_api import write_repository_store
from storage_objects_api import write_storage_store
from wizard_api import generate_flow_preview, load_job_for_wizard, save_job, validate_params


def _storagebox_params() -> dict:
    return {"archive_prefix": 'flash-backup',
        "type_id": "flash",
        "job_name": "Flash",
        "location": "storagebox",
        "storage_profile_key": "storage-1",
        "source_paths": ["/boot"],
        "encryption": "none",
    }


class _RunResult:
    def __init__(self, returncode: int):
        self.returncode = returncode
        self.stdout = ""
        self.stderr = "not found" if returncode else ""


def test_wizard_preview_does_not_initialize_unmanaged_storagebox_repository():
    flow = generate_flow_preview(_storagebox_params(), {}, Path("/tmp/scripts"))

    assert flow["remote_repo"]["checked"] is False
    assert flow["remote_repo"]["exists"] is False
    assert flow["remote_repo"]["needs_init_confirm"] is False


def test_wizard_preview_resolves_only_the_selected_repository_object(tmp_path: Path):
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path)}
    write_storage_store(config, {"storages": [{
        "storage_key": "storage_storagebox_test",
        "display_name": "Storagebox",
        "storage_type": "ssh",
        "location": "storagebox",
        "identity": "storagebox-profile:storage-1",
        "profile_key": "storage-1",
        "host": "u123.your-storagebox.de",
        "port": "23",
        "user": "u123",
        "base_path": "./backup",
    }]})
    write_repository_store(config, {"repositories": [{
        "repository_key": "repo_flash_storagebox_test",
        "display_name": "Flash Storagebox",
        "storage_key": "storage_storagebox_test",
        "relative_path": "borg-backup-flash",
        "encryption": "none",
    }]})
    params = _storagebox_params()
    params["repository_key"] = "repo_flash_storagebox_test"

    flow = generate_flow_preview(params, config, Path("/tmp/scripts"))

    assert flow["summary"]["repo"] == (
        "ssh://u123@u123.your-storagebox.de:23/./backup/borg-backup-flash"
    )


def test_wizard_preview_ui_deduplicates_repository_status_fallbacks():
    script = (ROOT / "ui" / "js" / "pages" / "wizard.js").read_text(encoding="utf-8")

    assert "function _wizardDistinctApiMessage(payload, fallback)" in script
    assert "value: repoDetail ? `${repoState} (${repoDetail})` : repoState" in script
    assert "repoStatusEl.textContent = repoDetail ? `${repoState} ${repoDetail}` : repoState" in script
    assert "apiMessage(remoteRepo, repoState)})" not in script
    assert "repoStatusEl.textContent = `${repoState} ${apiMessage(remoteRepo, repoState)}`" not in script


def test_wizard_preview_exposes_stable_step_codes_and_english_fallbacks(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: _RunResult(0))
    params = _storagebox_params()
    params["source_paths"] = ["/boot", "/mnt/user/appdata"]

    flow = generate_flow_preview(params, {}, Path("/tmp/scripts"))

    assert [step["code"] for step in flow["step_codes"]] == [
        "resourceLocksAcquire",
        "prechecks",
        "borgCreate",
        "borgMaintenance",
        "repositoryStats",
        "statusNotification",
        "resourceLocksRelease",
    ]
    assert flow["step_codes"][2]["params"] == {"count": 2, "exclusions": 0}
    fallback = "\n".join(flow["steps"])
    assert "Pfade" not in fallback
    assert "Quelle(n)" not in fallback
    assert "Wartung" not in fallback
    assert "Benachrichtigung" not in fallback


def test_wizard_preview_supports_docker_exclusion_mode(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: _RunResult(0))
    params = _storagebox_params()
    params.update({
        "source_paths": ["/mnt/user/appdata"],
        "docker_control": {
            "mode": "except_selected",
            "selected": ["AdGuard-Home"],
            "ack_appdata_risk": True,
        },
    })

    flow = generate_flow_preview(params, {}, Path("/tmp/scripts"))

    assert flow["summary"]["docker"] is True
    assert flow["summary"]["docker_mode"] == "except_selected"
    assert flow["summary"]["docker_selected"] == ["AdGuard-Home"]
    assert "Stop all Docker containers except selected containers (1 kept running)" in flow["steps"]


def test_wizard_preview_validation_defers_appdata_risk_ack_until_save(tmp_path: Path) -> None:
    source = tmp_path / "mnt" / "cache" / "appdata"
    source.mkdir(parents=True)
    params = _storagebox_params()
    params.update({
        "source_paths": [str(source)],
        "location": "local",
        "storage_key": "storage_local_test",
        "repository_key": "repo_appdata_local_test",
        "docker_control": {"mode": "none", "selected": [], "ack_appdata_risk": False},
    })

    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path / "data")}
    write_storage_store(config, {"storages": [{
        "storage_key": "storage_local_test",
        "display_name": "Local",
        "storage_type": "local",
        "location": "local",
        "path_raw": str(tmp_path / "repo-root"),
    }]})
    write_repository_store(config, {"repositories": [{
        "repository_key": "repo_appdata_local_test",
        "display_name": "Appdata Local",
        "storage_key": "storage_local_test",
        "relative_path": "borg-backup-appdata",
        "encryption": "none",
    }]})

    validate_params(
        params,
        tmp_path / "scripts",
        tmp_path / "data",
        ui_config=config,
        require_runtime_ack=False,
    )

    with pytest.raises(ValueError, match="Appdata backup risk must be acknowledged"):
        validate_params(params, tmp_path / "scripts", tmp_path / "data", ui_config=config)


@pytest.fixture
def ssh_job_config(tmp_path: Path):
    """Provide an isolated SSH target and repository for wizard save and transfer tests."""
    config = {"BACKUP_SCRIPTS_DIR": str(tmp_path / "data")}
    write_storage_store(config, {"storages": [{
        "storage_key": "storage_storagebox_test",
        "display_name": "Storagebox",
        "storage_type": "ssh",
        "location": "storagebox",
        "identity": "storagebox-profile:storage-1",
        "profile_key": "storage-1",
        "host": "u123.your-storagebox.de",
        "port": "23",
        "user": "u123",
        "base_path": "./backup",
    }]})
    write_repository_store(config, {"repositories": [{
        "repository_key": "repo_flash_storagebox_test",
        "display_name": "Flash Storagebox",
        "repository_name": "borg-backup-flash",
        "location": "storagebox",
        "storage_type": "ssh",
        "storage_key": "storage_storagebox_test",
        "relative_path": "borg-backup-flash",
        "encryption": "none",
    }]})
    return config


def test_upload_limit_roundtrip(tmp_path: Path, ssh_job_config):
    from jobs_api import list_jobs
    from settings_transfer_api import ConfigurationExportError, export_jobs_bundle, import_jobs_bundle
    config = ssh_job_config
    scripts = tmp_path / "scripts"
    rate = {"value": "40", "unit": "Mbit/s"}
    params = dict(_storagebox_params(), repository_key="repo_flash_storagebox_test",
                  upload_limit=rate, source_paths=[str(tmp_path)])
    validate_params(params, scripts, tmp_path / "data", ui_config=config)
    assert generate_flow_preview(params, config, scripts)["summary"]["upload_limit_kib"] == 4882
    result = save_job(params, scripts, tmp_path / "data", config)
    key = result["job_id"]
    assert load_job_for_wizard(key, scripts, config)["upload_limit"] == rate
    assert list_jobs(config, {})[0]["upload_limit"] == rate
    bundle = export_jobs_bundle(config)["bundle"]
    target = {"BACKUP_SCRIPTS_DIR": str(tmp_path / "imported")}
    import_jobs_bundle(target, bundle, dry_run=False)
    assert export_jobs_bundle(target)["bundle"]["jobs"][0]["upload_limit"] == rate
    bundle["jobs"][0]["upload_limit"] = {"unit": "KiB/s", "value": "-1"}
    with pytest.raises(ConfigurationExportError):
        import_jobs_bundle(target, bundle)
    params.update(existing_job_key=key, _wizard_mode="edit", upload_limit=None)
    save_job(params, scripts, tmp_path / "data", config)
    assert load_job_for_wizard(key, scripts, config)["upload_limit"] is None
    assert "upload_limit" not in json.loads(Path(result["metadata_path"]).read_text())


@pytest.mark.parametrize("unit,value,expected", [
    ("Mbit/s", "40", 4882), ("MB/s", "5", 4882), ("KiB/s", 128, 128),
    ("MB/s", "1.024", 1000), ("Mbit/s", "0.009", 1),
])
def test_upload_limit_units(unit, value, expected):
    from job_settings import upload_limit_kib
    assert upload_limit_kib({"location": "storagebox", "upload_limit": {"unit": unit, "value": value}}) == expected


def test_existing_ssh_jobs_have_no_limit():
    from job_settings import upload_limit_kib
    assert upload_limit_kib({"location": "storagebox"}) == 0


@pytest.mark.parametrize("limit", [
    False, "40", {"unit": "MB/s", "value": "1", "extra": True}, {}, {"unit": "KiB/s", "value": 0}, {"unit": "KiB/s", "value": "1.5"},
    {"unit": "MB/s", "value": "0.001"}, {"unit": "Mbit/s", "value": "0.008"},
    {"unit": "MB/s", "value": "1e2"}, {"unit": "X", "value": "1"},
    {"unit": "KiB/s", "value": "5 --other"}, {"unit": [], "value": 1},
])
def test_invalid_upload_limit_rejected(limit):
    from job_settings import JobSettingsError, upload_limit_kib
    with pytest.raises(JobSettingsError):
        upload_limit_kib({"location": "storagebox", "upload_limit": limit})


@pytest.mark.parametrize("location", ["local", "usb", "smb"])
def test_upload_limit_requires_ssh(location):
    from job_settings import JobSettingsError, upload_limit_kib
    with pytest.raises(JobSettingsError):
        upload_limit_kib({"location": location, "upload_limit": {"unit": "MB/s", "value": 5}})


@pytest.mark.parametrize("force", [None, False, True])
def test_save_storagebox_job_uses_existing_repository_object(tmp_path: Path, force, ssh_job_config):
    config = ssh_job_config
    params = _storagebox_params()
    params["repository_key"] = "repo_flash_storagebox_test"
    params["vm_control"] = {"mode": "selected", "selected": ["test-vm"]}
    if force is not None:
        params["vm_control"]["force_stop"] = force
    result = save_job(params, tmp_path / "scripts", tmp_path / "data", config)
    metadata = json.loads(Path(result["metadata_path"]).read_text(encoding="utf-8"))

    assert metadata["repository_key"] == "repo_flash_storagebox_test"
    assert metadata["vm_control"]["force_stop"] is (force is True)
    loaded = load_job_for_wizard(result["job_id"], tmp_path / "scripts", config)
    assert loaded["vm_control"]["force_stop"] is (force is True)
    edited = save_job({**params, "existing_job_key": result["job_id"], "_wizard_mode": "edit"}, tmp_path / "scripts", tmp_path / "data", config)
    assert json.loads(Path(edited["metadata_path"]).read_text())["vm_control"]["force_stop"] is (force is True)
    assert "remote_init_confirmed" not in metadata
    assert "create_repo_if_missing" not in metadata
    assert "repo" not in metadata
    assert "passphrase" not in metadata


def test_save_storagebox_job_without_repository_object_is_rejected(tmp_path: Path):
    with pytest.raises(ValueError, match="Selected repository object was not found"):
        save_job(_storagebox_params(), tmp_path / "scripts", tmp_path / "data", {})


def test_edit_wizard_resolves_canonical_repository_object(tmp_path: Path, monkeypatch):
    data_root = tmp_path / "borg-backup"
    scripts_dir = data_root / "scripts"
    jobs_dir = data_root / "config" / "jobs"
    scripts_dir.mkdir(parents=True)
    jobs_dir.mkdir(parents=True)
    (jobs_dir / (job_id('vms_local') + ".json")).write_text(
        json.dumps(identified_job({
            "schema_version": 3,
            "job_key": job_id('vms_local'),
            "backup_type": "vms",
            "location": "local",
            "name": "VMs",
            "enabled": True,
            "runner": "scriptless-wizard-runner",
            "repository_key": "repo_vms_local_test",
            "source_paths": ["/mnt/user/domains"],
            "archive_prefixes": ["oldvms-backup"],
        })),
        encoding="utf-8",
    )
    config = {"BACKUP_SCRIPTS_DIR": str(data_root)}
    write_storage_store(config, {"storages": [{
        "storage_key": "storage_local_test",
        "display_name": "Local",
        "storage_type": "local",
        "location": "local",
        "identity": "local:/mnt/remotes/192.168.1.5_raid_backup",
        "base_path": "/mnt/remotes/192.168.1.5_raid_backup",
    }]})
    write_repository_store(config, {"repositories": [{
        "repository_key": "repo_vms_local_test",
        "display_name": "VMs",
        "storage_key": "storage_local_test",
        "relative_path": "borg-backup-vms",
        "encryption": "none",
    }]})

    monkeypatch.setattr(
        "config_api.read_expanded_conf",
        lambda _cfg: {
            "BACKUP_PATHS_VMS": "/mnt/legacy/domains",
        },
    )

    loaded = load_job_for_wizard(
        job_id('vms_local'),
        scripts_dir,
        config,
    )

    assert loaded["repo_path"] == "/mnt/remotes/192.168.1.5_raid_backup/borg-backup-vms"
    assert loaded["source_paths"] == ["/mnt/user/domains"]
    assert loaded["archive_prefixes"] == ["vms-backup", "oldvms-backup"]


def test_edit_wizard_keeps_broken_assignment_repairable(tmp_path: Path, monkeypatch):
    data_root = tmp_path / "borg-backup"
    scripts_dir = data_root / "scripts"
    jobs_dir = data_root / "config" / "jobs"
    scripts_dir.mkdir(parents=True)
    jobs_dir.mkdir(parents=True)
    (jobs_dir / (job_id('photos_smb') + ".json")).write_text(json.dumps(identified_job({
        "schema_version": 3,
        "job_key": job_id('photos_smb'),
        "backup_type": "photos",
        "location": "smb",
        "name": "Photos",
        "enabled": True,
        "runner": "scriptless-wizard-runner",
        "repository_key": "repo_missing",
        "source_paths": ["/mnt/user/photos"],
    })), encoding="utf-8")
    config = {"BACKUP_SCRIPTS_DIR": str(data_root)}
    write_storage_store(config, {"storages": []})
    write_repository_store(config, {"repositories": []})
    monkeypatch.setattr("config_api.read_expanded_conf", lambda _cfg: {})

    loaded = load_job_for_wizard(job_id('photos_smb'), scripts_dir, config)

    assert loaded["repository_key"] == "repo_missing"
    assert loaded["repo_path"] == ""
    assert "Assigned repository was not found" in loaded["repository_assignment_error"]
    assert loaded["source_paths"] == ["/mnt/user/photos"]
