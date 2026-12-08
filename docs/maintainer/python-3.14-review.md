# Python 3.14 runtime review (#756, #758, #733, #705)

## Scope and release boundary

The December 8, 2026 maintainer instruction authorizes implementing #756 on a
fresh branch from main after PR #765. The source includes Apprise 2.4.0, without
the unfinished mobile work. Published stable 2026.11.26.1157 still has custom
Python 3.13.18 / SQLite 3.54.1. Merging source does not upgrade that package.
No stable release is authorized by this review.

#758's December 1 supplier review is incorporated into the 3.14 migration;
there is no separate intermediate 3.13 rebuild. #705's Python 3.15 migration
remains deferred. #733 stays open until the tested correction is delivered and
accepted; the limitation of external providers must remain explicit.

## Supplier and native inventory

Select [Astral release 20261201](https://github.com/astral-sh/python-build-standalone/releases/tag/20261201),
source commit `f629dd15aab2fc16cfaf0ac089b620702e08d379`, instead of the November 24
build assessed in #756. The reviewed
[supplier diff](https://github.com/astral-sh/python-build-standalone/compare/20261124...20261201)
updates OpenSSL 3.5.9 to 3.5.10, libffi 3.8.1 to 3.8.2 and build-only pkgconf.
Supplier build-system YAML changes do not install a new host dependency.

| Input | SHA256 |
| --- | --- |
| 3.14.10+20261201 x86_64 GNU pgo+lto full archive | a302dcf98d9950dafdc2e724040f683957d776666d0a915e510b49d3809c607e |
| Matching install_only_stripped archive | 5fb0ad8fb10728de5e0edc7d70b816263cbeed6760cea9d0bcd9846fd2039589 |
| Supplier downloads inventory | 6adca32f25bdab014b821141fc60dc398ea522e64b98e6daaf157dfcf59445c3 |
| Supplier license | 1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5 |

The lock additionally pins PYTHON.json and every inventoried native source.
Metadata verifies the ordinary GIL, pgo+lto variant, baseline x86_64 GNU target
and glibc 2.17. The supplier enables BOLT and an experimental JIT built in its
default-off configuration; this is the unchanged supplier binary, not a local
reenabling of BOLT in the old custom recipe. The acceptance tests below check
its actual behavior instead of inferring that the compiler change fixes #733.

Compared with the prior source: CPython 3.13.18 -> 3.14.10, Expat 2.10.0 ->
2.11.0, libffi 3.8.0 -> 3.8.2, OpenSSL 3.5.9 -> 3.5.10; new Zstandard 1.6.0.
Unchanged: SQLite 3.54.1, bzip2 1.0.8, libedit 20260512-3.1, mpdecimal 4.0.0,
ncurses 6.5, libuuid 1.0.3, xz 5.8.4 and zlib 1.4.

The `_zstd` extension statically links Zstandard, inventoried under its supplier
source hash and BSD-3-Clause license. All original supplier licenses remain in
the bundle, including LICENSE.zstd.txt. Unknown libraries still fail closed.
The monitor now queries the versioned `facebook:zstandard` CPE. The executed
Zstandard version and compression round trip must match the lock. Python,
SQLite and OpenSSL identities are also checked, and every shipped ELF is
checked against glibc 2.17. No x86-64-v2/v3, free-threaded or host-library change.

The old source archive/recipe/tooling remain only for historical reproduction
and provenance verification. The active lock has no `custom_build`, so normal
builds take the existing upstream-archive path; runtime selection has no
automatic fallback to the old custom binary.

## Security review on December 8, 2026

A read-only NVD scan covered all 13 exact component versions with the existing
bounded, rate-limited scanner. It returned CVE-2026-119586 for SQLite's native
CLI; this build has no sqlite CLI. The session extension and changeset symbol
are also absent, and the SQLite 3.54.1 security floor remains enforced. NVD
search results alone do not prove absence of vulnerabilities.

Additional upstream review:

- [OpenSSL 3.5.10](https://github.com/openssl/openssl/releases/tag/openssl-3.5.10)
  includes upstream security fixes; the runtime probe confirms the linked
  version. This is not a claim that every reported OpenSSL issue was reachable
  through the plugin.
- [libffi 3.8.2](https://github.com/libffi/libffi/releases/tag/v3.8.2) includes
  ABI, argument-layout and closure fixes. The pinned source inventory includes
  this exact version; no separately installed host libffi is changed.
- [Zstandard 1.6.0](https://github.com/facebook/zstd/releases/tag/v1.6.0) fixes
  CVE-2026-124851 and other upstream memory/correctness defects. This is a new
  inventoried component, not an unmonitored implicit stdlib dependency.
- [CVE-2026-119170](https://mail.python.org/archives/list/security-announce%40python.org/thread/PXVTTOBPUMFJSSUXN6XCS7FC5DZOSZXK/)
  remains an upstream Python 3.14.10 FIPS-enforcement regression. It was not
  returned by the versioned NVD scan, so the upstream finding is recorded
  separately. `_hashlib.get_fips_mode()` reports 0 for the tested private
  runtime. The plugin does not configure FIPS or promise FIPS compliance.
  This scoped assessment does not mark the library patched and does not apply
  to externally configured FIPS providers, custom hooks or future FIPS support.
  Reassess such changes and the next supplier/Python patch release.

Application persistence uses JSON; no application pickle calls or custom
multiprocessing worker policy were found. User-provided hooks are outside that
assessment. Apprise/provider compatibility is checked with the actual packaged
dependency lock, including optional-provider diagnostics; no new dependencies
are installed on Unraid.

## Regression and compatibility evidence

`plugin/check_python_runtime.py` now runs #733 in separate subprocesses for
protocols 0-5 at recursion limits 100 and 1000, with RLIMIT_STACK fixed to 8 MiB
and core dumps disabled. It requires RecursionError, rejecting signals, other
exceptions, timeouts and successful serialization. All twelve cases passed
locally on the selected binary. Production stack limits are unchanged.

The limits must be set in the test child **before exec**, not inside an already
initialized Python. The first PR CI run caught this test-driver error: starting
Python at 64 MiB and then reducing it to 8 MiB can invalidate CPython's cached
stack bounds and crash. Local reproduction confirmed that distinction: 8 MiB
from process startup and unchanged 64 MiB both raised RecursionError, whereas
lowering the limit after startup segfaulted. The corrected driver establishes
8 MiB before Python starts; it does not raise a limit to make the test pass.

The same checker runs the unfiltered supplier `test_functools`, `test_pickle`
and `test_sqlite3` suites at 8 MiB on the curated binary. The full archive's
test package and pure-Python dbm test dependency are temporarily linked into
the scratch install for test subprocesses, then removed. They are never added
to the generated bundle. Local result: 1,853 tests, 73 skips, all three suites
successful. No failing test is filtered out.

The checker also repeats #733 on the offline-extracted bundle, tests external
and private probes/Apprise, poisoned host import paths and the ELF ceiling.
Focused application tests exercise HTTP/API pages, jobs, restore scheduling,
notifications, authentication and recovery under the private interpreter in CI.
Local focused results: 170 runtime/provenance/monitor tests passed (3 skips),
350 application tests under private Python 3.14.10 passed (6 skips), and the
separate documentation/runtime check passed (45 tests, 3 skips). Local skips
include PHP-dependent checks; the GitHub quality environment supplies PHP.
GitHub PR CI remains the full-suite authority; local checks are focused only.
Publication must verify the final package's runtime and repeat #733 there.

## Data, provider selection and manual acceptance

No data schema or configuration migration is needed. Jobs, profiles, reports,
secrets and status files keep their formats. Runtime staging remains addressed
by bundle hash. Old extracted trees remain until reboot for existing workers;
system Python and global site-packages are untouched. Upgrade without active
jobs and restart the service to reconsider the runtime selection.

The later maintainer request to fix BBUI-DEP-002 explicitly supersedes #756's
original external-first decision. #767 makes the bundled runtime the default;
PATH Python is not executed and a broken bundle does not silently select it.
An operator can opt into a compatible external Python 3.10-3.14 for a particular
service start with `BBUI_PYTHON_PROVIDER=external`. That provider's defects are
not fixed by the private bundle. Python 3.15 remains rejected pending #705.
An active service, including a pre-upgrade external selection, remains pinned
until restart. An ordinary later restart or reboot returns to bundled mode.
See [selection and isolation](python-runtime.md#selection-and-isolation) for
exact opt-in scope, diagnostics and the changed manual acceptance matrix.

Candidate 2026.12.08.0823 contains the Python migration but predates #767; it
must not be used as evidence that the bundled-first policy is fixed. A new
candidate from the extended PR is required.

Before stable approval, the maintainer still tests Unraid 6.12.5 and supported
7.x: fresh install, upgrade, API/pages, backup/restore/restore tests, actual
notification delivery, administrator recovery, offline reboot, missing/corrupt
bundle handling and uninstall, with both external and private Python. These
host checks cannot be replaced by local Linux tests or GitHub CI. Unraid 8
remains outside the supported platform range. Preserve the existing Apprise
acceptance work; a Python candidate includes the already merged Apprise update.
