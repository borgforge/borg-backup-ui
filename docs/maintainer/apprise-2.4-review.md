# Apprise 2.4.0 review (#764, #749)

Reviewed on 2026-12-08 against main 90ee61b. This update goes directly from
2.2.0 to 2.4.0 and includes the compatibility work identified in #749.
It is independent of the unfinished mobile feature and Python update #756.

## Package and runtime

- [2.4 release](https://github.com/caronc/apprise/releases/tag/v2.4.0),
  [2.3 release](https://github.com/caronc/apprise/releases/tag/v2.3.0) and
  [PyPI metadata](https://pypi.org/pypi/apprise/2.4.0/json) were reviewed.
  The Python requirement remains >=3.9 and base dependency requirements are
  unchanged. The plugin's existing supported runtime range and private runtime
  are unchanged. Metadata alone does not establish interpreter compatibility.
- Hash-checked installation succeeds with every existing transitive pin intact.
  The wheel is `apprise-2.4.0-py3-none-any.whl`, SHA256
  `99c154c730ec8bec469aeb7b35c110801f74c89947c566cfa285e67cf16655ac`.
  The BSD-2-Clause license is byte-identical to the existing license.
- Exact base-bundle discovery exposes 193 providers, previously 170. Twenty-four
  new display names replace one old name: Revolt is now Stoat. All previous
  advertised schemes remain present, including `revolt://`. The committed
  inventory and bilingual provider list reflect the actual base bundle;
  optional `all-plugins` packages are not enabled.
- New URL-field helpers are not adopted. Existing form metadata and write-only
  secrets remain authoritative. Current Pushed templates correct the target
  separator; old saved templates remain selectable instead of silently choosing
  a different form when editing. Provider changes can select their own templates.

## Compatibility and persistence

The 2.3 native-webhook restrictions persist in 2.4. Synthetic parsing confirms
that self-hosted Apprise API `/notify/TOKEN` and Mattermost `/hooks/TOKEN` HTTP(S)
URLs are rejected. Canonical forms work, as do tested official Discord native
URLs. Unrecognized HTTP(S) URLs receive generic canonical-provider guidance;
we do not guess a provider from an arbitrary path or replace its destination
with generic JSON. LaMetric and Workflows native-host restrictions also remain
relevant when reviewing user configurations.

The existing profile list/get API now validates each saved URL with the bundled
runtime, including disabled profiles. Settings already displays per-profile
warning codes; new bilingual messages cover rejected native webhooks, unavailable
optional/platform providers, missing secrets and parser failures. Runtime and
unreadable-secret warnings remain distinct. Validation is local parsing, not
credential or delivery verification. Class-disabled providers are identified
through Apprise's manager; unsupported optional modes within otherwise enabled
providers can still require provider-specific diagnosis and explicit test delivery.

No profile schema migration or startup rewrite runs. IDs, defaults, references,
events, retries, timeouts, inventory files, secrets and pending delivery data
remain intact. Reading twice produces no file-content or timestamp changes.
Metadata-only edits retain the saved URL, even if it is incompatible. Only an
explicitly submitted, validated replacement URL changes the secret.

The [bilingual upgrade guide](../user-manual/apprise-providers.md) explains the
correction path and limited examples. Mocked delivery verifies both HTTP and
HTTPS canonical Apprise API/Mattermost examples, proxy prefixes, nondefault
ports, encoded basic-auth passwords, tags/channel options and actual payloads.
Apprise API native `/notify/TOKEN` corresponds to `version=1`; the canonical
version-2 default was already present in 2.2 and is not changed by this update.
No automatic conversion or second legacy library is introduced.

Users must resolve warnings on active profiles and explicitly validate, test
and save corrected destinations before upgrade acceptance. Do not promise
exactly-once delivery: existing deadlines can return while remote I/O continues,
and existing configured retries can duplicate delivery. This update does not
introduce sends during inspection or alter queue/retry behavior.

## Security

[GHSA-rmjg-h4cf-m74j](https://github.com/caronc/apprise/security/advisories/GHSA-rmjg-h4cf-m74j)
affects Apprise through 2.2.0 and was fixed in 2.3.0. It concerns YAML configuration
altering host-owned image-path and log-masking settings. The URL-only BBUI adapter
does not invoke the YAML configuration loader, as checked by an offline parser
spy. This is a scoped reachability assessment, not a claim that the old library
was patched. The new bundle includes the fix; persistent tests confirm YAML
cannot change `image_path_mask` or `secure_logging` and retain alias-limit tests.

Provider logs remain suppressed, including late workers after timeouts. Warning
and delivery results contain fixed messages/codes rather than URLs, credentials,
provider exception text or message bodies. No audit finding is suppressed;
GitHub repeats the dependency audit before testing publication.

## Validation and release boundary

Local focused tests cover profile preservation/correction, missing and unreadable
secrets, unavailable runtimes/providers, safe diagnostics, delivery rejection,
queue/events, packaging and bilingual form editing. The actual hash-installed
2.4 metadata is used for all 193 provider-form checks. The offline runtime
contract also covers ntfy token/basic auth, HTTP/SMTP rejection, OAuth/TLS,
result cleanup, main/worker deadlines and legacy aliases. No real notifications
are sent during automated validation.

Authoritative PR CI must verify the complete source tree. Its runtime job checks
the exact bundle under external Python 3.12 and the private interpreter; the
hosted package build repeats the provider contract with its packaged interpreter.
This does not certify every external Python/provider/platform combination.
Publication evidence and the exact candidate are recorded in the PR after the
protected workflow succeeds. Stable artifacts are deliberately absent here.

Maintainer acceptance on supported Unraid systems is still required: fresh
installation/upgrade, API and settings pages, retained job/default references,
existing and corrected provider test delivery, backup/restore-test events,
pending queue after restart, timeouts/retries and unchanged profile/secret data.
Explicit test/stable approval and a separate release PR remain required.
