"""Regression coverage for literal archive downloads (#773)."""
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from urllib.parse import urlencode

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from borg_backup_ui import BackupUIHandler


def test_download_selection_decodes_only_once():
    query = urlencode(dict(job="job", archive="archive", path="100%2F complete"))
    assert BackupUIHandler._restore_download_selection(query)[:3] == ("job", "archive", "100%2F complete")


@pytest.mark.parametrize("archive,path", [("bad::archive", "file"), ("archive", "../file"), ("archive", "a\tb")])
def test_invalid_download_selection_rejected(archive, path):
    with pytest.raises(ValueError):
        BackupUIHandler._restore_download_selection(urlencode(dict(job="job", archive=archive, path=path)))


@pytest.mark.skipif(not shutil.which("borg"), reason="requires Borg 1.x")
def test_downloads_only_the_literal_file_or_directory(tmp_path, monkeypatch):
    for key in ("BORG_BASE_DIR", "BORG_CACHE_DIR", "BORG_SECURITY_DIR"):
        monkeypatch.setenv(key, str(tmp_path / key))
    repo = str(tmp_path / "repo")
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "report[1]").write_bytes(b"selected")
    (tmp_path / "unrelated").write_bytes(b"other")
    (tmp_path / "-notes").write_bytes(b"selected")
    subprocess.run(["borg", "init", "--encryption=none", repo], check=True)
    archive = repo + "::sample"
    subprocess.run(["borg", "create", "--", archive, "folder", "unrelated", "-notes"], cwd=tmp_path, check=True)
    handler = BackupUIHandler.__new__(BackupUIHandler)
    handler.config = {}
    handler._refreshed_session_cookie = None
    handler.send_response = lambda status: None
    handler.send_header = lambda *args: None
    handler.end_headers = lambda: None
    for path in ["folder/report[1]", "-notes", "folder"]:
        handler.wfile = io.BytesIO()
        handler._stream_restore_download(archive, path, os.environ.copy(), False)
        if path == "folder":
            handler.wfile.seek(0)
            with tarfile.open(fileobj=handler.wfile) as tar:
                assert set(tar.getnames()) == {"folder", "folder/report[1]"}
        else:
            assert handler.wfile.getvalue() == b"selected"
