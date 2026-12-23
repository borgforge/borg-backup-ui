"""
api/settings_transfer_api.py

Export/Import von Job-Konfigurationen sowie verschlüsseltes Backup von
Passphrase-Dateien.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

from config_api import get_smb_profile_job_refs
from jobs_api import get_jobs_meta_dir, resolve_data_root, resolve_scripts_dir
from schedule_api import get_schedules, write_schedules
from storage_profiles_api import ssh_connection


_AUTHENTICATED_EXPORT_MAGIC = b"BBUI-AUTH-ENC-V2\n"
_AUTHENTICATED_PLAINTEXT_MAGIC = b"BBUI-AUTH-PLAINTEXT-V2\n"
_AUTHENTICATED_EXPORT_FORMAT = "bbui-authenticated-export"
_AUTHENTICATED_EXPORT_VERSION = 2
_AUTHENTICATED_EXPORT_ITERATIONS = 200000
_AUTHENTICATED_EXPORT_SALT_BYTES = 16
_AUTHENTICATED_EXPORT_TAG_BYTES = 32
_LEGACY_OPENSSL_MAGIC = b"Salted__"
_ENCRYPTION_FORMAT_AUTHENTICATED = "authenticated-v2"
_ENCRYPTION_FORMAT_LEGACY = "legacy-openssl-aes-256-cbc"


class EncryptedExportError(ValueError):
    """Safe, localized API error for encrypted export handling."""

    def __init__(self, api_code: str, message: str):
        super().__init__(message)
        self.api_code = str(api_code or "encrypted_export_invalid")


class ConfigurationExportError(ValueError):
    """The supplied job/profile export format is unsupported or inconsistent."""
    api_code = "configuration_export_unsupported"

    def __init__(self):
        super().__init__("This configuration package uses a format that is no longer supported. The import was aborted and no changes were made. Update and migrate the source installation, then create a new configuration export.")


def _validate_imported_ssh(payload: dict) -> None:
    """Reject invalid SSH destinations in profile and job packages before any writes."""
    settings = payload.get("settings_payload")
    profiles = settings.get("storage_profiles") if isinstance(settings, dict) else None
    storages = payload.get("storages")
    for rows in (profiles, storages):
        if rows is not None and not isinstance(rows, list):
            raise ConfigurationExportError()
    for row in profiles or []:
        if isinstance(row, dict):
            ssh_connection(row)
    for row in storages or []:
        if isinstance(row, dict) and any(
            str(row.get(key) or "").strip().lower() in {"ssh", "storagebox"}
            for key in ("location", "storage_type")
        ):
            ssh_connection(row)


def _validate_jobs_bundle(bundle: dict) -> None:
    """Require a supported bundle and valid canonical job metadata.

    Raises ConfigurationExportError for malformed jobs and SSHConnectionError
    for invalid SSH fields before import writes any data.
    """
    from job_identity import metadata_job_id
    from job_settings import JOB_SETTINGS_SCHEMA, explicit_job_settings, upload_limit_kib
    from archive_prefix import job_archive_prefixes
    from job_source_paths import normalize_source_paths
    if not isinstance(bundle, dict) or bundle.get("format") not in {"bbui-job-bundle-v3", "bbui-job-bundle-v4", "bbui-job-bundle-v5"} or not isinstance(bundle.get("jobs"), list):
        raise ConfigurationExportError()
    _validate_imported_ssh(bundle)
    from job_groups import validate_definition, identifier
    exported_groups = bundle.get('job_groups', [])
    if not isinstance(exported_groups, list):
        raise ConfigurationExportError()
    group_ids = set()
    for group in exported_groups:
        try:
            validate_definition(group)
            key = identifier(group.get('id'))
            if key in group_ids:
                raise ValueError('Duplicate group identity')
            group_ids.add(key)
        except (ValueError, TypeError, AttributeError) as exc:
            raise ConfigurationExportError() from exc
    from database_profiles import validate_stored_profile
    db_rows = bundle.get('database_profiles', [])
    if not isinstance(db_rows, list):
        raise ConfigurationExportError()
    try:
        db_rows = [validate_stored_profile(row) for row in db_rows]
        if len({row['id'] for row in db_rows}) != len(db_rows):
            raise ConfigurationExportError()
    except (ValueError, TypeError):
        raise ConfigurationExportError() from None
    for job in bundle["jobs"]:
        if not isinstance(job, dict) or job.get("schema_version") != JOB_SETTINGS_SCHEMA:
            raise ConfigurationExportError()
        try:
            metadata_job_id(job)
            explicit_job_settings(job)
            upload_limit_kib(job)
            job_archive_prefixes(job)
            normalize_source_paths(job.get("source_paths"), allow_empty=bool(job.get("database_profile_ids")))
            from job_exclusions import marker_names, upload_bytes
            marker_names(job.get("exclude_if_present"))
            if job.get("exclude_from") is not None:
                upload_bytes(job["exclude_from"])
        except (ValueError, TypeError, KeyError) as exc:
            raise ConfigurationExportError() from exc


def _validate_profile_export(payload: dict) -> None:
    if (not isinstance(payload, dict) or payload.get("format") != "bbui-profile-secrets-v2"
            or not isinstance(payload.get("manifest"), list)
            or not isinstance(payload.get("files"), list)
            or not isinstance(payload.get("settings_payload"), dict)):
        raise ConfigurationExportError()
    _validate_imported_ssh(payload)


def _canonical_profile_payload(config: dict) -> dict:
    from storage_objects_api import settings_profiles_from_storages
    profiles = settings_profiles_from_storages(config)
    return {
        "schema_version": 1,
        "local_profiles": profiles.get("local_profiles", []),
        "usb_profiles": profiles.get("usb_profiles", []),
        "smb_profiles": profiles.get("smb_profiles", []),
        "storage_profiles": profiles.get("storage_profiles", []),
    }


def _write_canonical_profile_payload(config: dict, payload: dict) -> None:
    from storage_objects_api import replace_all_profile_storages
    replace_all_profile_storages(config, payload)


def _jobs_dir(config: dict) -> Path:
    scripts_dir = resolve_scripts_dir(config)
    data_root = resolve_data_root(config)
    d = get_jobs_meta_dir(scripts_dir, data_root)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _schedules_path(config: dict) -> Path:
    base = Path(config.get("BACKUP_SCRIPTS_DIR", "/boot/config/borg-backup"))
    return base / "config" / "schedules.json"


def export_jobs_bundle(config: dict, selected_keys: List[str] | None = None) -> dict:
    """Build a JSON job bundle with linked repositories, storage and schedules.

    ``selected_keys`` limits exported jobs when nonempty. Returns the bundle,
    serialized text, suggested filename and job count. Complete job groups use
    bundle v5; partial group selections are omitted. This plain export
    records passphrase metadata, not passphrase file contents.
    """
    selected = set((selected_keys or []))
    jobs_dir = _jobs_dir(config)
    schedules = get_schedules(config)
    jobs: List[dict] = []
    repository_keys: set[str] = set()
    for p in sorted(jobs_dir.glob("*.json")):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        key = str(raw.get("job_key") or p.stem).strip()
        if selected and key not in selected:
            continue
        from job_exclusions import exported_file
        if raw.get("exclude_from"):
            raw["exclude_from"] = exported_file(raw["exclude_from"], jobs_dir, key)
        jobs.append(raw)
        repository_key = str(raw.get("repository_key") or "").strip()
        if repository_key:
            repository_keys.add(repository_key)

    from repositories_api import read_repository_store
    from storage_objects_api import read_storage_store
    repositories = [
        row for row in read_repository_store(config).get("repositories", [])
        if str(row.get("repository_key") or "").strip() in repository_keys
    ]
    storage_keys = {str(row.get("storage_key") or "").strip() for row in repositories}
    storages = [
        row for row in read_storage_store(config).get("storages", [])
        if str(row.get("storage_key") or "").strip() in storage_keys
    ]
    passphrase_meta: Dict[str, dict] = {}
    for repository in repositories:
        repository_key = str(repository.get("repository_key") or "").strip()
        pp_path = str(repository.get("passphrase_ref") or "").strip()
        if pp_path:
            f = Path(pp_path)
            if f.exists() and f.is_file():
                b = f.read_bytes()
                passphrase_meta[repository_key] = {
                    "path": str(f),
                    "exists": True,
                    "sha256": hashlib.sha256(b).hexdigest(),
                    "size": len(b),
                }
            else:
                passphrase_meta[repository_key] = {"path": pp_path, "exists": False}
    bundle = {
        "format": "bbui-job-bundle-v4" if any(
            job.get("exclude_from") or job.get("exclude_if_present")
            or job.get("retention", {}).get("mode", "tiered") != "tiered"
            or int(job.get("retention", {}).get("hourly", 0))
            or job.get("retention", {}).get("within") for job in jobs
        ) else "bbui-job-bundle-v3",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "jobs": jobs,
        "repositories": repositories,
        "storages": storages,
        "schedules": {k: v for k, v in schedules.items() if not selected or k in selected},
        "passphrase_meta": passphrase_meta,
        "keyfile_meta": {},
        "settings_payload": _canonical_profile_payload(config),
    }
    from job_groups import definitions
    exported_ids = {j.get('job_id') or j.get('job_key') for j in jobs}
    from database_profiles import stored_profiles
    database_ids = list(dict.fromkeys(x for job in jobs for x in job.get('database_profile_ids', [])))
    database_rows = stored_profiles(config)
    if any(identifier not in {row['id'] for row in database_rows} for identifier in database_ids):
        raise ConfigurationExportError()
    bundle['database_profiles'] = [row for row in database_rows if not selected or row['id'] in database_ids]
    bundle['job_groups'] = [g for g in definitions(config)['groups'] if set(g['jobs']) <= exported_ids]
    if bundle['job_groups'] or bundle['database_profiles']:
        bundle['format'] = 'bbui-job-bundle-v5'
    bundle["keyfile_meta"] = _collect_job_key_files(config, bundle, include_content=False)
    text = json.dumps(bundle, indent=2, ensure_ascii=False) + "\n"
    return {
        "bundle": bundle,
        "bundle_text": text,
        "filename": f"bbui-jobs-export-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json",
        "job_count": len(jobs),
    }


def _collect_job_passphrase_files(bundle: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    repositories = bundle.get("repositories") if isinstance(bundle.get("repositories"), list) else []
    for repository in repositories:
        if not isinstance(repository, dict):
            continue
        repository_key = str(repository.get("repository_key") or "").strip()
        if not repository_key:
            continue
        pp_path = str(repository.get("passphrase_ref") or "").strip()
        if not pp_path:
            continue
        p = Path(pp_path)
        if not p.is_file():
            continue
        content = p.read_bytes()
        out[repository_key] = {
            "path": str(p),
            "sha256": hashlib.sha256(content).hexdigest(),
            "content_b64": base64.b64encode(content).decode("ascii"),
        }
    return out


def _collect_job_key_files(config: dict, bundle: dict, *, include_content: bool) -> dict[str, dict]:
    from borg_key_store import borg_keys_dir, find_key_file, is_keyfile_encryption

    out: dict[str, dict] = {}
    repositories = bundle.get("repositories") if isinstance(bundle.get("repositories"), list) else []
    for repository in repositories:
        if not isinstance(repository, dict) or not is_keyfile_encryption(repository.get("encryption")):
            continue
        repository_key = str(repository.get("repository_key") or "").strip()
        repository_id = str(repository.get("borg_repository_id") or "").strip().lower()
        if not repository_key or not repository_id:
            continue
        key_file = find_key_file(borg_keys_dir(config), repository_id)
        if key_file is None:
            out[repository_key] = {"repository_id": repository_id, "exists": False}
            continue
        content = key_file.read_bytes()
        row = {
            "repository_id": repository_id,
            "filename": key_file.name,
            "exists": True,
            "sha256": hashlib.sha256(content).hexdigest(),
            "size": len(content),
        }
        if include_content:
            row["content_b64"] = base64.b64encode(content).decode("ascii")
        out[repository_key] = row
    return out


def _repository_needs_borg_key_export(repository: dict) -> bool:
    mode = str(repository.get("encryption") or "").strip().lower()
    return mode.startswith("repokey") or mode.startswith("authenticated")


def _collect_repository_key_exports(config: dict, bundle: dict) -> dict[str, dict]:
    from repositories_api import export_repository_key

    out: dict[str, dict] = {}
    repositories = bundle.get("repositories") if isinstance(bundle.get("repositories"), list) else []
    for repository in repositories:
        if not isinstance(repository, dict) or not _repository_needs_borg_key_export(repository):
            continue
        repository_key = str(repository.get("repository_key") or "").strip()
        if not repository_key:
            continue
        try:
            exported = export_repository_key(config, repository_key)
            key_data = str(exported.get("key_data") or "")
            encoded = key_data.encode("utf-8")
            out[repository_key] = {
                "exists": True,
                "repository_id": str(exported.get("repository_id") or "").strip().lower(),
                "sha256": hashlib.sha256(encoded).hexdigest(),
                "size": len(encoded),
                "content_b64": base64.b64encode(encoded).decode("ascii"),
            }
        except Exception as exc:
            out[repository_key] = {
                "exists": False,
                "repository_id": str(repository.get("borg_repository_id") or "").strip().lower(),
                "error": type(exc).__name__,
            }
    return out


def _normalize_job_key(base: str) -> str:
    value = str(base or "").strip()
    return value if value and all(ch.isalnum() or ch in "_-" for ch in value) else ""


def _import_identity(config: dict, raw: dict) -> str:
    from job_identity import metadata_job_id
    return metadata_job_id(raw)


def _resolve_import_key(existing: set[str], desired: str, mode: str) -> Tuple[str | None, str]:
    from job_identity import new_job_id, validate_job_id
    key = _normalize_job_key(desired)
    if not key:
        return None, "invalid"
    validate_job_id(key)
    if mode == "rename":
        return new_job_id(), "renamed"
    if key not in existing:
        return key, "new"
    if mode == "skip":
        return None, "skipped_exists"
    if mode == "overwrite":
        return key, "overwrite"
    return None, "skipped_exists"


def _canonical_import_jobs(jobs: list, selected: set[str] | None = None) -> list:
    """Read supported jobs without converting old configuration packages."""
    _validate_jobs_bundle({"format": "bbui-job-bundle-v4", "jobs": jobs})
    return [dict(job) for job in jobs]


def _passphrase_content(entry: object) -> bytes:
    """Decode one encrypted job credential record, treating invalid or empty data as unusable."""
    if not isinstance(entry, dict):
        return b""
    try:
        return base64.b64decode(entry.get("content_b64", ""), validate=True)
    except (TypeError, ValueError):
        return b""


def _passphrase_preview(config: dict, key: str, repository: dict, local: dict | None,
                        meta: dict, files: dict | None) -> dict:
    """Keep package evidence distinct from the local destination and file state.

    Compare managed files with the actual encrypted payload when available.
    Older managed names are eligible only via the local inventory. Paths
    outside the managed naming scheme receive metadata checks only.
    """
    info = {"status": "unknown", "bundle": meta, "local": None, "target_path": ""}
    if not key:
        return info
    reference = ""
    if files is not None:
        content = _passphrase_content(files.get(key))
        info["package"] = "included" if content else "invalid" if key in files else "omitted"
        info["repository_exists"] = local is not None
        reference = str((local if local is not None else repository).get("passphrase_ref") or "").strip()
        if not reference:
            info["status"] = "unconfigured"
            return info
        expected = hashlib.sha256(content).hexdigest() if content else ""
    elif meta:
        expected = meta.get("sha256")
    else:
        return info
    target = _import_secret_path(config, key, "passphrase")
    if files is not None and local is not None and str(target) != reference:
        info.update(custom_path=True, target_path=reference, status=_configured_file_status(reference))
        # Older installations used the job key as the filename. Only compare a
        # managed local file. The import write target remains repository-based.
        candidate = Path(reference)
        if (info["status"] != "exists" or not expected or candidate.parent != target.parent
                or not re.fullmatch(r"\.borg-passphrase-[a-zA-Z0-9_-]+", candidate.name)):
            return info
        try:
            current = _read_import_secret(candidate)
        except (OSError, ImportSecretTargetError):
            return info
        if current is None:
            info["status"] = "missing"
        else:
            info["status"] = "present_match" if hashlib.sha256(current).hexdigest() == expected else "present_mismatch"
        return info
    info["target_path"] = str(target)
    current = _read_import_secret(target)
    if current is None:
        info["status"] = "missing"
    else:
        digest = hashlib.sha256(current).hexdigest()
        info["local"] = {"path": str(target), "sha256": digest, "size": len(current)}
        info["status"] = "present"
        if expected:
            info["status"] = "present_match" if expected == digest else "present_mismatch"
    return info


def _job_preview_rows(config: dict, bundle: dict, passphrase_files: dict | None = None) -> list[dict]:
    """Build job rows using one credential check per referenced repository."""
    from repositories_api import read_repository_store

    local_repositories = {}
    if passphrase_files is not None:
        local_repositories = {row["repository_key"]: row for row in read_repository_store(config)["repositories"]}
    checks = {}
    jobs = bundle.get("jobs") if isinstance(bundle.get("jobs"), list) else []
    schedules = bundle.get("schedules") if isinstance(bundle.get("schedules"), dict) else {}
    pp_meta = bundle.get("passphrase_meta") if isinstance(bundle.get("passphrase_meta"), dict) else {}
    repositories = bundle.get("repositories") if isinstance(bundle.get("repositories"), list) else []
    storages = bundle.get("storages") if isinstance(bundle.get("storages"), list) else []
    repo_by_key = {
        str(row.get("repository_key") or "").strip(): row
        for row in repositories
        if isinstance(row, dict)
    }
    storage_by_key = {
        str(row.get("storage_key") or "").strip(): row
        for row in storages
        if isinstance(row, dict)
    }
    jobs_dir = _jobs_dir(config)
    existing = {p.stem for p in jobs_dir.glob("*.json")}
    rows: list[dict] = []
    for raw in jobs:
        if not isinstance(raw, dict):
            continue
        src_key = str(raw.get("job_key") or "").strip()
        key_norm = _import_identity(config, raw) if _normalize_job_key(src_key) else ""
        conflict = "new"
        if not key_norm:
            conflict = "invalid"
        elif key_norm in existing:
            conflict = "exists"
        schedule = schedules.get(src_key, {})
        feats = raw.get("features") if isinstance(raw.get("features"), dict) else {}
        repository_key = str(raw.get("repository_key") or "").strip()
        repository = repo_by_key.get(repository_key) or {}
        repo_path = str(repository.get("path_display") or repository.get("path_raw") or repository.get("repo_path") or "").strip()
        if not repo_path:
            relative_path = str(repository.get("relative_path") or "").strip()
            storage_key = str(repository.get("storage_key") or "").strip()
            storage = storage_by_key.get(storage_key) or {}
            base_path = str(storage.get("base_path") or storage.get("path") or "").strip()
            if base_path and relative_path:
                repo_path = f"{base_path.rstrip('/')}/{relative_path.lstrip('/')}"
            else:
                repo_path = relative_path
        pp = pp_meta.get(repository_key) if isinstance(pp_meta.get(repository_key), dict) else {}
        if repository_key not in checks:
            checks[repository_key] = _passphrase_preview(
                config, repository_key, repository, local_repositories.get(repository_key), pp, passphrase_files,
            )
        rows.append({
            "job_key": src_key,
            "name": str(raw.get("name") or src_key),
            "archive_prefix": str(raw.get("archive_prefix") or ""),
            "location": str(raw.get("location") or ""),
            "repository_key": repository_key,
            "repository": {
                "repository_key": repository_key,
                "display_name": str(repository.get("display_name") or repository.get("repository_name") or repository_key),
                "repository_name": str(repository.get("repository_name") or ""),
                "path": repo_path,
                "repository_id": str(repository.get("borg_repository_id") or repository.get("borg_key_repository_id") or "").strip().lower(),
            },
            "features": {"docker": bool(feats.get("docker")), "vm": bool(feats.get("vm"))},
            "schedule": schedule if isinstance(schedule, dict) else {},
            "conflict": conflict,
            "suggested_mode": "overwrite" if conflict == "exists" else "skip",
            "passphrase": checks[repository_key],
        })
    return sorted(rows, key=lambda row: row["name"].casefold())


def preview_jobs_bundle(config: dict, bundle: dict, *, passphrase_files: dict | None = None) -> dict:
    """Validate a bundle and report its job/settings import preview.

    Complete group names and membership are included in the preview.
    Only the encrypted preview supplies passphrase_files to verify package contents.
    Invalid or unsupported bundles raise ConfigurationExportError.
    """
    _validate_jobs_bundle(bundle)
    normalized_bundle = dict(bundle)
    normalized_bundle["jobs"] = _canonical_import_jobs(
        bundle.get("jobs") if isinstance(bundle.get("jobs"), list) else []
    )
    rows = _job_preview_rows(config, normalized_bundle, passphrase_files)
    settings_preview = _preview_settings_payload(config, bundle.get("settings_payload"))
    return {
        "format": bundle.get("format"),
        "job_count": len(rows),
        "job_groups": [{"id": g["id"], "name": g["name"], "jobs": g["jobs"]} for g in bundle.get("job_groups", [])],
        "jobs": rows,
        "settings_preview": settings_preview,
    }


def _backup_settings_snapshot(config: dict, reason: str = "Settings-Import") -> str | None:
    from storage_objects_api import storages_file
    source = storages_file(config)
    if not source.exists():
        return None
    bdir = source.parent / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = bdir / f"storages.json.{ts}.bak"
    dst.write_bytes(source.read_bytes())
    os.chmod(dst, 0o600)
    meta = {
        "reason": reason,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": str(source),
    }
    (bdir / f"{dst.name}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(dst)


def _normalize_profiles_by_key(rows: list[dict], kind: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        key = str(row.get("key") or "").strip().lower()
        if not key:
            continue
        out[key] = dict(row)
    return out


def _preview_settings_payload(config: dict, incoming_payload: dict | None) -> dict:
    current = _canonical_profile_payload(config)
    incoming = incoming_payload if isinstance(incoming_payload, dict) else {}
    cur_usb = _normalize_profiles_by_key(current.get("usb_profiles") if isinstance(current.get("usb_profiles"), list) else [], "usb")
    cur_smb = _normalize_profiles_by_key(current.get("smb_profiles") if isinstance(current.get("smb_profiles"), list) else [], "smb")
    cur_storage = _normalize_profiles_by_key(current.get("storage_profiles") if isinstance(current.get("storage_profiles"), list) else [], "storage")
    in_usb = _normalize_profiles_by_key(incoming.get("usb_profiles") if isinstance(incoming.get("usb_profiles"), list) else [], "usb")
    in_smb = _normalize_profiles_by_key(incoming.get("smb_profiles") if isinstance(incoming.get("smb_profiles"), list) else [], "smb")
    in_storage = _normalize_profiles_by_key(incoming.get("storage_profiles") if isinstance(incoming.get("storage_profiles"), list) else [], "storage")
    smb_refs = get_smb_profile_job_refs(config)

    def classify(current_rows: dict[str, dict], incoming_rows: dict[str, dict], with_refs: bool = False) -> list[dict]:
        rows: list[dict] = []
        for key in sorted(incoming_rows.keys()):
            inc = incoming_rows[key]
            cur = current_rows.get(key)
            if cur is None:
                status = "new"
            elif cur == inc:
                status = "unchanged"
            else:
                status = "conflict"
            item = {
                "key": key,
                "name": str(inc.get("name") or key),
                "status": status,
            }
            if with_refs:
                refs = smb_refs.get(key, [])
                item["jobs_count"] = len(refs)
                item["job_refs"] = refs[:10]
            rows.append(item)
        return rows

    usb_rows = classify(cur_usb, in_usb, with_refs=False)
    smb_rows = classify(cur_smb, in_smb, with_refs=True)
    storage_rows = classify(cur_storage, in_storage, with_refs=False)
    return {
        "present": bool(incoming_rows_count := (len(in_usb) + len(in_smb) + len(in_storage))),
        "profiles_total": incoming_rows_count,
        "usb": usb_rows,
        "smb": smb_rows,
        "storage": storage_rows,
    }


def _apply_settings_payload(
    config: dict,
    incoming_payload: dict | None,
    settings_mode: str,
    per_profile_mode: dict | None,
) -> tuple[bool, dict, str | None]:
    if settings_mode == "ignore":
        return False, {"mode": "ignore", "applied": 0, "conflicts": 0}, None
    if not isinstance(incoming_payload, dict):
        return False, {"mode": settings_mode, "applied": 0, "conflicts": 0}, None

    incoming_payload = dict(incoming_payload)
    for scope in ("smb", "storage"):
        field = f"{scope}_profiles"
        rows = incoming_payload.get(field, [])
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ConfigurationExportError()
        incoming_payload[field] = [_local_profile(config, scope, row) for row in rows]
    current = _canonical_profile_payload(config)
    per_mode = per_profile_mode if isinstance(per_profile_mode, dict) else {}
    in_usb = _normalize_profiles_by_key(incoming_payload.get("usb_profiles") if isinstance(incoming_payload.get("usb_profiles"), list) else [], "usb")
    in_smb = _normalize_profiles_by_key(incoming_payload.get("smb_profiles") if isinstance(incoming_payload.get("smb_profiles"), list) else [], "smb")
    in_storage = _normalize_profiles_by_key(incoming_payload.get("storage_profiles") if isinstance(incoming_payload.get("storage_profiles"), list) else [], "storage")
    cur_usb = _normalize_profiles_by_key(current.get("usb_profiles") if isinstance(current.get("usb_profiles"), list) else [], "usb")
    cur_smb = _normalize_profiles_by_key(current.get("smb_profiles") if isinstance(current.get("smb_profiles"), list) else [], "smb")
    cur_storage = _normalize_profiles_by_key(current.get("storage_profiles") if isinstance(current.get("storage_profiles"), list) else [], "storage")

    if settings_mode == "replace":
        backup_path = _backup_settings_snapshot(config, reason="Settings-Import replace")
        replace_payload = {
            **incoming_payload,
            "local_profiles": incoming_payload.get("local_profiles")
            if isinstance(incoming_payload.get("local_profiles"), list)
            else current.get("local_profiles", []),
        }
        _write_canonical_profile_payload(config, replace_payload)
        return True, {"mode": "replace", "applied": len(in_usb) + len(in_smb) + len(in_storage), "conflicts": 0}, backup_path

    # merge
    renamed_profiles = {}
    applied = 0
    conflicts = 0

    def merge_rows(current_rows: dict[str, dict], incoming_rows: dict[str, dict], scope: str) -> dict[str, dict]:
        nonlocal applied, conflicts
        out = dict(current_rows)
        for key, row in incoming_rows.items():
            cur = out.get(key)
            if cur is None:
                out[key] = row
                applied += 1
                continue
            if cur == row:
                continue
            conflicts += 1
            action = str(per_mode.get(f"{scope}:{key}", "skip")).strip().lower()
            if action not in {"skip", "overwrite", "rename"}:
                action = "skip"
            if action == "overwrite":
                out[key] = row
                applied += 1
                continue
            if action == "rename":
                idx = 2
                new_key = f"{key}_{idx}"
                while new_key in out:
                    idx += 1
                    new_key = f"{key}_{idx}"
                renamed = dict(row)
                renamed["key"] = new_key
                renamed_profiles[f"{scope}:{key}"] = new_key
                renamed.pop("storage_key", None)
                out[new_key] = _local_profile(config, scope, renamed)
                applied += 1
                continue
            # skip
        return out

    next_usb = merge_rows(cur_usb, in_usb, "usb")
    next_smb = merge_rows(cur_smb, in_smb, "smb")
    next_storage = merge_rows(cur_storage, in_storage, "storage")
    next_payload = {
        "schema_version": current.get("schema_version", incoming_payload.get("schema_version", 1)),
        "local_profiles": current.get("local_profiles", []),
        "usb_profiles": list(next_usb.values()),
        "smb_profiles": list(next_smb.values()),
        "storage_profiles": list(next_storage.values()),
    }
    if next_payload != current:
        backup_path = _backup_settings_snapshot(config, reason="Settings-Import merge")
        _write_canonical_profile_payload(config, next_payload)
        report = {"mode": "merge", "applied": applied, "conflicts": conflicts}
        if renamed_profiles:
            report["renamed"] = renamed_profiles
        return True, report, backup_path
    return False, {"mode": "merge", "applied": applied, "conflicts": conflicts}, None


def _apply_repository_inventory(config: dict, bundle: dict, jobs: list[dict], dry_run: bool) -> dict:
    from repositories_api import read_repository_store, write_repository_store
    from storage_objects_api import read_storage_store, write_storage_store

    incoming_repositories = [row for row in (bundle.get("repositories") or []) if isinstance(row, dict)]
    incoming_storages = [row for row in (bundle.get("storages") or []) if isinstance(row, dict)]
    referenced_repository_keys = {
        str(job.get("repository_key") or "").strip() for job in jobs if isinstance(job, dict)
    }
    referenced_repository_keys.discard("")
    incoming_repositories = [
        row for row in incoming_repositories
        if str(row.get("repository_key") or "").strip() in referenced_repository_keys
    ]
    referenced_storage_keys = {
        str(row.get("storage_key") or "").strip() for row in incoming_repositories
    }
    incoming_storages = [
        row for row in incoming_storages
        if str(row.get("storage_key") or "").strip() in referenced_storage_keys
    ]

    current_repositories = read_repository_store(config).get("repositories", [])
    current_storages = read_storage_store(config).get("storages", [])
    repositories_by_key = {str(row.get("repository_key") or "").strip(): row for row in current_repositories}
    storages_by_key = {str(row.get("storage_key") or "").strip(): row for row in current_storages}

    for storage in incoming_storages:
        key = str(storage.get("storage_key") or "").strip()
        if not key:
            raise ValueError("Imported storage target has no key")
        existing = storages_by_key.get(key)
        if existing and str(existing.get("identity") or "") != str(storage.get("identity") or ""):
            raise ValueError(f"Storage key conflict: {key}")
        storages_by_key.setdefault(key, storage)

    for repository in incoming_repositories:
        repository = dict(repository)
        # A keyfile path belongs to the source host. Secure imports restore the
        # key into this host's canonical BORG_KEYS_DIR after inventory import.
        repository.pop("keyfile_ref", None)
        key = str(repository.get("repository_key") or "").strip()
        if not key:
            raise ValueError("Imported repository has no key")
        storage_key = str(repository.get("storage_key") or "").strip()
        if storage_key not in storages_by_key:
            raise ValueError(f"Imported repository references an unknown storage target: {storage_key}")
        existing = repositories_by_key.get(key)
        incoming_identity = (
            storage_key,
            str(repository.get("relative_path") or "").rstrip("/"),
        )
        existing_identity = (
            str((existing or {}).get("storage_key") or ""),
            str((existing or {}).get("relative_path") or "").rstrip("/"),
        )
        if existing and existing_identity != incoming_identity:
            raise ValueError(f"Repository key conflict: {key}")
        if not existing and repository.get("passphrase_ref"):
            repository["passphrase_ref"] = str(_import_secret_path(config, key, "passphrase"))
        repositories_by_key.setdefault(key, repository)

    missing = sorted(key for key in referenced_repository_keys if key not in repositories_by_key)
    if missing:
        raise ValueError(f"Imported jobs reference missing repositories: {', '.join(missing)}")

    if not dry_run and jobs:
        write_storage_store(config, {"storages": list(storages_by_key.values())})
        write_repository_store(config, {"repositories": list(repositories_by_key.values())})
    return {
        "repositories": len(incoming_repositories),
        "storages": len(incoming_storages),
    }


def _import_jobs_bundle_locked(
    config: dict,
    bundle: dict,
    mode: str = "skip",
    dry_run: bool = True,
    selected_jobs: list[str] | None = None,
    per_job_mode: dict | None = None,
    settings_mode: str = "merge",
    per_profile_mode: dict | None = None,
) -> dict:
    if mode not in {"skip", "overwrite", "rename"}:
        raise ValueError("Invalid import mode")
    _validate_jobs_bundle(bundle)
    if settings_mode not in {"ignore", "merge", "replace"}:
        raise ValueError("Invalid settings import mode")

    jobs = bundle.get("jobs")
    schedules = bundle.get("schedules") if isinstance(bundle.get("schedules"), dict) else {}
    if not isinstance(jobs, list):
        raise ValueError("Bundle does not contain a job list")

    selected_set = set(str(x).strip() for x in (selected_jobs or []) if str(x).strip())
    jobs = _canonical_import_jobs(jobs, selected_set or None)

    jobs_dir = _jobs_dir(config)
    existing_files = {p.stem for p in jobs_dir.glob("*.json")}
    existing = set(existing_files)
    report: List[dict] = []
    applied_jobs: List[Tuple[str, dict]] = []
    schedule_updates: Dict[str, dict] = {}
    current_jobs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in jobs_dir.glob("*.json")}
    source_keys = [str(row.get("job_key") or "").strip() for row in jobs
                   if not selected_set or str(row.get("job_key") or "").strip() in selected_set]
    if len(set(source_keys)) != len(source_keys):
        raise ValueError("Duplicate job identity in import bundle")

    selected = selected_set
    per_mode = per_job_mode if isinstance(per_job_mode, dict) else {}

    for raw in jobs:
        if not isinstance(raw, dict):
            continue
        src_key = str(raw.get("job_key") or "").strip()
        if selected and src_key not in selected:
            report.append({"job_key": src_key, "status": "skipped_unselected"})
            continue
        mode_job = str(per_mode.get(src_key, mode)).strip().lower()
        if mode_job not in {"skip", "overwrite", "rename"}:
            mode_job = mode
        if not _normalize_job_key(src_key):
            raise ValueError("Invalid source job identity in import bundle")
        final_key, action = _resolve_import_key(existing, _import_identity(config, raw), mode_job)
        if not final_key:
            report.append({"job_key": src_key, "status": action})
            continue
        patched = dict(raw)
        patched["job_key"] = final_key
        patched["job_id"] = final_key
        from job_settings import JOB_SETTINGS_SCHEMA
        patched["schema_version"] = JOB_SETTINGS_SCHEMA
        from archive_prefix import job_archive_prefixes
        old = current_jobs.get(final_key)
        patched["cache_subdir"] = old["cache_subdir"] if old else final_key
        patched["check_flag_name"] = old["check_flag_name"] if old else ".last_check"
        patched["archive_prefixes"] = list(dict.fromkeys([
            *job_archive_prefixes(patched), *(job_archive_prefixes(old) if old else []),
        ]))
        applied_jobs.append((final_key, patched))
        existing.add(final_key)
        if src_key in schedules:
            schedule_updates[final_key] = schedules[src_key]
        report.append({"job_key": src_key, "new_job_key": final_key, "status": action, "mode": mode_job})

    inventory_jobs = [job for _, job in applied_jobs]
    inventory_report = _apply_repository_inventory(config, bundle, inventory_jobs, True)
    from archive_prefix import validate_prefix_ownership
    final_jobs = {**current_jobs, **dict(applied_jobs)}
    for _, candidate in applied_jobs:
        validate_prefix_ownership(candidate, final_jobs.values())

    from job_groups import prepare_import, apply_import
    key_map = {r['job_key']: r['new_job_key'] for r in report if r.get('new_job_key')}
    key_map.update({r['job_key']: r['job_key'] for r in report
                    if r.get('status') == 'skipped_exists' and r['job_key'] in current_jobs})
    group_rows, group_report = prepare_import(config, bundle.get('job_groups', []), key_map, mode)
    from database_profiles import stored_profiles, store_path, validate_stored_profile
    db_existing = {p['id']: p for p in stored_profiles(config)}
    db_merged = dict(db_existing)
    for profile in bundle.get('database_profiles', []):
        row = validate_stored_profile(profile)
        if row['id'] in db_existing and db_existing[row['id']] != row:
            raise ConfigurationExportError()
        db_merged[row['id']] = row
    for _, job in applied_jobs:
        if any(identifier not in db_merged for identifier in job.get('database_profile_ids', [])):
            raise ConfigurationExportError()
    settings_applied = False
    settings_report = {"mode": settings_mode, "applied": 0, "conflicts": 0}
    settings_backup = None
    settings_payload = bundle.get("settings_payload")
    if not dry_run:
        # Prefix validation and all identity decisions precede inventory writes.
        inventory_report = _apply_repository_inventory(config, bundle, inventory_jobs, False)
        settings_applied, settings_report, settings_backup = _apply_settings_payload(
            config,
            settings_payload,
            settings_mode=settings_mode,
            per_profile_mode=per_profile_mode,
        )

    if not dry_run:
        from inventory_store import atomic_write_json
        if db_merged != db_existing:
            atomic_write_json(store_path(config), {'schema_version': 1, 'profiles': list(db_merged.values())})
        for key, raw in applied_jobs:
            target = jobs_dir / f"{key}.json"
            from job_exclusions import prepare_file, cleanup_files
            raw["exclude_from"] = prepare_file(raw.get("exclude_from"), jobs_dir, key)
            atomic_write_json(target, raw)
            cleanup_files(jobs_dir, key)
        apply_import(config, group_rows)
        # merge schedules
        merged = get_schedules(config)
        merged.update(schedule_updates)
        write_schedules(config, merged)
        from repositories_api import reconcile_repository_usage
        from jobs_api import invalidate_job_discovery_cache
        reconcile_repository_usage(config)
        invalidate_job_discovery_cache()

    return {
        "dry_run": bool(dry_run),
        "mode": mode,
        "report": report,
        "imported_count": len(applied_jobs),
        "scheduled_count": len(schedule_updates),
        "group_report": group_report,
        "settings_applied": settings_applied,
        "settings_report": settings_report,
        "settings_backup": settings_backup,
        "repository_inventory": inventory_report,
    }


def import_jobs_bundle(
    config: dict, bundle: dict, mode: str = "skip", dry_run: bool = True,
    selected_jobs: list[str] | None = None, per_job_mode: dict | None = None,
    settings_mode: str = "merge", per_profile_mode: dict | None = None,
) -> dict:
    """Import or preview a validated bundle under the inventory lock.

    ``dry_run`` defaults to a preview of the imported objects; the inventory
    directory may still be created. Complete groups are remapped to imported
    or explicitly retained jobs; imported group schedules are installed after
    releasing the inventory lock. Installation failures are returned in
    ``group_schedule_error`` without discarding the imported data.
    Mode and per-item selections are passed
    to the locked importer. Invalid bundles raise ConfigurationExportError.
    """
    _validate_jobs_bundle(bundle)
    from inventory_store import inventory_lock
    with inventory_lock(_jobs_dir(config).parent):
        result = _import_jobs_bundle_locked(config, bundle, mode, dry_run, selected_jobs,
                                            per_job_mode, settings_mode, per_profile_mode)
    if not dry_run and any(g['status'] == 'imported' for g in result['group_report']):
        from schedule_api import apply_all_schedules
        try:
            apply_all_schedules(config)
        except Exception as exc:
            from security_utils import mask_secrets
            result['group_schedule_error'] = mask_secrets(str(exc))
    return result


def _secrets_dir() -> Path:
    p = Path("/boot/config/borg-backup/secrets")
    p.mkdir(parents=True, exist_ok=True)
    return p


def _valid_secret_backup_name(name: str) -> bool:
    value = str(name or "")
    import re
    from database_profiles import NAMED_CREDENTIAL
    if re.fullmatch(r'(?:\.database-[a-f0-9]{32}|' + NAMED_CREDENTIAL + r')\.json', value):
        return True
    if value.startswith((".borg-passphrase-", ".smb-", ".ntfy-")) and "/" not in value:
        return True
    if value.startswith("borg-keys/"):
        leaf = value.removeprefix("borg-keys/")
        return bool(leaf) and "/" not in leaf and leaf not in {".", ".."}
    return False


def _safe_key(value: str) -> str:
    raw = str(value or "").strip().lower()
    out = "".join(ch if (ch.isalnum() or ch in ("-", "_")) else "-" for ch in raw)
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")


def _default_smb_secret_file(profile_key: str) -> Path:
    return _secrets_dir() / f".smb-{_safe_key(profile_key)}.cred"


def _collect_profile_secrets(settings_payload: dict) -> list[dict]:
    secrets: list[dict] = []
    smb_rows = settings_payload.get("smb_profiles") if isinstance(settings_payload.get("smb_profiles"), list) else []
    storage_rows = settings_payload.get("storage_profiles") if isinstance(settings_payload.get("storage_profiles"), list) else []

    for row in smb_rows:
        if not isinstance(row, dict):
            continue
        key = str(row.get("key") or "").strip().lower()
        if not key:
            continue
        p = Path(str(row.get("password_file") or "").strip() or _default_smb_secret_file(key))
        if not p.is_file():
            continue
        raw = p.read_bytes()
        secrets.append({
            "profile_type": "smb",
            "profile_key": key,
            "secret_type": "smb_cred",
            "target_path": str(p),
            "filename": p.name,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "mode": int(p.stat().st_mode & 0o777),
            "content_b64": base64.b64encode(raw).decode("ascii"),
        })

    for row in storage_rows:
        if not isinstance(row, dict):
            continue
        key = str(row.get("key") or "").strip().lower()
        if not key:
            continue
        priv = Path(str(row.get("ssh_key_path") or "").strip())
        if not priv.is_file():
            continue
        priv_raw = priv.read_bytes()
        secrets.append({
            "profile_type": "storage",
            "profile_key": key,
            "secret_type": "ssh_private_key",
            "target_path": str(priv),
            "filename": priv.name,
            "sha256": hashlib.sha256(priv_raw).hexdigest(),
            "mode": int(priv.stat().st_mode & 0o777),
            "content_b64": base64.b64encode(priv_raw).decode("ascii"),
        })
        pub = Path(str(priv) + ".pub")
        if pub.is_file():
            pub_raw = pub.read_bytes()
            secrets.append({
                "profile_type": "storage",
                "profile_key": key,
                "secret_type": "ssh_public_key",
                "target_path": str(pub),
                "filename": pub.name,
                "sha256": hashlib.sha256(pub_raw).hexdigest(),
                "mode": int(pub.stat().st_mode & 0o777),
                "content_b64": base64.b64encode(pub_raw).decode("ascii"),
            })
    return secrets


def _profile_maps(settings_payload: dict) -> tuple[dict[str, dict], dict[str, dict]]:
    smb: dict[str, dict] = {}
    storage: dict[str, dict] = {}
    for row in (settings_payload.get("smb_profiles") or []):
        if not isinstance(row, dict):
            continue
        key = str(row.get("key") or "").strip().lower()
        if key:
            smb[key] = dict(row)
    for row in (settings_payload.get("storage_profiles") or []):
        if not isinstance(row, dict):
            continue
        key = str(row.get("key") or "").strip().lower()
        if key:
            storage[key] = dict(row)
    return smb, storage


class ImportSecretTargetError(ValueError):
    """Report a rejected local credential destination without disclosing paths."""

    api_code = "import_secret_target_invalid"

    def __init__(self):
        super().__init__("Check the profile or repository key and the local secrets directory. Symbolic links are not allowed.")


def _import_secret_path(config: dict, key: str, kind: str) -> Path:
    """Derive a single local filename from an identity, never from an export path."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
        raise ImportSecretTargetError()
    names = {
        "smb_cred": f".smb-{key}.cred",
        "ssh_private_key": f".ssh-{key}",
        "ssh_public_key": f".ssh-{key}.pub",
        "passphrase": f".borg-passphrase-{key}",
    }
    target = resolve_data_root(config) / "secrets" / names[kind]
    if len(target.name) > 255 or target.parent.is_symlink() or target.is_symlink() or (target.exists() and not target.is_file()):
        raise ImportSecretTargetError()
    return target


