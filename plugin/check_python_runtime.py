#!/usr/bin/env python3
"""Exercise the real private and host interpreters with packaged dependencies (#548)."""
import argparse
import json
import os
from pathlib import Path
import shutil
import site
import subprocess
import sys

import python_runtime

ROOT = Path(__file__).resolve().parents[1]


def bounded_test_process() -> None:
    """Set test-only limits in a forked child before exec initializes Python.

    CPython caches native stack boundaries during startup. Lowering the limit
    afterwards invalidates those boundaries and can itself cause a crash.
    Called only by this single-threaded POSIX test driver via preexec_fn;
    the parent and production runtime limits are never modified.
    """
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_STACK, (8 * 1024 * 1024, 8 * 1024 * 1024))


def check_recursive_pickle(interpreter: Path) -> None:
    """Require RecursionError for #733 in twelve isolated, bounded subprocesses.

    Test protocols 0-5 at recursion limits 100 and 1000 with an 8 MiB stack and
    core dumps disabled. Only test children change resource limits. A crash,
    timeout, other exception or successful serialization fails the check.
    """
    code = '''import functools, pickle, sys
sys.setrecursionlimit(int(sys.argv[2]))
def capture(*args, **kwargs):
    return args, kwargs
f = functools.partial(capture)
f.__setstate__((f, (), {}, {}))
try:
    pickle.dumps(f, int(sys.argv[1]))
except RecursionError:
    print('RecursionError')
finally:
    f.__setstate__((capture, (), {}, {}))
'''
    for limit in (100, 1000):
        for protocol in range(6):
            result = subprocess.run([str(interpreter.resolve()), '-E', '-s', '-S', '-B',
                                     '-c', code, str(protocol), str(limit)],
                                    capture_output=True, text=True, timeout=30,
                                    preexec_fn=bounded_test_process)
            if result.returncode or result.stdout.strip() != 'RecursionError':
                raise RuntimeError(f'Recursive pickle regression: protocol={protocol}, '
                                   f'recursion_limit={limit}, exit={result.returncode}')
    print('Recursive pickle: 12/12 cases raised RecursionError at 8 MiB.', flush=True)


def check_bundled_extensions(interpreter: Path) -> None:
    """Verify the staged runtime's OpenSSL linkage, ncurses isolation and Tcl/Tk exclusion."""
    lib = interpreter.parent.parent / 'lib'
    for pattern in ('libtcl*', 'tcl*', 'tk[0-9]*', 'itcl[0-9]*', 'thread[0-9]*'):
        if any(lib.glob(pattern)):
            raise ValueError('Excluded Tcl/Tk library or supporting files in bundled runtime')
    code = """import _curses, _curses_panel, hashlib, importlib.util, readline, ssl
from pathlib import Path
import sys
# Separate shared extensions could load two copies of OpenSSL and crash on exit (#976).
assert {'_ssl', '_hashlib'} <= set(sys.builtin_module_names)
ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
assert hashlib.sha256(b'abc').hexdigest() == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
assert all(importlib.util.find_spec(name) is None for name in ('_dbm', '_tkinter'))
library = Path(sys.executable).resolve().parent.parent / 'lib/libncursesw.so.6'
paths = [line.split(maxsplit=5)[-1].strip() for line in Path('/proc/self/maps').read_text().splitlines()]
loaded = {Path(path).resolve() for path in paths if Path(path).name.startswith('libncursesw.so')}
expected = {library} if library.is_file() else set()
assert loaded == expected, (loaded, expected)
"""
    subprocess.run([str(interpreter), '-I', '-S', '-c', code], check=True, timeout=30)


