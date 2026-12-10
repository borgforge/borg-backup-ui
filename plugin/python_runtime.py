#!/usr/bin/env python3
"""Build the private, offline Python bundle from pinned upstream inputs (#548)."""
from __future__ import annotations

import argparse
import errno
import http.client
import hashlib
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DOWNLOAD_RETRY_DELAYS = (5, 10, 20, 40)
TRANSIENT_HTTP_STATUS = {408, 429, 500, 502, 503, 504}
# Every linked non-system library must map to supplier provenance. Preserve all
# upstream licenses, including libraries not used by the application's modules.
LIBRARIES = {
    'bz2': 'bzip2', 'ffi': 'libffi', 'ncursesw': 'ncurses', 'panelw': 'ncurses',
    'db': 'bdb', 'mpdec': 'mpdecimal', 'crypto': 'openssl-3.5', 'ssl': 'openssl-3.5',
    'lzma': 'xz', 'sqlite3': 'sqlite', 'X11': 'libX11', 'Xau': 'libXau',
    'tclstub': 'tcl', 'tkstub': 'tk', 'xcb': 'libxcb', 'z': 'zlib',
    'uuid': 'uuid', 'expat': 'expat', 'edit': 'libedit', 'zstd': 'zstd',
}


def sha256(path: Path) -> str:
    """Hash a regular file without loading an archive into memory."""
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _retryable_download_error(error: Exception) -> bool:
    """Identify temporary transport failures without retrying TLS or local I/O errors."""
    if isinstance(error, urllib.error.HTTPError):
        return error.code in TRANSIENT_HTTP_STATUS
    if isinstance(error, urllib.error.URLError):
        return isinstance(error.reason, Exception) and _retryable_download_error(error.reason)
    if isinstance(error, (TimeoutError, ConnectionError, http.client.IncompleteRead)):
        return True
    if isinstance(error, socket.gaierror):
        return error.errno == socket.EAI_AGAIN
    return isinstance(error, OSError) and error.errno in {errno.ENETUNREACH, errno.EHOSTUNREACH}


def fetch(url: str, destination: Path, expected: str) -> None:
    """Cache an input from url only after matching its expected SHA256 pin.

    Reuse a verified destination. Otherwise allow five attempts with 5/10/20/40s
    delays for transient HTTP/network errors or truncated Content-Length bodies.
    Each request retains its 60s socket timeout. Partial files are removed after
    each attempt; failed downloads never replace an existing destination. Permanent
    errors, including checksum/TLS/local filesystem failures, propagate immediately.
    Retry diagnostics go to stderr without URLs, response bodies or exception text.
    """
    if destination.is_file() and sha256(destination) == expected:
        return
    temporary = destination.with_suffix('.download')
    attempts = len(DOWNLOAD_RETRY_DELAYS) + 1
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=60) as response, temporary.open('wb') as out:
                shutil.copyfileobj(response, out)
                length = getattr(response, 'headers', {}).get('Content-Length')
                if length is not None and out.tell() < int(length):
                    raise http.client.IncompleteRead(b'', int(length) - out.tell())
            if sha256(temporary) != expected:
                raise ValueError('Python supplier input checksum mismatch')
            temporary.replace(destination)
            return
        except Exception as error:
            if isinstance(error, urllib.error.HTTPError):
                error.close()
            if not _retryable_download_error(error) or attempt == attempts - 1:
                raise
            reason = f'HTTP {error.code}' if isinstance(error, urllib.error.HTTPError) else type(error).__name__
            delay = DOWNLOAD_RETRY_DELAYS[attempt]
            print(f'Python supplier download attempt {attempt + 1}/{attempts} failed ({reason}); '
                  f'retrying in {delay}s.', file=sys.stderr, flush=True)
        finally:
            temporary.unlink(missing_ok=True)
        time.sleep(delay)


