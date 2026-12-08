"""Python 3.14 provenance, provider boundaries and #733 failure detection."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugin'))
import check_python_runtime as checks
import python_monitor as monitor
import python_runtime as builder


def test_zstd_inventory_preserves_source_and_rejects_unknown_library():
    lock = json.loads((ROOT / 'runtime/python/runtime.lock.json').read_text())
    metadata = {'python_version': lock['version'], 'target_triple': lock['target'],
                'crt_features': ['glibc-max-symbol-version:2.17'], 'build_options': 'pgo+lto',
                'python_config_vars': {'Py_GIL_DISABLED': '0'},
                'build_info': {'core': {'links': [{'name': 'zstd'}]}, 'extensions': {}}}
    source = {'version': '1.6.0', 'url': 'https://example.test/zstd', 'sha256': 'a' * 64}
    assert builder.inventory(metadata, {'zstd': source}, lock)['zstd'] == {
        'version': source['version'], 'source': source['url'], 'source_sha256': source['sha256']}
    metadata['build_info']['core']['links'][0]['name'] = 'unreviewed-library'
    with pytest.raises(KeyError):
        builder.inventory(metadata, {'zstd': source}, lock)
    metadata['python_config_vars']['Py_GIL_DISABLED'] = '1'
    with pytest.raises(ValueError, match='GIL'):
        builder.inventory(metadata, {'zstd': source}, lock)


def test_zstd_security_scan_uses_versioned_cpe_and_retains_findings():
    seen = []
    def request(url):
        seen.append(url)
        return {'startIndex': 0, 'totalResults': 1, 'vulnerabilities': [{'cve': {
            'id': 'CVE-2026-12345', 'lastModified': '2026-12-08', 'vulnStatus': 'Analyzed',
            'configurations': [{'nodes': [{'cpeMatch': [{'vulnerable': True,
                'criteria': 'cpe:2.3:a:facebook:zstandard:*:*:*:*:*:*:*:*',
                'versionEndExcluding': '1.6.1'}]}]}]}}]}
    lock = {'version': '3.14.10', 'build': '20261201', 'components': {'zstd': {'version': '1.6.0'}}}
    found = monitor.security_findings(lock, request=request, pause=lambda _: None)
    assert 'facebook%3Azstandard%3A1.6.0' in seen[0]
    assert len(found) == 1 and 'zstd 1.6.0' in found[0]['text']


@pytest.mark.parametrize('version', [(3, 9), (3, 15), (3, 16)])
def test_provider_gate_rejects_unreviewed_series(monkeypatch, version):
    spec = importlib.util.spec_from_file_location('python_probe', ROOT / 'runtime/python/probe.py')
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    monkeypatch.setattr(probe.sys, 'version_info', version)
    with pytest.raises(RuntimeError, match='Unsupported Python series'):
        probe.probe(ROOT)


@pytest.mark.parametrize('code, output', [(-11, ''), (1, ''), (0, ''), (0, 'unexpected')])
def test_pickle_check_rejects_crash_wrong_exception_and_success(monkeypatch, code, output):
    monkeypatch.setattr(checks.subprocess, 'run', lambda *args, **kwargs:
                        SimpleNamespace(returncode=code, stdout=output))
    with pytest.raises(RuntimeError, match='protocol=0, recursion_limit=100'):
        checks.check_recursive_pickle(Path(sys.executable))


def test_pickle_check_propagates_timeout(monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired('python', 30)
    monkeypatch.setattr(checks.subprocess, 'run', timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        checks.check_recursive_pickle(Path(sys.executable))


def test_resource_limits_apply_before_interpreter_start_without_changing_parent():
    import resource
    before = resource.getrlimit(resource.RLIMIT_STACK), resource.getrlimit(resource.RLIMIT_CORE)
    code = ('import json,resource; print(json.dumps([resource.getrlimit(resource.RLIMIT_STACK),'
            'resource.getrlimit(resource.RLIMIT_CORE)]))')
    result = subprocess.check_output([sys.executable, '-I', '-S', '-c', code], text=True,
                                     preexec_fn=checks.bounded_test_process)
    assert json.loads(result) == [[8 * 1024 * 1024] * 2, [0, 0]]
    assert (resource.getrlimit(resource.RLIMIT_STACK), resource.getrlimit(resource.RLIMIT_CORE)) == before