def check_stdlib(interpreter: Path, cache: Path, work: Path, meta: dict) -> None:
    """Run unfiltered supplier functools/pickle/SQLite tests on the shipped binary.

    Extract the test package and its pure-Python dbm dependency from the already
    hash-verified full supplier archive; link them into the scratch install.
    Keep test imports, temporary files and subprocesses below work;
    tests run at 8 MiB with core dumps disabled. Nothing is added to the bundle.
    A failed suite, missing test files or decompression error aborts validation.
    """
    import tarfile
    test_root = work / 'stdlib-tests'
    test_root.mkdir(exist_ok=True)
    major_minor = '.'.join(meta['version'].split('.')[:2])
    prefixes = [f'python/install/lib/python{major_minor}/{name}' for name in ('test', 'dbm')]
    process = subprocess.Popen(['zstd', '-d', '-c', str(cache / meta['archive'])], stdout=subprocess.PIPE)
    try:
        with tarfile.open(fileobj=process.stdout, mode='r|') as archive:
            for member in archive:
                if any(member.name == prefix or member.name.startswith(prefix + '/') for prefix in prefixes):
                    archive.extract(member, test_root, filter='data')
    finally:
        process.stdout.close()
        if process.wait():
            raise RuntimeError('Supplier test archive decompression failed')
    library = test_root / f'python/install/lib/python{major_minor}'
    if not (library / 'test/test_functools.py').is_file():
        raise RuntimeError('Supplier stdlib test files are missing')
    scratch = work / 'stdlib-tmp'
    scratch.mkdir(exist_ok=True)
    code = f'''import runpy, sys
sys.path.insert(0, {str(library)!r})
runpy.run_module('test', run_name='__main__')
'''
    links = []
    try:
        for name in ('test', 'dbm'):
            link = interpreter.parent.parent / f'lib/python{major_minor}/{name}'
            link.symlink_to(library / name, target_is_directory=True)
            links.append(link)
        subprocess.run([str(interpreter.resolve()), '-E', '-s', '-S', '-B', '-c', code,
                        '--tempdir', str(scratch), '-j1', 'test_functools', 'test_pickle', 'test_sqlite3'],
                       cwd=work, env={**os.environ, 'TMPDIR': str(scratch)}, check=True, timeout=600,
                       preexec_fn=bounded_test_process)
    finally:
        for link in links:
            link.unlink()