def inventory(metadata: dict, downloads: dict, lock: dict) -> dict:
    """Resolve native versions from the pinned build's link and source inventory.

    Unknown libraries fail the build, forcing review when the supplier layout
    changes. SQLite's numeric archive version is normalized to its runtime form.
    System glibc remains host-owned; it is not part of the private library set.
    """
    if (metadata['python_version'] != lock['version'] or metadata['target_triple'] != lock['target']
            or f"glibc-max-symbol-version:{lock['glibc_minimum']}" not in metadata['crt_features']):
        raise ValueError('Python distribution metadata does not match the lock')
    if lock.get('build_options') and (
            metadata.get('build_options') != lock['build_options']
            or str(metadata.get('python_config_vars', {}).get('Py_GIL_DISABLED')) != '0'):
        raise ValueError('Python build options or GIL configuration differs from the lock')
    names = set()
    sections = [metadata['build_info']['core']]
    sections += [entry for name, variants in metadata['build_info']['extensions'].items()
                 if name not in lock['excluded_extensions'] for entry in variants]
    for section in sections:
        for link in section['links']:
            if not link.get('system'):
                names.add(LIBRARIES[link['name']])
    components = {'cpython': {'version': lock['version'], 'source': 'https://www.python.org/'}}
    for name in sorted(names):
        source = downloads[name]
        version = source['version']
        if name == 'sqlite':
            version = '.'.join(str(int(part)) for part in (version[0], version[1:3], version[3:5]))
        components[name] = {'version': version, 'source': source['url'], 'source_sha256': source['sha256']}
    return components


def native_facts(interpreter: Path, lock: dict) -> dict:
    """Execute the isolated supplier binary and verify native versions against pins.

    Return SQLite options/source identity, session-symbol and shell presence
    for the loaded SQLite extension (shared or built into the interpreter),
    plus OpenSSL and, when present, Zstandard identity. Exercise Zstandard's
    round trip. Mismatch or a failed probe aborts the build. No SQL
    from files or user input is executed; evidence is not a CVE-free guarantee.
    """
    code = '''import _sqlite3,ctypes,json,sqlite3,ssl,sys
sqlite_library = ctypes.CDLL(getattr(_sqlite3, '__file__', None))
with sqlite3.connect(':memory:') as db:
    facts = {'python': '.'.join(map(str, sys.version_info[:3])),
             'sqlite': sqlite3.sqlite_version, 'openssl': ssl.OPENSSL_VERSION,
             'sqlite_source_id': db.execute('select sqlite_source_id()').fetchone()[0],
             'sqlite_compile_options': sorted(row[0] for row in db.execute('pragma compile_options')),
             'sqlite_session_symbol': hasattr(sqlite_library, 'sqlite3changeset_apply')}
if sys.version_info >= (3, 14):
    from compression import zstd
    facts['zstd'] = zstd.zstd_version
    if zstd.decompress(zstd.compress(b'BBUI runtime probe')) != b'BBUI runtime probe':
        raise RuntimeError('Zstandard round trip failed')
print(json.dumps(facts))
'''
    facts = json.loads(subprocess.check_output([str(interpreter.resolve()), '-I', '-S', '-c', code],
                                              text=True, timeout=30))
    if (facts['python'] != lock['version']
            or facts['sqlite'] != lock['components']['sqlite']['version']
            or facts['openssl'].split()[:2] != ['OpenSSL', lock['components']['openssl-3.5']['version']]):
        raise ValueError('Executed native library versions differ from locked provenance')
    if 'zstd' in lock['components'] and facts.get('zstd') != lock['components']['zstd']['version']:
        raise ValueError('Executed native Zstandard version differs from locked provenance')
    facts['sqlite_cli'] = any(interpreter.parent.glob('sqlite*'))
    return facts