def _read_import_secret(target: Path) -> bytes | None:
    """Read a managed regular file without following links. Missing files return None."""
    try:
        directory = os.open(target.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open(target.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
            with os.fdopen(fd, "rb") as stream:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise ImportSecretTargetError()
                return stream.read()
        finally:
            os.close(directory)
    except FileNotFoundError:
        return None


def _publish_new_secret(directory: int, staging: str, name: str) -> None:
    """Publish without replacing a concurrent file, including on Linux FAT volumes."""
    import ctypes

    rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if rename is None:
        os.link(staging, name, src_dir_fd=directory, dst_dir_fd=directory)
        return
    # RENAME_NOREPLACE works on Unraid flash drives without hard links.
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    if rename(directory, os.fsencode(staging), directory, os.fsencode(name), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def _write_import_secret(target: Path, content: bytes, *, overwrite: bool = False) -> bool:
    """Atomically publish a protected file relative to a pinned secrets directory.

    Return False if a no-replace import encounters an existing entry. Only the
    explicit profile overwrite mode may replace a file. Propagate I/O errors.
    """
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = os.open(target.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        staging = f".import-{os.urandom(16).hex()}"
        fd = os.open(staging, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            if overwrite:
                os.replace(staging, target.name, src_dir_fd=directory, dst_dir_fd=directory)
            else:
                try:
                    _publish_new_secret(directory, staging, target.name)
                except FileExistsError:
                    return False
            os.fsync(directory)
            return True
        finally:
            try:
                os.unlink(staging, dir_fd=directory)
            except FileNotFoundError:
                pass
    finally:
        os.close(directory)


def _local_profile(config: dict, scope: str, row: dict) -> dict:
    """Bind imported credentials to the local profile identity, including renamed profiles."""
    key = str(row.get("key") or "").strip().lower()
    if scope == "smb":
        return {**row, "password_file": str(_import_secret_path(config, key, "smb_cred"))}
    if scope == "storage" and row.get("ssh_key_path"):
        return {**row, "ssh_key_path": str(_import_secret_path(config, key, "ssh_private_key"))}
    return row


def _profile_target(config: dict, scope: str, key: str, kind: str) -> Path:
    """Validate the profile/file pairing before inspecting local credentials."""
    if (scope, kind) not in {("smb", "smb_cred"), ("storage", "ssh_private_key"), ("storage", "ssh_public_key")}:
        raise ImportSecretTargetError()
    return _import_secret_path(config, key, kind)


def _canonical_json_bytes(value: dict) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _openssl_encrypt_cbc(plaintext: bytes, password: str) -> bytes:
    env = dict(os.environ)
    env["BBUI_SECRET_PASS"] = password
    proc = subprocess.run(
        [
            "openssl",
            "enc",
            "-aes-256-cbc",
            "-pbkdf2",
            "-salt",
            "-iter",
            str(_AUTHENTICATED_EXPORT_ITERATIONS),
            "-md",
            "sha256",
            "-pass",
            "env:BBUI_SECRET_PASS",
        ],
        input=plaintext,
        capture_output=True,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError("Encrypted export could not be created")
    return proc.stdout


def _openssl_decrypt_cbc(ciphertext: bytes, password: str, *, legacy: bool = False) -> bytes:
    env = dict(os.environ)
    env["BBUI_SECRET_PASS"] = password
    command = [
        "openssl",
        "enc",
        "-d",
        "-aes-256-cbc",
        "-pbkdf2",
        "-iter",
        str(_AUTHENTICATED_EXPORT_ITERATIONS),
    ]
    if not legacy:
        command.extend(["-md", "sha256"])
    command.extend(["-pass", "env:BBUI_SECRET_PASS"])
    proc = subprocess.run(
        command,
        input=ciphertext,
        capture_output=True,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        if legacy:
            raise EncryptedExportError(
                "encrypted_export_authentication_failed",
                "Legacy encrypted export could not be decrypted (invalid password or file)",
            )
        raise EncryptedExportError("encrypted_export_invalid", "Encrypted export could not be decrypted")
    return proc.stdout


def _authenticated_export_header(auth_salt: bytes) -> dict:
    return {
        "format": _AUTHENTICATED_EXPORT_FORMAT,
        "version": _AUTHENTICATED_EXPORT_VERSION,
        "cipher": {
            "name": "aes-256-cbc",
            "kdf": "pbkdf2-hmac-sha256",
            "iterations": _AUTHENTICATED_EXPORT_ITERATIONS,
            "salt": "openssl-embedded",
        },
        "authentication": {
            "name": "hmac-sha256",
            "kdf": "pbkdf2-hmac-sha256",
            "iterations": _AUTHENTICATED_EXPORT_ITERATIONS,
            "salt_b64": base64.b64encode(auth_salt).decode("ascii"),
        },
    }


def _derive_export_authentication_key(password: str, auth_salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256",
        str(password or "").encode("utf-8"),
        auth_salt,
        _AUTHENTICATED_EXPORT_ITERATIONS,
        dklen=_AUTHENTICATED_EXPORT_TAG_BYTES,
    )


def _authenticated_export_mac_input(header: dict, ciphertext: bytes) -> bytes:
    return _AUTHENTICATED_EXPORT_MAGIC + _canonical_json_bytes(header) + b"\0" + ciphertext


def _encrypt_authenticated_export(plaintext: bytes, password: str) -> bytes:
    auth_salt = os.urandom(_AUTHENTICATED_EXPORT_SALT_BYTES)
    header = _authenticated_export_header(auth_salt)
    ciphertext = _openssl_encrypt_cbc(_AUTHENTICATED_PLAINTEXT_MAGIC + plaintext, password)
    auth_key = _derive_export_authentication_key(password, auth_salt)
    tag = hmac.new(
        auth_key,
        _authenticated_export_mac_input(header, ciphertext),
        hashlib.sha256,
    ).digest()
    envelope = {
        "protected": header,
        "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
        "tag_b64": base64.b64encode(tag).decode("ascii"),
    }
    return _AUTHENTICATED_EXPORT_MAGIC + _canonical_json_bytes(envelope)


def _validate_authenticated_export_header(header: object) -> bytes:
    if not isinstance(header, dict):
        raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated")
    expected = _authenticated_export_header(b"placeholder")
    authentication = header.get("authentication")
    if not isinstance(authentication, dict):
        raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated")
    salt_b64 = authentication.get("salt_b64")
    comparable = dict(header)
    comparable["authentication"] = dict(authentication)
    comparable["authentication"]["salt_b64"] = expected["authentication"]["salt_b64"]
    if comparable != expected:
        raise EncryptedExportError("encrypted_export_unsupported", "Unsupported encrypted export parameters")
    try:
        auth_salt = base64.b64decode(str(salt_b64 or "").encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError) as exc:
        raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated") from exc
    if len(auth_salt) != _AUTHENTICATED_EXPORT_SALT_BYTES:
        raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated")
    return auth_salt


def _decrypt_encrypted_export(payload: bytes, password: str) -> tuple[bytes, str]:
    if payload.startswith(_AUTHENTICATED_EXPORT_MAGIC):
        try:
            envelope = json.loads(payload[len(_AUTHENTICATED_EXPORT_MAGIC):].decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated") from exc
        if not isinstance(envelope, dict):
            raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated")
        header = envelope.get("protected")
        auth_salt = _validate_authenticated_export_header(header)
        try:
            ciphertext = base64.b64decode(
                str(envelope.get("ciphertext_b64") or "").encode("ascii"),
                validate=True,
            )
            supplied_tag = base64.b64decode(
                str(envelope.get("tag_b64") or "").encode("ascii"),
                validate=True,
            )
        except (binascii.Error, UnicodeEncodeError, ValueError) as exc:
            raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated") from exc
        if not ciphertext.startswith(_LEGACY_OPENSSL_MAGIC) or len(supplied_tag) != _AUTHENTICATED_EXPORT_TAG_BYTES:
            raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated")
        auth_key = _derive_export_authentication_key(password, auth_salt)
        expected_tag = hmac.new(
            auth_key,
            _authenticated_export_mac_input(header, ciphertext),
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(supplied_tag, expected_tag):
            raise EncryptedExportError(
                "encrypted_export_authentication_failed",
                "Encrypted export authentication failed (invalid password or modified file)",
            )
        plaintext = _openssl_decrypt_cbc(ciphertext, password)
        if not plaintext.startswith(_AUTHENTICATED_PLAINTEXT_MAGIC):
            raise EncryptedExportError(
                "encrypted_export_authentication_failed",
                "Encrypted export authentication failed (invalid password or modified file)",
            )
        return plaintext[len(_AUTHENTICATED_PLAINTEXT_MAGIC):], _ENCRYPTION_FORMAT_AUTHENTICATED

    if payload.startswith(_LEGACY_OPENSSL_MAGIC):
        if len(payload) <= len(_LEGACY_OPENSSL_MAGIC):
            raise EncryptedExportError("encrypted_export_invalid", "Legacy encrypted export is invalid or truncated")
        return _openssl_decrypt_cbc(payload, password, legacy=True), _ENCRYPTION_FORMAT_LEGACY

    raise EncryptedExportError("encrypted_export_unsupported", "Unsupported encrypted export format")


def _decode_encrypted_export_payload(payload_b64: str) -> bytes:
    try:
        payload = base64.b64decode(str(payload_b64 or "").encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError, ValueError) as exc:
        raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated") from exc
    if not payload:
        raise EncryptedExportError("encrypted_export_invalid", "Encrypted export is invalid or truncated")
    return payload


def _decode_encrypted_json_payload(plaintext: bytes) -> dict:
    try:
        payload = json.loads(plaintext.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EncryptedExportError("encrypted_export_invalid", "Encrypted export payload is invalid") from exc
    if not isinstance(payload, dict):
        raise EncryptedExportError("encrypted_export_invalid", "Encrypted export payload is invalid")
    return payload


def _encryption_preview_metadata(encryption_format: str) -> dict:
    return {
        "encryption_format": encryption_format,
        "legacy_encryption": encryption_format == _ENCRYPTION_FORMAT_LEGACY,
    }


def export_secrets_backup(password: str) -> dict:
    """Encrypt approved secret files into an authenticated export payload.

    Returns a suggested filename, base64 ciphertext and file count. Passwords
    shorter than eight characters raise ValueError; filesystem/crypto errors
    propagate.
    """
    pw = str(password or "")
    if len(pw) < 8:
        raise ValueError("Password must contain at least 8 characters")
    files = []
    candidates = list(_secrets_dir().glob(".*"))
    candidates.extend(_secrets_dir().glob("database-*.json"))
    candidates.extend(sorted((_secrets_dir() / "borg-keys").glob("*")))
    for p in sorted(candidates):
        if not p.is_file():
            continue
        name = f"borg-keys/{p.name}" if p.parent.name == "borg-keys" else p.name
        if not _valid_secret_backup_name(name):
            continue
        raw = p.read_bytes()
        files.append(
            {
                "name": name,
                "content_b64": base64.b64encode(raw).decode("ascii"),
                "mode": int(p.stat().st_mode & 0o777),
                "mtime": int(p.stat().st_mtime),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    payload = {
        "format": "bbui-secrets-backup-v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": files,
    }
    plaintext = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    encrypted = _encrypt_authenticated_export(plaintext, pw)
    return {
        "filename": f"bbui-secrets-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.enc",
        "payload_b64": base64.b64encode(encrypted).decode("ascii"),
        "count": len(files),
    }


def preview_secrets_backup(password: str, payload_b64: str) -> dict:
    """Decrypt a secrets export and compare its entries with local files.

    Returns per-file match status without installing secrets. Invalid format
    or encrypted payload raises an error from the validation/decryption path.
    """
    enc = _decode_encrypted_export_payload(payload_b64)
    plaintext, encryption_format = _decrypt_encrypted_export(enc, str(password or ""))
    payload = _decode_encrypted_json_payload(plaintext)
    if payload.get("format") != "bbui-secrets-backup-v1":
        raise ValueError("Invalid secrets backup format")
    files = payload.get("files") or []
    if not isinstance(files, list):
        raise ValueError("Invalid secrets file list")
    rows = []
    td = _secrets_dir()
    for item in files:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        if not _valid_secret_backup_name(name):
            continue
        target = td / name
        local_hash = None
        status = "missing"
        if target.exists() and target.is_file():
            lb = target.read_bytes()
            local_hash = hashlib.sha256(lb).hexdigest()
            src_hash = str(item.get("sha256") or "")
            if src_hash:
                status = "present_match" if src_hash == local_hash else "present_mismatch"
            else:
                status = "present"
        rows.append({"name": name, "status": status, "source_sha256": str(item.get("sha256") or ""), "local_sha256": local_hash})
    return {
        "format": payload.get("format"),
        "count": len(rows),
        "files": rows,
        **_encryption_preview_metadata(encryption_format),
    }


def import_secrets_backup(
    password: str,
    payload_b64: str,
    mode: str = "skip",
    selected_names: list[str] | None = None,
) -> dict:
    if mode not in {"skip", "overwrite", "rename"}:
        raise ValueError("Invalid import mode")
    enc = _decode_encrypted_export_payload(payload_b64)
    plaintext, encryption_format = _decrypt_encrypted_export(enc, str(password or ""))
    payload = _decode_encrypted_json_payload(plaintext)
    if payload.get("format") != "bbui-secrets-backup-v1":
        raise ValueError("Invalid secrets backup format")
    files = payload.get("files") or []
    if not isinstance(files, list):
        raise ValueError("Invalid secrets file list")

    target_dir = _secrets_dir()
    written = 0
    report = []
    selected = set(str(x).strip() for x in (selected_names or []) if str(x).strip())
    for item in files:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        if selected and name not in selected:
            report.append({"name": name, "status": "skipped_unselected"})
            continue
        if not _valid_secret_backup_name(name):
            report.append({"name": name, "status": "invalid_name"})
            continue
        target = target_dir / name
        if target.exists():
            if mode == "skip":
                report.append({"name": name, "status": "skipped_exists"})
                continue
            if mode == "rename":
                idx = 2
                base = name
                while (target_dir / f"{base}.{idx}").exists():
                    idx += 1
                target = target_dir / f"{base}.{idx}"
        content = base64.b64decode(str(item.get("content_b64") or "").encode("ascii"), validate=False)
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if target.parent.name == "borg-keys":
            os.chmod(target.parent, 0o700)
        target.write_bytes(content)
        os.chmod(target, 0o600)
        written += 1
        report.append({"name": name, "written_as": target.name, "status": "written"})
    return {
        "restored_count": written,
        "report": report,
        **_encryption_preview_metadata(encryption_format),
    }


def export_jobs_bundle_encrypted(config: dict, password: str, selected_keys: list[str] | None = None) -> dict:
    pw = str(password or "")
    if len(pw) < 8:
        raise ValueError("Password must contain at least 8 characters")
    plain = export_jobs_bundle(config, selected_keys=selected_keys)
    bundle = plain.get("bundle") if isinstance(plain.get("bundle"), dict) else {}
    # Secure jobs bundle intentionally excludes settings payload:
    # this artifact is for jobs + job passphrases only.
    bundle = dict(bundle)
    bundle.pop("settings_payload", None)
    passphrase_files = _collect_job_passphrase_files(bundle)
    key_files = _collect_job_key_files(config, bundle, include_content=True)
    payload = {
        "format": "bbui-job-bundle-secure-v3",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "bundle": bundle,
        "passphrase_files": passphrase_files,
        "key_files": key_files,
    }
    encrypted = _encrypt_authenticated_export(json.dumps(payload, ensure_ascii=False).encode("utf-8"), pw)
    return {
        "filename": f"bbui-jobs-passphrases-{datetime.now().strftime('%Y%m%d-%H%M%S')}.jobs.enc",
        "payload_b64": base64.b64encode(encrypted).decode("ascii"),
        "job_count": int(plain.get("job_count") or 0),
        "passphrase_count": len(passphrase_files),
        "keyfile_count": sum(1 for row in key_files.values() if row.get("exists")),
        "borg_key_export_count": 0,
        "borg_key_export_failed_count": 0,
    }


def preview_jobs_bundle_encrypted(config: dict, password: str, payload_b64: str) -> dict:
    enc = _decode_encrypted_export_payload(payload_b64)
    plaintext, encryption_format = _decrypt_encrypted_export(enc, str(password or ""))
    payload = _decode_encrypted_json_payload(plaintext)
    if payload.get("format") != "bbui-job-bundle-secure-v3":
        raise ConfigurationExportError()
    bundle = payload.get("bundle")
    bundle = dict(bundle) if isinstance(bundle, dict) else {}
    bundle.pop("settings_payload", None)
    files = payload.get("passphrase_files") if isinstance(payload.get("passphrase_files"), dict) else {}
    out = preview_jobs_bundle(config, bundle, passphrase_files=files)
    out["secure_format"] = payload.get("format")
    out["passphrase_count"] = len({
        row["repository_key"] for row in out["jobs"] if row["passphrase"].get("package") == "included"
    })
    out["keyfile_count"] = len(payload.get("key_files") or {})
    borg_key_exports = payload.get("borg_key_exports") if isinstance(payload.get("borg_key_exports"), dict) else {}
    out["borg_key_export_count"] = sum(1 for row in borg_key_exports.values() if isinstance(row, dict) and row.get("exists"))
    out["borg_key_export_failed_count"] = sum(1 for row in borg_key_exports.values() if isinstance(row, dict) and not row.get("exists"))
    out.update(_encryption_preview_metadata(encryption_format))
    return out


def export_repository_keys_backup(config: dict, password: str) -> dict:
    from repositories_api import read_repository_store

    pw = str(password or "")
    if len(pw) < 8:
        raise ValueError("Password must contain at least 8 characters")
    repositories = read_repository_store(config).get("repositories", [])
    bundle = {"repositories": repositories if isinstance(repositories, list) else []}
    key_exports = _collect_repository_key_exports(config, bundle)
    manifest = []
    for repository in bundle["repositories"]:
        if not isinstance(repository, dict) or not _repository_needs_borg_key_export(repository):
            continue
        repository_key = str(repository.get("repository_key") or "").strip()
        row = key_exports.get(repository_key) if repository_key else None
        manifest.append({
            "repository_key": repository_key,
            "display_name": str(repository.get("display_name") or repository.get("repository_name") or repository_key),
            "path": str(repository.get("path_display") or repository.get("path_raw") or repository.get("repo_path") or repository.get("relative_path") or ""),
            "repository_id": str((row or {}).get("repository_id") or repository.get("borg_repository_id") or repository.get("borg_key_repository_id") or "").strip().lower(),
            "exists": bool((row or {}).get("exists")),
            "sha256": str((row or {}).get("sha256") or ""),
            "size": int((row or {}).get("size") or 0),
            "error": str((row or {}).get("error") or ""),
        })
    payload = {
        "format": "bbui-repository-keys-v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "manifest": manifest,
        "key_exports": key_exports,
    }
    encrypted = _encrypt_authenticated_export(json.dumps(payload, ensure_ascii=False).encode("utf-8"), pw)
    ok_count = sum(1 for row in key_exports.values() if isinstance(row, dict) and row.get("exists"))
    failed_count = sum(1 for row in key_exports.values() if isinstance(row, dict) and not row.get("exists"))
    return {
        "filename": f"bbui-repository-keys-{datetime.now().strftime('%Y%m%d-%H%M%S')}.keys.enc",
        "payload_b64": base64.b64encode(encrypted).decode("ascii"),
        "repository_key_count": ok_count,
        "failed_count": failed_count,
    }


def _decrypt_repository_keys_backup(password: str, payload_b64: str) -> tuple[dict, dict]:
    enc = _decode_encrypted_export_payload(payload_b64)
    plaintext, encryption_format = _decrypt_encrypted_export(enc, str(password or ""))
    payload = _decode_encrypted_json_payload(plaintext)
    if payload.get("format") != "bbui-repository-keys-v1":
        raise ValueError("Invalid repository key backup format")
    return payload, _encryption_preview_metadata(encryption_format)


def _repository_key_backup_match(config: dict, repository_key: str, payload: dict) -> tuple[dict, dict | None]:
    from repositories_api import read_repository_store

    key = str(repository_key or "").strip()
    repository = next(
        (
            row for row in read_repository_store(config).get("repositories", [])
            if str(row.get("repository_key") or "").strip() == key
        ),
        None,
    )
    if not repository:
        raise ValueError("Repository not found")
    expected_id = str(repository.get("borg_repository_id") or repository.get("borg_key_repository_id") or "").strip().lower()
    if not expected_id:
        raise ValueError("Repository ID is unknown. Refresh repository information before importing a Borg key.")
    key_exports = payload.get("key_exports") if isinstance(payload.get("key_exports"), dict) else {}
    matching = None
    for row in key_exports.values():
        if not isinstance(row, dict) or not row.get("exists"):
            continue
        if str(row.get("repository_id") or "").strip().lower() == expected_id:
            matching = row
            break
    return repository, matching


def preview_repository_keys_backup_for_repository(
    config: dict,
    repository_key: str,
    password: str,
    payload_b64: str,
) -> dict:
    payload, meta = _decrypt_repository_keys_backup(password, payload_b64)
    repository, matching = _repository_key_backup_match(config, repository_key, payload)
    repository_id = str(repository.get("borg_repository_id") or repository.get("borg_key_repository_id") or "").strip().lower()
    return {
        "format": payload.get("format"),
        "repository_key": str(repository.get("repository_key") or ""),
        "repository_name": str(repository.get("display_name") or repository.get("repository_name") or repository_key),
        "repository_path": str(repository.get("path_display") or repository.get("path_raw") or repository.get("repo_path") or repository.get("relative_path") or ""),
        "repository_id": repository_id,
        "matching_key": {
            "exists": bool(matching),
            "repository_id": str((matching or {}).get("repository_id") or "").strip().lower(),
            "sha256": str((matching or {}).get("sha256") or ""),
            "size": int((matching or {}).get("size") or 0),
        },
        "key_count": sum(1 for row in (payload.get("key_exports") or {}).values() if isinstance(row, dict) and row.get("exists")),
        **meta,
    }


def import_repository_keys_backup_for_repository(
    config: dict,
    repository_key: str,
    password: str,
    payload_b64: str,
) -> dict:
    from repositories_api import import_repository_key

    payload, meta = _decrypt_repository_keys_backup(password, payload_b64)
    repository, matching = _repository_key_backup_match(config, repository_key, payload)
    if not matching:
        raise ValueError("No matching Borg key for this repository ID was found in the key backup.")
    try:
        content = base64.b64decode(str(matching.get("content_b64") or "").encode("ascii"), validate=False)
    except Exception as exc:
        raise ValueError("Matching Borg key entry is invalid") from exc
    if not content or len(content) > 1024 * 1024:
        raise ValueError("Matching Borg key entry is empty or too large")
    result = import_repository_key(
        config,
        str(repository.get("repository_key") or repository_key),
        content.decode("utf-8", "replace"),
    )
    return {
        **result,
        **meta,
        "repository_id": str(repository.get("borg_repository_id") or repository.get("borg_key_repository_id") or "").strip().lower(),
        "matched_repository_id": str(matching.get("repository_id") or "").strip().lower(),
    }


def import_jobs_bundle_encrypted(
    config: dict,
    password: str,
    payload_b64: str,
    mode: str = "skip",
    dry_run: bool = True,
    selected_jobs: list[str] | None = None,
    per_job_mode: dict | None = None,
    settings_mode: str = "merge",
    per_profile_mode: dict | None = None,
    import_jobs: bool = True,
    import_passphrases: bool = True,
    import_borg_keys: bool = False,
) -> dict:
    """Import selected jobs and associated credentials, preserving local passphrases.

    A dry run skips credentials. The result lists repository keys with conflicts
    in passphrase_conflicts. Credentials-only mode honors the source job selection.
    """
    enc = _decode_encrypted_export_payload(payload_b64)
    plaintext, encryption_format = _decrypt_encrypted_export(enc, str(password or ""))
    payload = _decode_encrypted_json_payload(plaintext)
    if payload.get("format") != "bbui-job-bundle-secure-v3":
        raise ConfigurationExportError()
    bundle = payload.get("bundle")
    _validate_jobs_bundle(bundle)
    passphrase_files = payload.get("passphrase_files") if isinstance(payload.get("passphrase_files"), dict) else {}
    key_files = payload.get("key_files") if isinstance(payload.get("key_files"), dict) else {}
    borg_key_exports = payload.get("borg_key_exports") if isinstance(payload.get("borg_key_exports"), dict) else {}
    # Secure jobs import intentionally ignores settings payload.
    bundle = dict(bundle)
    bundle.pop("settings_payload", None)
    if import_jobs:
        result = import_jobs_bundle(
            config,
            bundle,
            mode=mode,
            dry_run=dry_run,
            selected_jobs=selected_jobs,
            per_job_mode=per_job_mode,
            settings_mode="ignore",
            per_profile_mode=per_profile_mode,
        )
    else:
        result = {
            "dry_run": bool(dry_run),
            "mode": mode,
            "report": [],
            "imported_count": 0,
            "scheduled_count": 0,
            "settings_applied": False,
            "settings_report": {"mode": "ignore", "applied": 0, "conflicts": 0},
            "settings_backup": None,
        }

    # Only jobs actually applied may supply secrets. A credentials-only restore
    # instead follows the explicit selection, even when it matches no jobs.
    selected = {str(key).strip() for key in selected_jobs or [] if str(key).strip()}
    if import_jobs:
        selected = {row["job_key"] for row in result["report"] if row.get("new_job_key")}
    selected_repository_keys = {
        str(job.get("repository_key") or "").strip() for job in bundle["jobs"]
        if (not import_jobs and not selected) or str(job.get("job_key") or "").strip() in selected
    }
    selected_repository_keys.discard("")
    restored = 0
    conflicts = []
    if not dry_run and import_passphrases and passphrase_files:
        from repositories_api import read_repository_store
        repositories = {
            str(row.get("repository_key") or "").strip(): row
            for row in read_repository_store(config).get("repositories", [])
        }
        for key in sorted(selected_repository_keys.intersection(passphrase_files)):
            repository = repositories.get(key)
            if not repository:
                continue
            target = _import_secret_path(config, key, "passphrase")
            content = _passphrase_content(passphrase_files[key])
            if not content or str(target) != repository.get("passphrase_ref"):
                conflicts.append(key)
                continue
            if _write_import_secret(target, content):
                restored += 1
            elif _read_import_secret(target) != content:
                conflicts.append(key)
    result["restored_passphrases"] = restored
    result["passphrase_conflicts"] = conflicts
    restored_keys = 0
    if not dry_run and import_passphrases and key_files:
        from borg_key_store import ensure_borg_keys_dir, find_key_file, repository_id_from_key_file
        from repositories_api import read_repository_store, write_repository_store

        store = read_repository_store(config)
        repositories = {
            str(row.get("repository_key") or "").strip(): row
            for row in store.get("repositories", [])
        }
        changed = False
        for repository_key, raw_file in key_files.items():
            if repository_key not in selected_repository_keys:
                continue
            key_row = raw_file if isinstance(raw_file, dict) else {}
            repository = repositories.get(str(repository_key or "").strip())
            if not repository or not key_row.get("exists"):
                continue
            expected_id = str(repository.get("borg_repository_id") or key_row.get("repository_id") or "").strip().lower()
            if not expected_id or expected_id != str(key_row.get("repository_id") or "").strip().lower():
                continue
            try:
                content = base64.b64decode(str(key_row.get("content_b64") or "").encode("ascii"), validate=False)
            except Exception:
                continue
            if len(content) > 1024 * 1024:
                continue
            key_dir = ensure_borg_keys_dir(config)
            current = find_key_file(key_dir, expected_id)
            if current is None:
                target = key_dir / f"bbui-{expected_id}"
                if target.exists():
                    continue
                target.write_bytes(content)
                os.chmod(target, 0o600)
                if repository_id_from_key_file(target) != expected_id:
                    target.unlink(missing_ok=True)
                    continue
                current = target
                restored_keys += 1
            elif current.read_bytes() != content:
                continue
            repository["keyfile_ref"] = str(current)
            changed = True
        if changed:
            write_repository_store(config, {"repositories": list(repositories.values())})
    result["restored_keyfiles"] = restored_keys
    restored_borg_key_exports = 0
    skipped_borg_key_exports = 0
    if not dry_run and import_borg_keys and borg_key_exports:
        from repositories_api import import_repository_key

        for repository_key, raw_file in borg_key_exports.items():
            if repository_key not in selected_repository_keys:
                continue
            key_row = raw_file if isinstance(raw_file, dict) else {}
            if not key_row.get("exists"):
                skipped_borg_key_exports += 1
                continue
            try:
                content = base64.b64decode(str(key_row.get("content_b64") or "").encode("ascii"), validate=False)
            except Exception:
                skipped_borg_key_exports += 1
                continue
            if not content or len(content) > 1024 * 1024:
                skipped_borg_key_exports += 1
                continue
            try:
                import_repository_key(config, str(repository_key or ""), content.decode("utf-8", "replace"))
            except Exception:
                skipped_borg_key_exports += 1
                continue
            restored_borg_key_exports += 1
    result["restored_borg_key_exports"] = restored_borg_key_exports
    result["skipped_borg_key_exports"] = skipped_borg_key_exports
    result.update(_encryption_preview_metadata(encryption_format))
    return result


def export_profile_secrets_backup(config: dict, password: str) -> dict:
    pw = str(password or "")
    if len(pw) < 8:
        raise ValueError("Password must contain at least 8 characters")
    settings_payload = _canonical_profile_payload(config)
    entries = _collect_profile_secrets(settings_payload)
    payload = {
        "format": "bbui-profile-secrets-v2",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "settings_payload": {
            "smb_profiles": settings_payload.get("smb_profiles") if isinstance(settings_payload.get("smb_profiles"), list) else [],
            "storage_profiles": settings_payload.get("storage_profiles") if isinstance(settings_payload.get("storage_profiles"), list) else [],
        },
        "manifest": [
            {
                "profile_type": e["profile_type"],
                "profile_key": e["profile_key"],
                "secret_type": e["secret_type"],
                "target_path": e["target_path"],
                "filename": e["filename"],
                "sha256": e["sha256"],
                "mode": e["mode"],
            }
            for e in entries
        ],
        "files": [
            {
                "profile_type": e["profile_type"],
                "profile_key": e["profile_key"],
                "secret_type": e["secret_type"],
                "content_b64": e["content_b64"],
            }
            for e in entries
        ],
    }
    plaintext = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    encrypted = _encrypt_authenticated_export(plaintext, pw)
    return {
        "filename": f"bbui-profile-secrets-{datetime.now().strftime('%Y%m%d-%H%M%S')}.profiles.enc",
        "payload_b64": base64.b64encode(encrypted).decode("ascii"),
        "count": len(entries),
    }


def _profile_file_map(payload: dict) -> dict[str, dict]:
    """Index encrypted file records by the same identity for preview and import."""
    return {
        f"{str(row.get('profile_type') or '').lower()}:{str(row.get('profile_key') or '').lower()}:{row.get('secret_type') or ''}": row
        for row in payload["files"] if isinstance(row, dict)
    }


def _profile_file_bytes(row: dict) -> bytes:
    """Decode file content, returning empty bytes for invalid or empty records."""
    try:
        return base64.b64decode(str(row.get("content_b64") or ""), validate=True)
    except ValueError:
        return b""


def _profile_file_reference(profile: dict, kind: str) -> str:
    """Return the configured local reference, including the public-key suffix."""
    if kind == "smb_cred":
        return str(profile.get("password_file") or "")
    path = str(profile.get("ssh_key_path") or "")
    return path + ".pub" if path and kind == "ssh_public_key" else path


def _configured_file_status(reference: str) -> str:
    """Check metadata for a locally configured credential path. Never open a custom credential."""
    path = Path(reference)
    if not path.is_absolute():
        return "unchecked"
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return "unchecked"
    if stat.S_ISLNK(mode):
        return "link"
    return "exists" if stat.S_ISREG(mode) else "notFile"


def preview_profile_secrets_backup(config: dict, password: str, payload_b64: str) -> dict:
    """Compare encrypted package files with managed targets without writing files.

    Keep manifest entries for API clients. File checks also list omitted files,
    distinguish new profiles from missing files and never open custom paths.
    """
    enc = _decode_encrypted_export_payload(payload_b64)
    plaintext, encryption_format = _decrypt_encrypted_export(enc, str(password or ""))
    payload = _decode_encrypted_json_payload(plaintext)
    _validate_profile_export(payload)
    incoming = payload["settings_payload"]
    smb, storage = _profile_maps(_canonical_profile_payload(config))
    local_profiles = {"smb": smb, "storage": storage}
    source_smb, source_storage = _profile_maps(incoming)
    source_profiles = {"smb": source_smb, "storage": source_storage}
    files = _profile_file_map(payload)
    manifest = {}
    for entry in payload["manifest"]:
        if not isinstance(entry, dict):
            raise ConfigurationExportError()
        identity = (str(entry.get("profile_type") or "").strip().lower(),
                    str(entry.get("profile_key") or "").strip().lower(),
                    str(entry.get("secret_type") or "").strip())
        if identity in manifest:
            raise ConfigurationExportError()
        manifest[identity] = entry

    expected = dict.fromkeys(manifest)
    for scope, profiles in source_profiles.items():
        kinds = ("smb_cred",) if scope == "smb" else ("ssh_private_key", "ssh_public_key")
        for key in profiles:
            for kind in kinds:
                expected.setdefault((scope, key, kind))

    rows, checks = [], []
    for scope, key, kind in expected:
        target = _profile_target(config, scope, key, kind)
        source = source_profiles[scope].get(key)
        local = local_profiles[scope].get(key)
        profile = local if local is not None else _local_profile(config, scope, source or {"key": key})
        reference = _profile_file_reference(profile, kind)
        identity = (scope, key, kind)
        entry = manifest.get(identity)
        file = files.get(":".join(identity))
        content = _profile_file_bytes(file) if entry and file else b""
        package = "included" if content else "invalid" if entry else "omitted"
        local_sha = ""
        custom = bool(reference and local is not None and Path(reference) != target)
        if not reference:
            state = "unconfigured"
        elif custom:
            state = _configured_file_status(reference)
        else:
            current = _read_import_secret(target)
            state = "missing"
            if current is not None:
                local_sha = hashlib.sha256(current).hexdigest()
                state = "exists" if not content else "present_match" if content == current else "present_mismatch"
        base = {"profile_type": scope, "profile_key": key, "secret_type": kind}
        checks.append({
            **base, "profile_name": str(profile.get("name") or key),
            "profile_status": "existing" if local is not None else "new" if source is not None else "unavailable",
            "package": package, "file_status": state, "target_path": reference,
            "custom_path": custom,
            "source_path": str((entry or {}).get("target_path") or _profile_file_reference(source or {}, kind)),
        })
        if entry:
            rows.append({
                **base, "target_path": reference,
                "status": state if local is not None else "profile_missing",
                "source_sha256": hashlib.sha256(content).hexdigest() if content else "",
                "local_sha256": local_sha,
            })
    return {
        "format": payload.get("format"),
        "count": len(rows),
        "entries": rows,
        "file_checks": checks,
        "settings_preview": _preview_settings_payload(config, incoming),
        "profile_options": {"smb": sorted(smb), "storage": sorted(storage)},
        **_encryption_preview_metadata(encryption_format),
    }


def import_profile_secrets_backup(
    config: dict,
    password: str,
    payload_b64: str,
    mode: str = "skip",
    selected_entries: list[str] | None = None,
    profile_map: dict | None = None,
    settings_mode: str = "merge",
    per_profile_mode: dict | None = None,
) -> dict:
    """Restore selected profile files to managed destinations and return per-file outcomes.

    Custom local references are skipped. Explicit overwrite applies to managed
    profile files only. Invalid destinations raise ImportSecretTargetError.
    """
    if mode not in {"skip", "overwrite"}:
        raise ValueError("Invalid import mode (allowed: skip, overwrite)")
    if settings_mode not in {"ignore", "merge", "replace"}:
        raise ValueError("Invalid settings import mode")

    enc = _decode_encrypted_export_payload(payload_b64)
    plaintext, encryption_format = _decrypt_encrypted_export(enc, str(password or ""))
    payload = _decode_encrypted_json_payload(plaintext)
    _validate_profile_export(payload)

    manifest = payload.get("manifest") if isinstance(payload.get("manifest"), list) else []
    incoming_settings_payload = payload["settings_payload"]
    file_map = _profile_file_map(payload)
    map_override = profile_map if isinstance(profile_map, dict) else {}
    selected = set(str(x).strip() for x in (selected_entries or []) if str(x).strip())

    # Validate selected targets before changing the profile inventory.
    for entry in manifest:
        if not isinstance(entry, dict):
            raise ConfigurationExportError()
        scope = str(entry.get("profile_type") or "").strip().lower()
        key = str(entry.get("profile_key") or "").strip().lower()
        kind = str(entry.get("secret_type") or "").strip()
        entry_id = f"{scope}:{key}:{kind}"
        if not selected or entry_id in selected:
            _profile_target(config, scope, str(map_override.get(entry_id) or key).strip().lower(), kind)

    settings_applied, settings_report, settings_backup = _apply_settings_payload(
        config,
        incoming_settings_payload,
        settings_mode=settings_mode,
        per_profile_mode=per_profile_mode if isinstance(per_profile_mode, dict) else None,
    )

    settings_payload = _canonical_profile_payload(config)
    smb_map, storage_map = _profile_maps(settings_payload)
    smb_keys = set(smb_map.keys())
    storage_keys = set(storage_map.keys())
    restored = 0
    report = []
    for m in manifest:
        if not isinstance(m, dict):
            continue
        ptype = str(m.get("profile_type") or "").strip().lower()
        pkey = str(m.get("profile_key") or "").strip().lower()
        stype = str(m.get("secret_type") or "").strip()
        entry_id = f"{ptype}:{pkey}:{stype}"
        if selected and entry_id not in selected:
            report.append({"entry_id": entry_id, "status": "skipped_unselected"})
            continue

        renamed = settings_report.get("renamed", {}).get(f"{ptype}:{pkey}")
        mapped_profile_key = str(map_override.get(entry_id) or renamed or pkey).strip().lower()
        profile_exists = (mapped_profile_key in smb_keys) if ptype == "smb" else (mapped_profile_key in storage_keys if ptype == "storage" else False)
        if not profile_exists:
            report.append({"entry_id": entry_id, "status": "skipped_profile_missing"})
            continue

        target = _profile_target(config, ptype, mapped_profile_key, stype)
        # Existing custom paths remain untouched, including in secrets-only mode.
        profile = (smb_map if ptype == "smb" else storage_map)[mapped_profile_key]
        reference = _profile_file_reference(profile, stype)
        if not reference or Path(reference) != target:
            report.append({"entry_id": entry_id, "status": "custom_target"})
            continue
        source_file = file_map.get(entry_id)
        if not source_file:
            report.append({"entry_id": entry_id, "status": "missing_content"})
            continue
        content = _profile_file_bytes(source_file)
        if not content:
            report.append({"entry_id": entry_id, "status": "invalid_content"})
            continue
        if not _write_import_secret(target, content, overwrite=mode == "overwrite"):
            report.append({"entry_id": entry_id, "status": "skipped_exists"})
            continue
        restored += 1
        report.append({"entry_id": entry_id, "status": "written", "target_path": str(target), "profile_key": mapped_profile_key})
    return {
        "restored_count": restored,
        "report": report,
        "settings_applied": settings_applied,
        "settings_report": settings_report,
        "settings_backup": settings_backup,
        **_encryption_preview_metadata(encryption_format),
    }