def check(work: Path, tests: bool = False) -> None:
    """Build a non-publishing bundle and run isolated probes/provider contracts.

    All scratch data lives below work. Host sitecustomize and PYTHONPATH poison
    must not execute, and both runtimes must import the actual shipped vendor.
    Also validate every shipped ELF's advertised glibc ceiling with readelf,
    the recursive-pickle regression and unfiltered supplier stdlib suites.
    """
    work = work.resolve()
    app = work / 'app'
    runtime = app / 'runtime/python'
    shutil.copytree(ROOT / 'runtime/python', runtime, dirs_exist_ok=True)
    meta = python_runtime.build(runtime, work / 'cache')
    print('Verified native runtime facts: ' + json.dumps(meta['native_facts'], sort_keys=True), flush=True)
    vendor = app / 'runtime/vendor'
    if vendor.exists():
        shutil.rmtree(vendor)
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-compile',
                    '--only-binary=:all:', '--require-hashes', '--target', str(vendor),
                    '-r', str(ROOT / 'plugin/apprise-requirements.lock')], check=True)
    private = work / 'cache/unpacked/python/install' / meta['executable']
    check_recursive_pickle(private)
    check_stdlib(private, work / 'cache', work, meta)
    poison = work / 'poison'
    poison.mkdir(exist_ok=True)
    marker = work / 'poison-executed'
    for name in ('sitecustomize', 'usercustomize', 'apprise', 'ssl'):
        (poison / (name + '.py')).write_text(f'from pathlib import Path\nPath({str(marker)!r}).touch()\nraise RuntimeError("poison")\n')
    env = {**os.environ, 'PYTHONPATH': str(poison), 'PYTHONHOME': str(poison)}
    for source, interpreter in (("external", Path(sys.executable)), ("bundled", private)):
        details = subprocess.check_output([str(interpreter), "-E", "-s", "-S", "-c",
                                           "import sys; print(sys.version.split()[0], sys.executable)"], text=True).strip()
        print(f"Runtime contract tests: source={source}; {details}", flush=True)
        command = [str(interpreter), '-E', '-s', '-S', '-B']
        result = subprocess.check_output([*command, str(runtime / 'probe.py'), str(app)], env=env, text=True)
        assert json.loads(result)['ok']
        assert not marker.exists()
        subprocess.run([*command, str(ROOT / 'plugin/check_apprise_runtime.py'), str(vendor)], env=env, check=True)
    # Default selection must not execute a PATH provider, even before staging.
    commands = work / 'commands'
    commands.mkdir(exist_ok=True)
    external_marker = work / 'unexpected-external-execution'
    (commands / 'python3').write_text(f'#!/bin/sh\ntouch "{external_marker}"\nexit 1\n')
    (commands / 'python3').chmod(0o755)
    launch_env = {**env, 'PATH': str(commands) + ':' + os.environ['PATH'],
                  'BBUI_PYTHON_PROVIDER': 'bundled',
                  'BBUI_RUNTIME_STATE': str(work / 'ram'), 'BBUI_RUNTIME_ROOT': str(work / 'executable-ram/python'), 'BBUI_SERVICE_PIDFILE': str(work / 'service.pid')}
    status = json.loads(subprocess.check_output(['bash', str(runtime / 'launch.sh'), '--status'], env=launch_env, text=True))
    assert status['source'] == 'bundled' and status['version'] == meta['version']
    assert not external_marker.exists()
    assert Path(status['path']).is_relative_to(work / 'executable-ram/python')
    check_recursive_pickle(Path(status['path']))
    check_bundled_extensions(Path(status['path']))
    # Even an old startup script requesting external Python must use the bundle.
    legacy_status = json.loads(subprocess.check_output(
        ['bash', str(runtime / 'launch.sh'), '--status'],
        env={**launch_env, 'BBUI_PYTHON_PROVIDER': 'external'}, text=True))
    assert legacy_status == status
    assert not external_marker.exists()
    import re
    ceiling = tuple(map(int, meta['glibc_minimum'].split('.')))
    install = private.parent.parent
    for path in install.rglob('*'):
        if not path.is_file() or path.is_symlink():
            continue
        with path.open('rb') as handle:
            is_elf = handle.read(4) == b'\x7fELF'
        if is_elf:
            symbols = subprocess.check_output(['readelf', '--dyn-syms', '--wide', str(path)], text=True)
            versions = [tuple(map(int, v.split('.'))) for v in re.findall(r'@GLIBC_([0-9.]+)', symbols)]
            if versions and max(versions) > ceiling:
                raise ValueError('Shipped ELF exceeds the locked glibc baseline')
    if tests:
        print(f"Application regression tests: source=bundled; Python {meta['version']}; interpreter={private}", flush=True)
        paths = [str(ROOT), str(ROOT / 'api'), str(ROOT / 'runtime'), *site.getsitepackages()]
        code = f'import sys,runpy; sys.path[:0]={paths!r}; runpy.run_module("pytest",run_name="__main__")'
        subprocess.run([str(private), '-E', '-s', '-S', '-B', '-c', code, '-q',
                        'tests/test_auth.py', 'tests/test_job_groups.py', 'tests/test_wizard_runner_runtime_path.py',
                        'tests/test_restore_test_scheduling.py', 'tests/test_job_scripts.py', 'tests/test_python_runtime.py',
                        'tests/test_restore_test_memory.py', 'tests/test_notification_events.py',
                        'tests/test_runtime_recovery.py', 'tests/test_runtime_before_maintenance.py',
                        '--basetemp=' + str(work / 'tests')], cwd=ROOT,
                       env={**os.environ, 'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1'}, check=True)
    print('Private/external Python, isolation, offline extraction, Apprise and ELF checks passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--tests', action='store_true', help='Run focused application tests with private Python')
    args = parser.parse_args()
    check(args.work, args.tests)