def custom_inputs(lock: dict, root: Path, unpacked: Path) -> tuple[Path, Path]:
    """Verify a repository-pinned source-build input and extract its data safely.

    The source recipe and build receipt are bound to the runtime lock. This is
    artifact provenance, not a substitute for GitHub CI or release approval.
    Return source inventory/license paths; reject changed pins or build identity.
    """
    custom = lock['custom_build']
    relative = Path(custom['artifact'])
    if relative.is_absolute() or '..' in relative.parts or relative.parts[:1] != ('inputs',):
        raise ValueError('Invalid custom Python input path')
    artifact = root / 'runtime/python' / relative
    recipe = root / 'runtime/python/source-build.lock.json'
    if sha256(artifact) != lock['sha256'] or sha256(recipe) != custom['recipe_sha256']:
        raise ValueError('Custom Python input or source recipe checksum mismatch')
    with tarfile.open(artifact) as source:
        members = source.getmembers()
        if any(not member.name.startswith('python/') and not (member.name == 'python' and member.isdir())
               for member in members):
            raise ValueError('Unexpected custom Python archive layout')
        source.extractall(unpacked, filter='data')
    receipt = unpacked / 'python/source-build.json'
    if sha256(receipt) != custom['receipt_sha256']:
        raise ValueError('Custom Python build receipt checksum mismatch')
    facts = json.loads(receipt.read_text())
    if (facts['recipe_sha256'] != custom['recipe_sha256'] or facts['id'] != custom['id']
            or facts['python_version'] != lock['version'] or facts['target'] != lock['target']):
        raise ValueError('Custom Python build receipt identity mismatch')
    downloads = unpacked / 'python/supplier-downloads.json'
    license_path = unpacked / 'python/SUPPLIER-LICENSE.txt'
    if (sha256(downloads) != lock['downloads_sha256']
            or sha256(license_path) != lock['supplier_license_sha256']):
        raise ValueError('Custom Python source inventory/license mismatch')
    return downloads, license_path


def validate_component_floors(lock: dict, components: dict) -> None:
    """Reject missing/non-numeric versions or regressions below committed security floors."""
    for name, floor in lock.get('minimum_component_versions', {}).items():
        current = components.get(name, {}).get('version', '')
        def numeric(value):
            """Parse a dotted numeric native-library version without guessing suffixes."""
            if not isinstance(value, str) or not value or any(not p.isdecimal() for p in value.split('.')):
                raise ValueError('Unverifiable native-library security floor')
            return tuple(int(p) for p in value.split('.'))
        if numeric(current) < numeric(floor):
            raise ValueError('Native library is below its required security floor')


def build(destination: Path, cache: Path, root: Path = ROOT) -> dict:
    """Verify upstream provenance and create a deterministic portable bundle.

    Only a verified stripped install tree and licenses are shipped; compiler objects, headers,
    pip, ensurepip and stdlib tests are omitted. No interpreter is installed on
    the build host. Errors prevent package publication.
    """
    lock = json.loads((root / 'runtime/python/runtime.lock.json').read_text())
    cache.mkdir(parents=True, exist_ok=True)
    destination.mkdir(parents=True, exist_ok=True)
    unpacked = cache / 'unpacked'
    if unpacked.exists():
        shutil.rmtree(unpacked)
    unpacked.mkdir()
    if lock.get('custom_build'):
        downloads_path, license_path = custom_inputs(lock, root, unpacked)
    else:
        release = f"https://github.com/{lock['supplier']}/releases/download/{lock['build']}"
        raw = f"https://raw.githubusercontent.com/{lock['supplier']}/{lock['build']}"
        archive = cache / lock['archive']
        fetch(release + '/' + urllib.parse.quote(lock['archive']), archive, lock['sha256'])
        downloads_path = cache / 'downloads.json'
        license_path = cache / 'SUPPLIER-LICENSE.txt'
        fetch(raw + '/pythonbuild/downloads.json', downloads_path, lock['downloads_sha256'])
        fetch(raw + '/LICENSE', license_path, lock['supplier_license_sha256'])
        tar_path = cache / 'upstream.tar'
        with tar_path.open('wb') as out:
            subprocess.run(['zstd', '-d', '-c', str(archive)], stdout=out, check=True)
        with tarfile.open(tar_path) as source:
            source.extractall(unpacked, filter='data')
        tar_path.unlink()
        stripped = cache / lock['install_archive']
        fetch(release + '/' + urllib.parse.quote(lock['install_archive']), stripped, lock['install_sha256'])
        selected = cache / 'selected'
        if selected.exists():
            shutil.rmtree(selected)
        selected.mkdir()
        with tarfile.open(stripped) as source:
            source.extractall(selected, filter='data')
        shutil.rmtree(unpacked / 'python/install')
        shutil.move(str(selected / 'python'), unpacked / 'python/install')
    metadata_path = unpacked / 'python/PYTHON.json'
    if sha256(metadata_path) != lock['metadata_sha256']:
        raise ValueError('Python metadata checksum mismatch')
    metadata = json.loads(metadata_path.read_text())
    components = inventory(metadata, json.loads(downloads_path.read_text()), lock)
    if components != lock['components']:
        raise ValueError('Committed Python inventory differs from source-build provenance')
    validate_component_floors(lock, components)
    install = unpacked / 'python/install'
    for path in list(install.rglob('*.a')) + [install / 'include']:
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    stdlib = install / 'lib' / ('python' + metadata['python_major_minor_version'])
    for name in ('site-packages', 'ensurepip', 'test', 'tkinter', 'idlelib', 'turtledemo', 'dbm'):
        shutil.rmtree(stdlib / name, ignore_errors=True)
    # Omit GUI and Berkeley DB extensions, which BBUI never imports. Their
    # separately linked native libraries/resources must not remain hidden in
    # the runtime inventory. Required built-in modules are never stripped.
    for name in lock['excluded_extensions']:
        for entry in metadata['build_info']['extensions'][name]:
            relative = Path(entry['shared_lib']).relative_to('install')
            (install / relative).unlink()
    for pattern in ('libtcl*.so*', 'tcl', 'tcl9', 'tcl9.0', 'tk9.0', 'thread[0-9]*', 'itcl[0-9]*'):
        for path in (install / 'lib').glob(pattern):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
    for path in (install / 'bin').glob('pip*'):
        path.unlink()
    shutil.copytree(unpacked / 'python/licenses', install / 'licenses')
    shutil.copy2(license_path, install / 'licenses/PYTHON-BUILD-STANDALONE.txt')
    shutil.copy2(metadata_path, install / 'PYTHON.json')
    shutil.copy2(downloads_path, install / 'supplier-downloads.json')
    if lock.get('custom_build'):
        shutil.copy2(unpacked / 'python/source-build.json', install / 'source-build.json')
    native = native_facts(install / 'bin' / ('python' + metadata['python_major_minor_version']), lock)
    if lock.get('custom_build'):
        receipt = json.loads((unpacked / 'python/source-build.json').read_text())
        if native != receipt['native_facts'] or native != lock.get('native_facts'):
            raise ValueError('Executed custom runtime differs from its build receipt')
    provenance = {**lock, 'components': components, 'native_facts': native}
    (install / 'provenance.json').write_text(json.dumps(provenance, indent=2, sort_keys=True) + '\n')
    bundle = destination / 'python-runtime.tar.xz'
    subprocess.run(['tar', '--create', '--xz', '--file', str(bundle.resolve()),
                    '--directory', str(install), '--sort=name', '--mtime=UTC 2024-01-01',
                    '--owner=0', '--group=0', '--numeric-owner', '.'], check=True)
    provenance.update(bundle=bundle.name, bundle_sha256=sha256(bundle),
                      executable='bin/python' + metadata['python_major_minor_version'])
    (destination / 'python-runtime.json').write_text(json.dumps(provenance, indent=2, sort_keys=True) + '\n')
    return provenance


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    args = parser.parse_args()
    build(args.destination, args.cache)
