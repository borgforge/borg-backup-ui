# Changelog

Technical history of borg-backup-ui, newest release first. User-facing notes for each
release are published in `borg-backup-ui.plg` and on the GitHub Releases page; notes for
changes that are not yet released are collected in `release-notes/pending/`.

Each release section lists the issues that first shipped in that stable version. Entries
up to and including 2026.06.15.1213 are the archived release notes from the plugin manifest.

## Unreleased

### BorgForge Mobile API (#738, #740, #741, #742, #743, #744, #745, #746, #760, #761)

- Add browser-approved device pairing with per-device revocable sessions, twelve-hour access tokens and a versioned, allowlisted mobile API under /api/mobile/v1; internal and widget tokens are never accepted. Manage devices, job control and log permission in Settings > Users.
- Project monitoring, history, schedules, repositories, restore evidence, archive lists, reports, job groups and host resources without paths, secrets or free-form errors. Backup start and cancel require explicit device consent and current operator or admin rights.
- Navigate complete available run logs in bounded windows after explicit log permission, and page older history with an opaque keyset cursor (#760).
- Rotate the refresh credential on every renewal, revoke a session when a retired credential is reused, allow a 120-second grace for a lost response and end sessions after 90 days without renewal (#761).
- Contract details and verification: docs/api/mobile-v1.md. The companion app and the plugin are updated together during pre-release development.

## 2026.11.03.1237

### Automatic database dump cleanup on Btrfs (#694)

- Enumerate the pinned dump directory through a fresh descriptor so files created after opening the run are included on Btrfs. Preserve unknown-file, link and path-replacement safeguards.
- Persist all verified archive manifests before any automatic cleanup. Log each profile's cleanup start, completion and failure; a cleanup failure still fails the job and skips maintenance without hiding later profiles' archive proofs.

### Consistent restore width and explicit job selection (#692)

- Restore the Jobs-width limit and horizontal alignment for Browse & Restore while preserving the viewport-height wizard, internal scroll areas and visible action bar. Restore History retains page scrolling within the same width.
- Start Reports and Restore without a job on page entry; ignore previous browser preferences and do not request report/archive data until selection. Show Choose job before selection and Switch job afterwards in both languages. Retain job-switch confirmation and stale-response protection.

### Compact retained database runs (#691)

- Explain the selected local-dump retention beside the profile setting and expose the historical manifest policy in run details. Missing/unsupported values stay unknown, independent of later profile changes; cleanup behavior is unchanged.

- Use the concise Archived table status and explain full file-size/checksum readback in the details in German and English. Remove the fixed not-restore-tested detail text, which could be mistaken for the status of a separately run restore test.

- Replace large dump cards with a newest-first table, independent job/manual origin filters, ten-row pagination and expandable details. Keep cleanup bound to the displayed run after filtering, with the existing confirmation.
- Classify existing manifest identity without rewriting it; preserve unattributed historical runs and storage errors. Explain current-run-only Borg inputs and unchanged local retention in German/English help and manuals.

### Visible database exports and job markers (#689)

- Log database export start, local completion, bounded streaming progress and sanitized failure/cancellation context. Distinguish exports from later Borg archive verification without changing execution order.
- Expose current database-profile assignments on job cards with an independent localized Database badge; preserve real pre/post-script markers. Clarify automatic exports before Docker/VM shutdown and Borg backup in both wizard languages, help and manuals.

### Readable workflow run names (#687)

- Show PR/main/manual context and check purpose before the exact CI source identifier. Add version, PR/main source and platform to testing runs, version/platform to stable preparation, and distinguish scheduled/manual audits.
- Share strict current/legacy title parsing between CI waiting and dispatched-proof validation. Preserve exact-source failure detection, test reuse, workflow identifiers, the required CI result check and all publication gates.

### Publish approved stable versions as GitHub Releases (#685)

- Publish a protected version tag and GitHub Release after the merged stable release passes main artifact CI and audit. Preserve the existing Unraid feed and reuse the tested package and release notes, including contributor credits, with manifest, provenance and SHA256 downloads.
- Add a main-only retry/backfill workflow with the same protected bot environment. Verify the merged release PR, exact CI attempt, immutable candidate and downloaded assets; resume matching drafts without overwriting conflicts or marking older backfills latest. Keep active publication running across new main pushes.
- Document GitHub settings, operation and the post-merge activation boundary. This is internal pipeline work; no plugin artifact or user release-note fragment changes.
- Isolate existing release-test fixtures from the current stable version and SHA256-bearing manifest so source CI remains valid after a stable promotion.
- Refresh the private candidate template's SHA256 for each new package and verify it before promotion. Preserve legacy MD5-only templates; cover stale declared checksums even when the surrounding bundle metadata is internally consistent.

## 2026.11.02.1337

### Reveal explicitly opened Job and Restore Test cards (#681)

- Align expanded cards with the visible area after an explicit opening, following the repository-card behavior. Preserve keyboard focus and respect reduced motion; skip closed, removed and hidden cards before scrolling.
- Keep background refreshes, closing cards and Job detail tab switches from requesting a reveal. Oversized cards retain normal page scrolling.

### Visible overdue jobs and unobstructed location navigation (#679, #680)

- Show overdue backup metadata from the status API in collapsed job cards, independently of the last run outcome. Keep the Dashboard overdue count while leaving detailed overdue entries under Needs attention.
- Remove inherited sticky positioning from the horizontal Jobs location selector so headings and cards no longer overlap it while scrolling.

### Hosted test publication and stable preparation (#677)

- Make GitHub CI authoritative for full-source checks; local development uses focused tests. Reuse successful full checks only for the identical Git tree/policy and verified original run, while dependency audits remain fresh.
- Replace public local preflight/build/promotion with GitHub dispatch clients. Separate candidate builds from protected main-only bot publishers; publish immutable candidate tags and automatically prepare approved byte-identical stable release PRs.
- Document environment secrets, main/tag rulesets, initial activation and failure recovery. Preserve the separate confidential advisory workflow; no stable artifacts or public user release notes in this internal change.
- Stabilize the repository-card browser test by letting resize/observer rendering settle before capturing its geometry baseline; keep the existing layout assertions unchanged.

### Apprise 2.1 and notification dependency fixes (#672)

- Upgrade the hash-pinned vendor runtime from Apprise 1.13.1 to 2.1.0, certifi to 2026.10.23, OAuthlib to 4.0.1 and urllib3 to 2.8.0. The updated lock resolves the six distinct upstream advisories reported by the dependency audit without suppressions; this does not establish exploitability of every advisory in this application's client usage.
- Handle Apprise 2 result objects explicitly, close captured-log storage and apply native call/service deadlines in main and worker threads. Profile tests now pass their configured timeout to delivery. Only complete success is reported as delivered; late provider I/O can outlive a timeout and retries may duplicate delivery.
- Keep provider logging suppressed after delivery returns so late worker errors cannot disclose URLs, credentials or message bodies. Application diagnostics continue to use sanitized results.
- Refresh the discovered base-provider inventory from 141 to 158. Preserve retired Amazon Chime profiles and secrets with a localized reconfiguration warning, like the existing NotificationAPI warning. Do not rewrite saved URLs or migrate credentials; document stricter URL validation and replaced PGP email options.
- Extend exact-bundle checks for token/basic-auth ntfy, HTTP/HTTPS mapping, payloads, rejected responses, TLS errors, SMTP acceptance/refusal, OAuth 1 signing/OAuth 2 refresh, CA loading, result cleanup and main/worker timeouts. Tests use synthetic credentials and mocked transports; real Unraid delivery remains a maintainer test.

### Compact Docker ordering help (#674)

- Move the detailed Docker ordering clarification below the list into the existing wizard help dialog, opened by a translated text link. Preserve the explanation of group pauses, sequential shutdown and application readiness from #670.
- Keep the wizard entries and container order unchanged when opening or closing help. Reuse the dialog's keyboard handling, background isolation and focus return; update both manuals and in-app help.

### Docker start and stop order per job (#670)

- Contributed by [JonaxScript](https://github.com/JonaxScript); attribution restored in the release notes and this history (#683).
- Add a reorderable Order list (drag and arrow buttons) to the Docker step of the job wizard and store it as docker_control.order. Listed containers start first in that order after the backup and are stopped one by one in reverse order before it; unlisted containers stop first and start afterwards by backup.start.priority label.
- Keep one docker stop call and the label priority groups for jobs without an order; an untouched list stores no order. Report the label priority in the runtime inventory so the list shows the default order the restart uses.
- Show the stop and start order in the flow preview and the run log, and document the order in both manuals, the in-app help and the README.
- Explain in the wizard, manuals and help that a custom order replaces the label priority groups including their pauses, stops more slowly than the single call, and does not wait for Docker health checks or application readiness.

## 2026.10.30.1734

### Compact completed maintenance results (#666)

- Place desktop maintenance actions in two separated columns with aligned, stationary Start buttons. Bound result areas to the shared workspace so expanded logs scroll inside their action instead of pushing Compact below the panel. Preserve readable stacked layouts and outer scrolling on short/narrow windows.
- Cover results arriving after the initial compact overview, mixed old/new detail records, all four expanded logs, warning/error/running states and narrow/short layouts in both languages. Existing action routing, confirmations and guards remain unchanged.

### Refresh repository job links on return (#664)

- Invalidate lifecycle snapshots when repository/job data is refreshed and reload the expanded repository regardless of its selected tab. Load archive and lifecycle details independently so archive reads do not delay current link information.
- Ignore superseded lifecycle responses and errors. Preserve read-only previews, current-request error feedback and server-side removal/deletion validation.
- Exercise actual job deletion and page navigation in German and English, returning to overview, archives, management and collapsed cards. Cover stale success/error responses, new links and retry after a current request fails.

### Stable compact repository tabs (#662)

- Arrange key recovery, removal and deletion in visually separated columns on wide screens with bottom-aligned action buttons and compact linked-job context above. Keep the repository ID on one line with ellipsis and its full value in the title. Keep the last action visible within the overview-sized workspace for ordinary desktop content; longer and narrow-screen content remains scrollable.

- Derive one shared, viewport-bounded workspace height from the compact overview, retaining it across tab changes and asynchronous refreshes. Recalculate on resize, language change or explicit reopening.
- Fit archive panes and dynamic pagination inside that workspace; scroll longer content internally. Synchronize the active-tab marker on direct switches.
- Exercise the delayed first archive load and cached return to overview, all four tabs in both languages, responsive pagination and internal scrolling.

### Compact repository overview and explicit statistics (#660)

- Scroll explicitly expanded repository cards into view when needed, respecting reduced motion and retaining keyboard focus. Background refreshes do not scroll.
- Let the overview use its own compact height, with smaller statistics and two-column maintenance summaries on wide displays. Archive and maintenance tabs retain their reserved pane geometry.
- Move the renamed statistics refresh action and fetch timestamp beside the statistics; keep the timestamp visible when automatic refresh is disabled. Fetch the newest archive's file count with Borg info --last 1 and preserve unknown counts rather than using chunk totals.
- Widen the archive-name column and use single-line ellipsis with the full name available on hover and in the opened archive. Document behavior in German and English.

### Discoverable archive pages and location links (#658)

- Place synchronized archive range and paging controls above and below the left archive list, retaining stable panes and keyboard focus during paging. Partition loaded archives by measured row heights and responsive pane height; preserve the first visible archive on resize.
- Apply Dashboard job-location selection after switching out of job groups so the first visit with an empty job cache preserves USB and other locations. Remove the redundant action from the locations heading.
- Cover 14-archive paging in short bilingual browser views and real job-group workspace navigation with cold job caches. Update German and English help.

### Database path feedback and live test dumps (#656)

- Accept trailing separators in database storage directories and safely create nested missing directories during explicit exports. Listing and profile saving remain read-only; uncreated storage is a neutral initial state while mount/access failures remain visible.
- Return safe field metadata, focus invalid fields and show persistent inline feedback through the production message helper. Simplify input/action text and move technical credential details out of the main form.
- Show test-dump phase, current database, elapsed time and streamed original/compressed byte counts. Throttle callbacks and keep live measurements in memory instead of repeatedly writing boot-storage status; preserve cancellation and final durable outcomes.
- Exercise real HTTP profile validation in a bilingual browser, shared production feedback, nested-directory guards, stream counters and in-memory operation status.

### Clear profile save workflow (#654)

- Show database and storage profile guidance, pending/saving/saved states and save errors beside the edited form. Explicitly label database discovery as saving the connection and loading database names; identify new profiles as not saved yet.
- Compare actual editable values to saved baselines, block duplicate saves and edits during persistence, and acknowledge database saves directly from the returned profile. Resolve pending settings before switching areas so stale dirty state is not attributed to another profile.
- Preserve drafts on failed writes and do not report ancillary refresh failures as failed persistence. Cover database and all four storage profile types, successful/failed writes, reverts, discard cancellation/confirmation and bilingual browser rendering.

### Normal Unraid database dump permissions (#652, #596)

- Accept existing dump roots and retained runs with ordinary Unraid ownership/modes, including nobody:users and 0777. Preserve existing permissions; create run directories with 0755 and dumps/manifests with 0644 while credentials and control records remain private.
- Pin each live run directory independently of its writable parent and preserve Borg archive paths through private descriptor aliases. Reject linked artifacts and unexpected cleanup entries; retain mount, filesystem and free-space checks.
- Keep local-run listing read-only. Distinguish missing storage from an empty history, include the profile name and path in errors, and retain readable profiles when another location fails. Update German/English UI and manuals; no data migration is needed.

## 2026.10.30.0912

### Correlated Borg invocation logging (#648)

- Log the actual argument vector before managed create/prune/compact/check, version/info diagnostics and manual repository maintenance. Pair each invocation with its raw process exit code using a unique ID; distinguish startup failures, signals and diagnostic timeouts without changing job outcomes.
- Shell-quote display arguments, escape control characters and mask credentials, sensitive options, nested command values and known secret values. Never dump the process environment or alter execution arguments.
- Retain command/exit evidence in bounded maintenance details, including successful runs, and existing sanitized support exports. Document diagnostic limits in German and English.

### Live processing speed and mounted-source estimates (#646)

- Extend the existing Live metrics area with a rolling 30-second logical-byte processing rate, independent of network throughput and deduplicated storage statistics. Place measurements below a full-width progress bar and omit the last Borg update timestamp.
- Automatically start asynchronous GNU du source estimation for each managed backup, supporting mounted local/USB/SMB/SSH paths, literal excluded subtrees, overlapping roots and logical sparse-file sizes. Borg marker/pattern exclusions disable estimates rather than using mismatched semantics.
- Bound scans to five minutes, stop them on cancellation/create completion, discard partial failures, and expire stale rates/ETAs. Percent and ETA cover create only and never signal job success. Show progress immediately when each Borg process starts, including indeterminate maintenance progress before its first event.
- Cover real du scans, automatic estimation during real Borg create, cancellation, timeouts, counter resets and bilingual browser rendering. Physical Unraid mount/performance testing remains a maintainer check.

### Unassigned Devices backup sources (#639)

- Inspect exact source mount roots in the kernel mount table after Pre hooks. Skip the whole job for absent `/mnt/disks/<name>` and `/mnt/remotes/<name>` mounts, retaining the target location and preventing partial archives and maintenance.
- Share the read-only inspection with System Health: unavailable mounts are warnings; mounted missing paths, ambiguous mounts, escaping symlinks and inspection errors remain failures. Preserve Post-always cleanup and historical outcomes.
- Cover read-only mounts, leftover mount directories, mixed source failures, lifecycle ordering and bilingual status messages. Physical Unraid device verification remains a maintainer test.

### Repository management cards (#621)

- Stabilize archive/browser pane geometry across selection, folder contents, loading, errors, and close; keep pagination controls anchored on desktop and mobile.
- Apply the approved four-column card layout and Jobs typography; remove repository search and generic reachability badges, retain actionable notices, and label linked jobs and cached archive facts explicitly.

- Follow up on user testing: group cards by target, restore job/type icons and left disclosures, surface key-export warnings, and remove visible archive IDs while retaining guarded archive identity.
- Observe USB/SMB mounts from the kernel table without probing targets; treat unmounted targets as neutral and keep cached metrics separate from reachability.
- Retain bounded masked success output, enable verbose Check/Compact output, and parse zero-byte reclamation.

- Replace the repository picker/sidebar with registry-backed cards and exact storage-target filters; retain unassigned and shared repositories.
- Share intrinsic panel height across all four detail tabs, keep inactive panels inert, paginate loaded archives, and preserve action routing and safety confirmations.
- Use subtle status symbols and normal-weight result text; expose maintenance scope and distinguish missing Compact amounts from reported zero.
- Update German/English help and add real-browser regression coverage for navigation, panel geometry, archive actions, maintenance states, and lifecycle/key recovery blockers.

## 2026.10.27.2031

### Dashboard resource monitoring (#602)

- Label expanded charts with current values, five unit-aware Y-axis ticks and timestamped sample readouts. Support pointer/touch and keyboard inspection, preserve keyboard focus across live refresh, and keep missing values distinct from zero.

- Match the approved graph styling with wider sparklines, a fading area below each contiguous segment, rounded line joins and subtle expanded-chart guides. Preserve fixed scales, real sample coordinates and missing-data gaps.

- Add shared, read-only host CPU/MemAvailable sampling and protected restore-test cgroup CPU/RAM measurements, matching groups to live lock owners. Keep ten minutes in memory and thin transferred trends; never invoke Borg or alter limits.
- Add a bilingual, responsive dashboard card with independent 2-second active / 10-second idle polling, visibility cancellation, explicit unavailable states and expandable history.
- Document host CPU normalization, cache accounting, monitored reserve semantics, and that backup/Browse & Restore are outside restore-test memory enforcement. Browser memory follow-up: #603.

## 2026.10.26.1618

### Bounded restore-test memory and retained evidence (#599)

- Retain the cgroup with an acknowledged idle keeper until final memory counters have been read. This closes the confirmed race with Unraid removing empty cgroups immediately after worker exit. Only the keeper is OOM-exempt; worker/Borg remain eligible, and keeper startup failure or unexpected exit fails closed. Pipe EOF ends the keeper if the supervisor dies. Log final OOM counters and cover readiness, EOF, failure cleanup and an empty-group reaper; real kernel tests remain opt-in.

- Validate cleanup interfaces before launching protected tests. Accept an already removed cgroup during cleanup only; missing final memory counters still fail verification. Preserve the original memory/supervision failure when cleanup also fails. Covers the Unraid test-channel report of a missing cgroup after a successful worker run.
- Stream archive JSON-lines into a bounded uniform reservoir; keep exact regular-file counts, existing size thresholds, file limits and complete-archive L2 verification. Stream L3 hashing and concurrently drain bounded stderr; kill subprocess groups on timeouts.
- Add cgroup v2 worker supervision with a default 2048 MiB combined memory budget and 1024 MiB monitored host reserve. Serialize protected tests, fail closed when enforcement is unavailable, and publish final reports only after the supervisor accepts worker completion. Preserve repository locks and SMB cleanup in the supervisor.
- Retain per-run reports and associated log paths while preserving the latest-result files consumed by status/notifications. Show retained runs in the report screen. Preserve the existing previous report before replacement, including unreadable legacy bytes.
- Report full dry-run timeouts and metadata failures as failed verification; never substitute an unverified sample for completed file coverage. Document compatibility requirements and explicit protection opt-out in both languages.

## 2026.10.24.1534

### Online database engines and metadata housekeeping (#593)

- Support only MariaDB, MySQL and PostgreSQL online exports. Keep MySQL/InnoDB native dumps and reject nontransactional tables. Remove MongoDB, Redis and SQLite from exports, settings and the managed script catalog.
- Preserve retired test profiles, Secrets and dumps. Show a Settings notice, keep configuration transfer intact, and fail jobs referencing unavailable profiles without blocking supported profiles.
- Show three managed Bash database helpers and four editable templates. Replace the remaining native browser confirmation when leaving unsaved database settings with the application dialog.
- Remove only confirmed terminal operation/test metadata after 30 days; preserve unresolved records and clean only linked discovery remnants. Dumps, Secrets and archives remain untouched.

### Integrated Docker database backups (#591)

- Replace native database confirmations with shared Settings dialogs for profile deletion, draft discard and local cleanup. Include the exact cleanup path and explain the cross-profile local dump list.

- Remove UUID suffixes from new dump directories and database-job archive names; fail on collisions without overwriting existing data. Retain legacy directory recognition and archive selection. Use readable versioned secret filenames with profile/connection metadata; show the current file in Settings and include both formats in encrypted Secrets transfer. Add resumable startup migration database_secret_names_v1 with profile snapshots and secret-free audit events, preserving original secrets for old configuration exports.

- Remove the six-step workflow wrap limit and responsive row breaks. Keep a continuous, keyboard-focusable horizontal timeline with readable minimum step widths and local overflow on narrow cards.

- Include database_backup in the job workflow and active-phase fallback so exports appear before Docker shutdown, with live duration and persisted outcomes. Match template/managed selector cards and detail tabs to the Own scripts content surface. Cover active/final database states, hook visibility and browser theme consistency.

- Use a compact script dropdown and full-width Description/Source code tabs. Preserve own drafts and ignore stale source responses. Split wizard folder/database profile selection into counted tabs with bounded scrollable lists and wrapped paths/profile details.

- Match script card headings to neutral Settings/Prometheus styling and remove MariaDB/PostgreSQL hook templates from the allowlisted UI catalog. Keep both managed database helpers and existing user copies unchanged.

- Add accented script description/source cards and specific bilingual prerequisites, configuration and failure behavior for all eight catalog entries. Name new dump directories after profile and server-local timestamp/offset. Stream native exports through bounded host-side gzip, record compressed/original sizes, and retain listing/cleanup compatibility with uncompressed UUID runs. Document decompression before restore.

- Separate custom scripts, six practical templates and the two managed database helpers in Settings. Add an admin-only allowlisted source catalog, syntax-highlighted read-only viewer, and explicit template-to-draft copying. Internal Python, service, restore and notification scripts are not exposed. Document and structure database helpers; replace container text entry with a native selector.

- Accept normal Unraid pool ownership/modes without modifying them; require only the dump directory to be private. Anchor exports, Borg input/readback and cleanup to held directory descriptors, reject symlink components and unsupported backing filesystems, and report distinct storage diagnostics. New database archive entries use the manifest's stable `archive_directory` instead of process descriptor paths.

- Simplify setup with managed versioned Secrets, native database discovery and explicit checkbox selection. Match Settings cards and expose shipped helpers read-only under Scripts. Preserve existing credential references; include managed files in encrypted Secrets exports.

- Add credential-reference profiles, bundled managed exporters, asynchronous admin checks/dumps/cleanup, and job wizard integration for MariaDB and PostgreSQL.
- Coordinate exports with existing Docker resource locks; journal owned process groups for cancellation/restart reconciliation. Stage private per-run files, reject overlapping ordinary sources, and verify required artifacts by streaming them back from Borg.
- Preserve database profile references through configuration transfer and keep existing jobs unchanged. Add bilingual setup/restore guidance and Docker/Borg restore tests; real Unraid fresh-install/upgrade acceptance remains a maintainer test.

### Dashboard summaries and expandable job details (#589)

- Count latest backup outcomes independently from overdue state and summarize restore evidence against jobs with a test plan. Keep unplanned and unknown restore states explicit.
- Add actionable error, warning, skip and overdue entries linked to expandable job rows. Retain location grouping, existing icons, archive names, group schedules and all storage/check/restore facts without changing API data or scheduling policies. Preserve disclosures and keyboard focus across refreshes.

## 2026.10.23.1054

### Shared notification template editor (#584)

- Render the complete notification description in the Unraid sidebar using escaped HTML and explicit breaks, avoiding multiline INI truncation. Supply original newline-encoded text to Bash notification agents through a process-local startup adapter, restore inherited startup settings, and omit the long-message argument to prevent Discord duplicates. Keep severity under `-i` and preserve email/Apprise text. Native INI/API/Markdown/sanitizer rendering and official Discord delivery are checked offline.

- Start unconfigured events with editable localized examples and render the exact title/message inputs in the preview. Save applies the displayed templates; existing texts, token names and values remain untranslated. Explicit original-default selections survive save/reload.

- Centralize placeholder meanings, event-specific sample values and cursor insertion above the event selector. Retain all event drafts when switching or redrawing the editor.
- Align title/message editors with their previews and highlight escaped substituted values. Localized example titles/messages use tokens for all five events; empty fields still use existing runtime defaults.

### Custom backup notification texts (#582)

- Add a Notification texts card under Settings > Notifications that replaces title and message of backup success, warning, failure, skip and overdue notifications for Unraid, email and Apprise, with placeholders and a preview based on backend sample values.
- Apply custom texts once in send_event() before channel routing. Empty fields and empty results keep the default text, unknown placeholders stay unchanged, and store or render errors never block delivery.
- Validate texts before any settings write. Store them in config/notification-templates.json with owner-only atomic writes only when they change, and include the store in support bundles.

## 2026.10.22.1457

### Stable live workflow updates (#579)

- Reconcile job-card DOM nodes in place to preserve running animations, progress elements and focused controls.
- Load final reports before replacing the live workflow, serialize polls and discard stale refresh responses.
- Put create counters on separate lines and distinguish stopped/started service counts in German and English.

### Handle VM shutdown failures (#541)

- Explain why a VM backup could not start and recover VMs already stopped when another VM fails to shut down.
- Add an optional wizard setting to force off VMs after the shutdown timeout, with a clear data-loss warning. It stays off for existing jobs.
- Keep unresolved shutdowns and failed restarts visible for manual checking.

### Fix backup schedules and overdue warnings (#547)

- Custom schedules, such as Monday/Wednesday/Friday, no longer lose days when opened and saved.
- The next backup time updates immediately when switching between schedule options.
- Changing or re-enabling a schedule no longer causes false overdue warnings for times before the change. Genuinely missed backups are still reported.
- Settings now show if a changed schedule could not be applied, so users know it needs attention.

## 2026.10.18.1217

### Edit shared job scripts from job groups (#573)

- Show current Pre/Post assignments and Post conditions in group overview and settings; edit the original job through an admin-only dialog with explicit shared scope.
- Validate script references and reject stale assignments under the shared inventory lock. Update only hooks and the job timestamp, preserving other settings, schedules, group definitions and active script snapshots.
- Document separate job/group saves and the effect on not-yet-started group members in German and English.

## 2026.10.17.1802

### Sequential job groups (#570)

- Reference existing jobs by stable ID in ordered groups with independent schedules and stop/continue policies. Reuse the ordinary runner through full process completion, retaining existing resource locks and hook behavior.
- Persist run snapshots, reject duplicate group starts, retain a child-inherited group guard, and mark lost coordinators interrupted without replay.
- Add membership links, group execution/editor views, run-pinned themed logs, per-job history/report context and group-start reminders. Preserve individual schedules.
- Include complete groups in v5 job exports and remap imported references; report incomplete selections. Add bilingual usage guidance and focused process, API, UI and transfer tests.

## 2026.10.11.1525

### Documentation and release preparation (#560, #557, #563, #565)

- Refresh the English/German manuals and offline help, including first-backup and recovery guidance, current screenshots, permissions, export limits, and the actual scope of restore-test evidence. Keep desktop Help navigation stationary and preserve headers when switching documents. (#560)
- Add configurable, importable Bash examples for source/free-space checks, Wake-on-LAN, MariaDB/PostgreSQL exports, and a Post webhook, with bilingual instructions and focused tests. The examples are included in the offline documentation package. (#557)
- Update the repository README with the v7 feature video, current screenshots, Pre/Post workflows, early workload recovery, restore scheduling, and Grafana monitoring. (#563)
- Prepare a combined test candidate after the documentation PRs merged. The previous 2026.10.11.1325 candidate predates the practical templates; stable promotion requires a new package whose deployable source matches the merged main branch. (#565)

### Bilingual documentation and offline help audit (#560)

- Bound the desktop Help workspace to the viewport and give the document and table of contents independent scroll areas. Keep navigation/search stationary, support keyboard scrolling and reset the reading pane on document changes.

- Start help views and companion documents at the page header without focusing the search field. Preserve explicit chapter jumps and prevent hidden help reloads from scrolling another page.

- Refresh all 50 existing bilingual PNGs, including eight numbered guides, and add lossless current feature captures. Add practical hook setup and a Grafana main-dashboard example with explicit synthetic-data provenance. Verify a real UI backup, both hooks, an L2 test and a 14-file restore.

- Add task-oriented entry paths, first-backup/restore tutorial, disaster recovery, permissions, export formats and source-verified restore-test limitations in both languages. Preserve menu anchors and document screenshot provenance.
- Extend the restricted help renderer for tables, nested lists, Unicode/legacy anchors and bundled companion navigation. Package canonical companions and rewrite source-relative quick-help links for offline use.
- Replace stale text assertions with executed rendering, source/package link and safety-contract checks; record evidence and remaining Unraid validation in the documentation audit.

## 2026.10.09.1435

### Native Unraid widget freshness and contrast (#546)

- Export absolute backup and schedule times, render relative labels in the browser, and distinguish data update time from successful fetch time without periodic Borg calls or status scans. Mark elapsed cached schedules explicitly and retain evidence on failed or invalid fetches.
- Separate skipped runs from warnings, retain overdue warnings, and use accessible light/dark palettes selected from the actual Unraid background. Add refresh busy state and keyboard focus styling.
- Cover time changes, cache refresh failures, skipped/overdue classification and theme switching with script tests; document the event-driven cache in both manuals.

### Restart services before repository maintenance (#552)

- Recover Docker containers and VMs immediately after successful or warning-only archive creation, before prune, compact, and check. Preserve cleanup recovery for failed or cancelled creation.
- Share the existing recovery handling between early restart and final cleanup, including independent recovery attempts, persistent restart failures, and cancellation protection. Update the wizard flow preview and both manuals.

### General Pre/Post job scripts (#550)

- Add an admin-only, atomic Bash script inventory and syntax validation without execution.
- Persist central script references per job; snapshot both definitions at run start.
- Run Pre before mounts/prechecks, and Post after runtime recovery, maintenance and share cleanup; keep resource locks until completion.
- Bound script execution by timeout/cancellation and process-group cleanup; mask and limit log output.
- Record hook outcomes and archive-creation exit separately in history; final notifications include Post failures.
- Add a Settings script editor, wizard step 9, bilingual help and six manual test examples.
- Use the shared Settings card layout for the script editor and full-width history rows for optional script results without interrupting the existing detail grid.
- Show live script-to-job assignments including disabled jobs and Pre/Post conditions in a collapsed-by-default list with a job count. Disable deletion for referenced scripts in the editor.
- Bundle Prism core/Bash under MIT for offline highlighting, native textarea editing, line numbers and syntax-error navigation in both themes. (#550)
- Add unassigned duplicate/import drafts and validated .sh exports from editor values. Validate upload size, UTF-8 text, explicit Bash shebang and syntax server-side without executing or persisting imports. Preserve current drafts on import failure. (#550)
- Identify failed Pre/Post phases and script exit codes in History and completion logs. Explain when Pre prevented the backup from starting and distinguish job exit codes and final log outcomes. (#550)

## 2026.09.23.0926

### Restore archive filter options (#537)

- Add job, repository-wide and custom Borg glob modes to Browse & Restore. Keep historical job prefixes as the default and pass custom patterns unchanged, without adding a hyphen or wildcard.
- Reset archive/file selection and precheck on filter edits, discard stale list responses, and restore the job default when changing jobs or reopening the page. Document the modes in German and English.
- Use the neutral `documents-*` example and keep pattern guidance directly below the input field, with responsive two-column controls.
- Restrict the change to archive listing; backup naming, retention and stored job configuration are unchanged. No migration is required.

### Optional Prometheus metrics and Grafana dashboard (#534)

- Add an opt-in `/metrics` endpoint with a dedicated read-only bearer token, immediate disable/rotation/revocation, persistent mode-0600 settings and admin-only configuration.
- Collect backup, repository, restore-verification and runtime gauges from existing local data with a 60-second in-memory cache. Avoid Borg calls, repository probes and inventory writes; expose missing evidence, collector failures and snapshot timestamps.
- Add a German/English Integrations settings area, copyable scrape configuration, an importable Grafana dashboard and setup documentation. Keep metric credentials out of normal settings responses and configuration transfers.
- Adopt the approved V4 dashboard as the bundled template: embedded plugin icon, active-job names near the top, equal-sized per-job cards, storage-efficiency panels and consolidated backup/restore tables followed by repository inventory. Preserve the standard dashboard UID and download URL, explain snapshot freshness and distinguish unavailable activity data from idle jobs.

## 2026.09.17.2204

### Restore-test calendar schedules and repository exclusion (#493)

- Store optional per-job cron expressions in restore_test_policy and render authenticated per-job triggers alongside existing backup/global restore schedules. Preserve legacy intervals and existing execution times without inventing an upgrade default. Expose installed-trigger status and next start separately from verification freshness.
- Align calendar reminder due dates, plan overdue flags and report freshness with evidence validity. Preserve reminder throttling, failed-test eligibility and prior evidence after a skipped run.
- Use configured levels/intervals in legacy scheduled batches and bypass interval gating for calendar runs. Track individual restore tests separately so independent repositories can run concurrently.
- Hold the shared repository/SMB locks throughout testing and cleanup; serialize lock acquisition/recovery to close simultaneous-start races. Preserve verification evidence on a busy skip, record a separate skip report, and persist backup resource conflicts in normal history.
- Clarify that global restore-test base settings belong to existing batch/interval tests, while fixed schedules and verification settings belong to each job; localize the all-locations option.
- Show the next planned restore test separately from the evidence deadline in notification-reminder diagnostics; retain deadline-based reminder eligibility.
- Localize native planning-dialog validation in the selected plugin language, including missing/invalid time, month day and evidence validity; clear custom errors when the user edits a field.
- Add a bilingual planning dialog and document calendar, conflict and upgrade behavior. Use compact German/English table labels and keep schedule, status, location and timestamp cells on one line; narrower views scroll horizontally.

## 2026.09.17.1618

### Persistent Borg security state (#498)

- Share a canonical BORG_SECURITY_DIR below the configured plugin configuration root across backups, repository operations, maintenance, restore and restore tests.
- Adopt existing Borg security records through the audited borg_security_v1 startup migration, preserving snapshots, nonce/manifest records and existing destination files. Resume interrupted copies from the snapshot; block conflicting state instead of overwriting it.
- Recover missing state for explicitly unencrypted managed repositories without a manual info refresh; remove inherited blanket acknowledgements. Log the active security path in backup logs.

### History job filter locations (#529)

- Include job locations in History filter metadata and display localized name/location labels. Preserve UUID-based filtering and selection during refresh and language changes.

## 2026.09.16.1126

### Cache pool restore destinations (#527)

- Accept explicitly configured /mnt/cache roots and subfolders consistently in settings, configuration validation and restore runtime. Keep the default and existing target roots unchanged, retain destination access and containment checks, and document cache-pool setup in both manuals.

### Restore status and write reduction (#525)

- Keep zero file/folder counts visible, use shared badge state colors and mark step 5 complete after a successful restore or simulation. Reset completion styling for new runs and keep failures/skips distinct.
- Replace per-file Browse & Restore live output with phase, elapsed time, destination and mode details, including the staging directory and reconnect status.
- Run Borg extract without --list and keep bounded diagnostics in memory; persist lifecycle transitions instead of rewriting restore-runs.json for each line.
- Count published files, directories, links and other entries during the existing stage validation walk. Preserve counts in history, exclude skipped selections and synthetic parents, and avoid claiming complete counts for failed or simulated restores.
- Treat a terminal restore error payload as a completed poll result instead of repeatedly retrying it as a transport error.

## 2026.09.15.1531

### Stable page layout for action feedback (#523)

- Keep Restore Tests plan actions in a fixed two-column button group in both languages. Show busy state only on the requested action, disable both actions while pending, and use the shared feedback with the job display name instead of inserting timestamps or errors into table rows.
- Route page action feedback through the shared message helper, including dashboard, jobs, reports, restore and settings subpages. Render a fixed, dismissible panel with localized severity and accessible announcements; preserve line breaks and bound long message height.
- Keep one current page message. Automatically dismiss information/success after at least 5 seconds and warnings after at least 12 seconds, extending long texts to at most 30 seconds. Pause the remaining time during hover, keyboard focus or a hidden browser tab. Errors have no timer. Cancel stale timers/listeners on dismissal, replacement and navigation; ignore late hidden-page results. Keep modal validation and contextual empty/system states inline. Move restore action feedback outside individual steps so errors from browsing and history remain visible.

### Browse & Restore selection (#521)

- Simplify steps 3-5: keep direct path entry optional, replace selection cards with a collapsible searchable table, summarize selection in the target step and explain conflict behavior. Compact the review and confirmation area, refresh dynamic language text, and keep keyboard focus after selection changes.
- Add an expandable directory tree with lazy loading and automatic navigation through single-directory chains on first archive opening. Keep expanded branches and discard stale tree responses after source changes.
- Add direct archive-folder navigation, a current-folder name filter and persistent checkbox selection across folders, with source-to-target mapping before confirmation.
- List every verified selection, destination and planned action in the technical precheck. Separate metadata validation from the subsequently confirmed dry run or restore; show selection counts instead of a synthetic extraction exit code. Resolve the actual destination mount with findmnt and show an unknown value when lookup fails.
- Show a restore-plan table below the three review cards, with archive source, planned action and destination path. Distinguish skipped entries, timestamp renaming, replacement, directory merging and simulation.
- Normalize overlapping selections, preserve paths below the common parent and extract literal file/folder paths in one Borg invocation under the existing repository lock. Stage output on the target filesystem; retain per-selection conflict handling and single-directory behavior.
- Persist selected paths and destinations in restore history. Honor the existing simulation control during extraction and label simulations explicitly. Keep old single-path API callers and history readable without migration.

### Recognize UUID migration recovery snapshots (#519)

- Associate existing job-ID and job-settings snapshots with their exact journal run, directory, timestamp and completion state. Read the same configuration directory as the migration writers, including configurations ending in scripts.
- Keep the existing retention policy, protect missing or conflicting journals and incomplete runs, and skip symbolic snapshot directories. Display retained snapshots separately from deletion candidates and protected snapshots in German and English.
- No migration, snapshot rename, journal rewrite or automatic cleanup is introduced; original recovery files remain unchanged until an explicit cleanup removes an eligible old snapshot.

## 2026.09.15.1019

### Consistent USB storage checks for mount roots and subdirectories (#516)

- Share one read-only kernel mount-table and directory-access check between USB profile status and backup startup. Accept mount roots and existing nested directories without rewriting profiles, repository paths or job identities.
- Reject system/RAM filesystem fallbacks, path-prefix collisions, symlink escapes, missing directories and non-writable storage. Preserve explicit access failures before Docker/VM changes or Borg access; do not create write probes.
- Clarify the USB storage-path label in German and English. Include the configured path, detected mount and result in backup logs and show the detected mount or a specific failure in profile status.
- Cover both callers, mount-table parsing, common USB filesystems, missing/read-only storage and EIO/ENODEV/EACCES with regression tests. Unraid hardware verification is required before stable promotion.

## 2026.09.13.1711

### Consistent repository archive counts (#512)

- Use the archive-list total for the repository tab, overview and list, including zero and limited lists. Keep stored repository info as the initial fallback without modifying its timestamps, metrics or persistent data.
- Reload the visible archive list when refreshing Repositories. Invalidate its cached inventory after repository-info refresh and maintenance, avoid a duplicate reload after archive deletion, and reject superseded archive responses. Failed refreshes retain the last known count and remain retryable.

### Job retention and exclusions (#459, #469, #470)

- Give exclusions their own third wizard step after sources and target. Show path, marker and managed-file controls together without an accordion, retain the shared modal size across nine steps, and route validation and runtime-step skipping to the updated positions.
- Make policy information buttons legible with one high-contrast circle and a distinct information glyph. Align retention labels, inputs and hints across columns, including the interval field. Present active rules in a table and explain backup-day counts, additive time windows, last-X and keep-all with concrete German/English examples.
- Use one normalized retention policy for wizard saves, imports, backup execution and manual repository prune. Add tiered hourly/within rules, last-X and keep-all modes. Inactive modes do not supply Borg options. Reject empty policies and time-window-only policies; require an explicit count rule without silently inserting a fallback.
- Explain the current mode and deletion consequences in German/English info dialogs. Keep wizard height and entered values unchanged. Maintenance logs show the current-prefix filter and effective prune arguments together once, without a duplicate policy line; keep-all logs why prune is disabled while preserving compact and due checks.
- Store validated case-sensitive marker names and a bounded UTF-8 exclusion file owned by the job. Hold the inventory lock during changes and loading; run with a private temporary snapshot, validate digests, clean unreferenced copies and exclude uploaded contents from support bundles.
- Include managed exclusion bytes in job transfers. Use bundle v4 when extended rules are present, preserving imports of supported v3 UUID bundles. No job migration or stable artifacts are introduced.

### Bundled Apprise 1.13.1 (#269)

- Update the complete hash-pinned base dependency lock and license versions. Runtime installation on Unraid remains offline, with unchanged-bundle extraction skipped.
- Preserve the agreed base-package scope: 141 available providers, up from 137. Add Pinglet, Trigv, Pingram, Signalgrid and Lauther; upstream retired NotificationAPI. Optional provider dependencies and release tracking remain separate follow-up work in #269.
- Detect retired NotificationAPI schemes at read/validation/delivery time, show German/English reconfiguration guidance, and preserve profile metadata and secret files. No migration or automatic credential conversion is performed.
- Keep provider URL/exception details out of logs and API failures. Check the real vendor runtime, complete available-provider metadata, mocked HTTP/SMTP delivery, timeouts, profile preservation and queue isolation. Exercise the generated installer for upgrade, reinstall and corrupt-bundle rejection.

## 2026.09.12.0054

### Matching categorized Unraid release notes (#505)

- Group issue fragments under Migration and compatibility, Bug Fixes, Security (when needed) and Improvements, preserving Markdown headings, blank lines and nested bullets.
- Rewrite the Job-ID candidate notes as concise English user-facing changes, retain migration/export notices and issue references, and keep technical history here.
- Distinguish exact version delimiters from Markdown section headings during replacement, stable promotion and provenance verification. Test and stable retain the exact same tested version block.

### USB mount preflight and access failures (#502)

- Require a real mount point as well as a directory and write access before a USB backup proceeds. An existing unmounted directory now follows the existing USB-not-mounted skip path; missing and non-writable targets keep their skipped outcome.
- Inspect the path with `stat()` so I/O errors are retained. Report USB access failures as `usb_mount_access_failed`, with the path and OS error in the existing log, status, lifecycle event and failure notification. The scriptless runner exits cleanly with code 2 before Docker/VM changes and Borg create/maintenance.
- Avoid repository-size and check-state queries during finalization of this USB preflight failure. Keep status persistence and lock cleanup; do not add write probes, automatic mounts, device monitoring or migrations.
- Add focused tests for missing/unmounted/read-only targets, EIO/ENODEV at each preflight stage, passing mounted targets, failure reporting and runner resource release. Actual Unraid hardware verification remains pending.

### External Job-ID tester follow-up (#499, #500, #501)

- #499: Refresh the selected job and archive list when returning to Browse & Restore. Discard stale file selections, confirmations and precheck results on source changes; ignore late responses from the previous source.
- #500: Report a missing Borg archive as an actionable API error with German/English guidance. Clear failed file-list loading states and invalid selections, including network and malformed-response failures, so users can reselect or retry without restarting the service.
- #501: Use a repository-qualified check marker for new jobs and when an existing job changes repository. Preserve existing markers for unchanged jobs and renames. Keep the cache directory and old markers intact; returning to a legacy repository can require one fresh check before its qualified marker is available.
- Continue in PR #494 with separate issue-linked commits. No new migration, archive movement, retention change or repository-switch confirmation is introduced. External tester verification remains required before general release.

### Compatible SSH warning suppression on older Unraid versions (#496)

- Add `IgnoreUnknown=WarnWeakCrypto` before `WarnWeakCrypto=no` in the shared Borg SSH transport. Older clients can ignore this specific unsupported setting; newer clients retain warning suppression.
- Preserve existing command-line ignore lists and their position when normalizing custom SSH commands. Keep identity selection, keepalives and other transport settings unchanged; do not introduce an Unraid-version branch or a blanket unknown-option exemption.
- Lower the Community Apps minimum version to Unraid 6.12.5 and align the German/English requirements. Python 3.10 or newer remains required through the separate Python plugin.
- Include the fix on the existing #486 branch and PR #494 at the maintainer's request. SSH-profile backup verification on older and current Unraid installations remains required before general release.

### Reduce unnecessary idle and navigation writes (#497)

- Keep unchanged notification queues untouched during background checks, including missing/empty queues and retries that are not yet due. Preserve locked claims, enqueueing, delivery results and retry persistence.
- Inspect inventory-lock permissions before changing them. Existing private locks no longer receive redundant chmod calls; incorrect permissions are still corrected and failed acquisitions close their file descriptor.
- Make setup-status validation inspect existing data directories, permissions and backing mounts without creating directories or write-test files. Setup and runtime initialization retain their actual write probe; missing or unavailable storage still prevents readiness.
- Extend the read-only storage check to restore archive/file lists, repository statistics, target-directory browsing and restore-state queries. Backup, restore, check and download actions keep their actual write probe.
- Route service Python bytecode and inherited child-process caches to the private RAM directory `/run/borg-backup-ui/pycache`. Reuse the cache across service restarts; let Unraid clear it at reboot. If the optional directory cannot be prepared, disable bytecode writes for that run without falling back to USB. No fixed RAM allocation or job-data relocation is introduced.
- Maintainer captures on 2026-09-09 confirmed zero idle/UI queue replacements and zero redundant inventory chmod events in five-minute/ten-minute measurements. The ten remaining restore probes and ten one-off Python cache writes motivated the focused follow-up above; repeat those checks with the updated candidate.
- Continue on the #486 branch and PR #494 as requested by the maintainer, with a dedicated #497 commit and release-note fragment. Notification/authentication storage locations and login/session behavior remain unchanged.
- Verify idle writes again on Unraid using the existing five-minute idle and ten-minute UI capture procedure. Local regression checks do not replace measurement on the boot USB device.

### Explicit job settings and supported export formats (#495)

- Continue with #486 in PR #494 as explicitly approved by the maintainer; #447 remains frozen.
- Register `job_settings_v1` after `job_ids_v1`. Snapshot original job metadata, materialize effective compression/retention and automatic appearance, preserve other fields, and remove obsolete job type fields in schema 5. Audit and resume interrupted writes without changing explicit values.
- Read saved settings in the Wizard and runner. Use a neutral archive icon for new jobs without an explicit selection; retain migrated theme colors exactly.
- Accept job bundle v3, encrypted job bundle v3 and profile export v2. Check inner formats and required job fields before preview/import writes; retain the existing authenticated encryption envelope. Old exports are deliberately not converted during import.
- Keep unresolved historical files without synthetic job identities, reassignment or cleanup. Current job calculations use only matching UUIDs.
- Remove the restore-test type rule and its settings input. Use the existing archive-size threshold; sample regular files across the archive, cap the target coverage by the configured file limits, and report file-based coverage. A successful full-archive dry-run reports full file coverage.
- Document the need for fresh job AND profile exports in German and English, including a forum announcement draft; Borg archives are unaffected.

## 2026.09.05.1319

### File activity log performance (#463)

- Capture stdout and stderr directly in a RAM-backed runtime file only for jobs with file activity enabled, avoiding an unbounded API-process line buffer and writes into backed-up log directories during the run.
- Retain the complete log only after the runner exits, using an independent supervisor that survives a WebUI restart. Preserve cursor identity across the copy, release RAM after successful persistence, and keep a downloadable RAM copy with a visible error if saving fails. History/status references point at the final path.
- Preserve the existing API line counter with one independent blockwise reader, including a final line without a newline.
- Preserve the effective option for manual and scheduled runs and in resource locks used after an API restart.
- Load bounded UTF-8 file windows on demand, retaining at most three windows in the live view. Serialized requests provide backpressure; earlier output stays accessible in the complete file.
- Add bounded streaming downloads and stale-response cancellation. Existing compact logs continue to use the original SSE viewer.
- Coalesce small live updates into bounded blocks before evicting older output, keeping the viewport filled after burst output slows down. Remove the in-panel search and use theme colors for the navigation toolbar.
- Preserve live following across delayed programmatic scroll events, cursor catch-up, background tabs, and job-grid refreshes. Track the actual restored scroll position instead of suppressing all scroll events for one animation frame, and label previous/next section navigation explicitly.
- Show a warning badge for activity runs that the runner completed with Borg exit code 1; preserve failure, skip, and cancellation states.
- Cover a million-line round trip, Unicode boundaries, search boundaries, run recovery, direct process capture, access control, and UI navigation races.

## 2026.09.04.1114

### Clarify Borg retention semantics in the Job Wizard (#458)

- Clarified in the Job Wizard and both manuals that Borg retention values count time periods rather than archives per period.
- Added the effective retention policy to the flow preview and made Repository Maintenance describe the maximum restore points per period.
- Rejected retention policies where daily, weekly, monthly and yearly values are all zero, while keeping zero valid for individual tiers.

## 2026.08.10.1229

### Clarify archive source path wording in restore wizard (#389)

- Renamed the read-only restore source field to Archive path, removed its required-field marker and added the selected repository and archive as separate context in the target step.

## 2026.08.06.0120

### Detect browser language and default to English (#370)

- Added first-use browser language detection for German and English, with English as the default for unsupported or unknown browser languages.
- Changed user-visible plugin install and service startup messages to English for international Unraid users.

### Stop adding Borg Backup UI autostart to go file (#368)

- Stopped adding a persistent Borg Backup UI autostart block to `/boot/config/go`; updates now remove the old block while keeping service startup in the plugin flow.

### Update bundled BorgBackup to 1.4.5 (#365)

- Updated the bundled BorgBackup 1.x stable binary from 1.4.4 to 1.4.5.

## 2026.07.24.1513

### Normalize Restore settings panel contrast (#292)

- Normalized nested Settings cards so the Restore settings tab uses the same redesigned card surface as the other settings areas in light and dark themes.

### Show reliable timestamps for backup.conf rollback snapshots (#291)

- Fixed Config Backups & Rollback so backup.conf snapshots are sorted and displayed by snapshot creation time instead of the copied source file modification time.
- Added metadata and filename fallback handling for older backup.conf snapshots, renamed the visible timestamp column to Created and clarified the German reason column as the snapshot trigger.
- Added a visible Config Backups & Rollback snapshot when `canonical_backup_conf_v1` rewrites backup.conf, using `canonical_backup_conf_v1 applied` as the trigger.

### Add repository info refresh controls and scheduled checks (#289)

- Added Repository settings for automatic repository info refresh, including enable/disable, interval and retry controls, worker status, next-run visibility and cached per-repository details.
- Replaced the hourly repository-info polling loop with a scheduled next-run worker so Borg info/list are not triggered merely to check whether work is due.
- Kept manual Repository Manager info refresh unchanged while the Settings status view reads only cached metadata and does not execute Borg commands.
- Moved the settings area to Operations > Repositories, grouped cached repository details by location and toned down the summary layout.
- Classified temporarily unavailable USB/SMB mount targets as warnings so they do not trigger the short failed-refresh retry interval.
- Refined the Repositories settings placement, worker status labels and grouped table layout, including display normalization for existing SMB/USB mount errors.
- Replaced the repository refresh enablement checkbox with an immediate-save switch.

### Mark required fields consistently in wizards and setup forms (#284)

- Added consistent required-field markers to the Job Wizard, Restore Wizard, Repository Manager, profile settings, Apprise profile editor, user creation and confirmation dialogs.
- Kept optional fields unmarked and wired conditional repository passphrase state so encryption `none` does not show a required passphrase marker.

### Remove SMB mount action from the job wizard (#283)

- Removed direct SMB mount controls from the Job Wizard so job creation only selects storage targets and repositories already present in the canonical inventory.
- Kept manual SMB mount and unmount actions in Settings > SMB Profiles, and left repository creation/import responsible for direct storage access when needed.
- Added a visible compatibility note to repository imports, explaining that Borg Backup UI uses the bundled Borg 1.4.x runtime and that existing repositories must be verified after import.
- Preserved backend SMB job mount metadata defaults for existing jobs and runtime execution while no longer exposing those controls during job creation.

### Improve weekly report layout before beta (#282)

- Improved the weekly HTML report layout before beta by grouping jobs by location, preferring user-facing job names and keeping archive names as secondary context.
- Added a weekly activity view that renders scheduled jobs as a seven-day status matrix and separates manual or unsupported custom-cron jobs from schedule-based missed-run evaluation.
- Limited the report header period and stale-run issues to the displayed seven-day report window, and kept manual jobs out of the issue summary.
- Replaced the duplicate seven-day run and success-rate columns in job details with a seven-day repository growth column while keeping file counts visible.

### Remove internal legacy migrations and native ntfy code before beta (#264)

- Removed the native ntfy API module, direct ntfy delivery client and native ntfy dispatch plumbing before the beta baseline.
- Renamed reusable notification message builders away from ntfy-specific names while keeping Apprise, mail, restore-test and reminder message formatting intact.
- Removed pre-beta native ntfy cutover and NTFY event migration modules and their native-only tests from the active codebase.
- Removed internal pre-beta data-model, repository, storage, restore-history, source-path and SMB-protocol migration modules from the beta startup baseline.
- Removed successful historical entries for retired pre-beta migrations from System Health & Migration while still showing failed, blocked or pending entries.
- Limited ordinary completed migration history for active/future migrations to the latest five entries while always keeping failed, blocked or pending entries visible.
- Documented the beta as the new initial supported state for notification and migration behavior.

## 2026.07.21.1712

### Complete Apprise delivery reliability, documentation, and regression coverage (#255)

- Added a durable background queue for Apprise event delivery so provider network calls no longer block backup, restore-test or reminder processing.
- Queued Apprise notifications keep per-profile retry/backoff settings, survive application restarts and write sanitized delivery status to `config/notification-deliveries.json`.
- System Health and support bundles now include sanitized Apprise delivery status without exporting queued notification bodies or provider secret URLs.

### Handle legacy SMB mount paths during canonical storage migration (#263)

- Fixed the canonical storage profile migration so legacy SMB profiles with invalid old mount paths are normalized to the managed `/mnt/borg-backup-ui/smb/<profile-key>` path instead of failing startup migration.

### Reduce Apprise install flash I/O and improve package install feedback (#262)

- Test and stable manifests now render a checksum-aware package installer that reuses a valid local package, skips reinstalling an already registered identical version and prints explicit progress messages before download or `upgradepkg`.
- Apprise is now packaged as a deterministic, SHA256-verified vendor bundle. The expanded `runtime/vendor` tree is no longer owned by the plugin package and is only refreshed on install when the Apprise version or bundle hash changes.

### Add Apprise notification profile management to the UI (#256)

- Added a dedicated Settings > Notifications area with Apprise profile overview, editor, duplication, enable/default state, event selection, validation, test delivery and deletion.
- Added searchable Apprise provider selection from the bundled runtime metadata while preserving the generic Apprise URL fallback.
- Compacted saved Apprise profile details outside edit mode and added dynamic provider URL templates and token hints from Apprise metadata for all providers.
- Added provider-specific URL field generation from Apprise templates. Non-secret URL fields and the selected template are stored with the profile, while password/token fields stay write-only and can be replaced during edits.
- Exposed all provider URL formats in the Apprise URL-format selector so ntfy password/token templates are selectable even when they appear after the compact help examples.
- Simplified saved Apprise profile summaries and suppressed duplicate provider labels when Apprise reports the same service name and schema.
- Enabled Apprise profiles to receive their selected backup, restore-test and overdue reminder events, using the profile display name as the notification title prefix.
- Added a startup cutover migration from native ntfy settings to an Apprise `ntfy` profile, removed native ntfy from the Settings UI and dropped native `NTFY_*` keys from the canonical backup configuration schema.
- Fixed migrated Apprise ntfy profiles so the editor reopens the matching URL format and provider fields instead of falling back to the first ntfy template.
- Removed the persistent ntfy migration hint from the Notifications settings area now that the cutover is handled automatically.
- Cleaned up notification event logging so delivered Apprise profile names are listed and the inactive native ntfy channel no longer appears in normal Apprise-only summaries.
- Updated German and English help/manual sections for the separate notification area and write-only Apprise URL secrets.

### Introduce the canonical Apprise notification profile model (#258)

- Added the canonical Apprise notification profile store with protected write-only URL secrets, atomic writes and cross-process locking.
- Added profile CRUD, validation, test delivery and provider discovery API helpers.
- Extended diagnostics to include sanitized Apprise profile metadata and permission checks for `.apprise-profile-*` secret files.

### Bundle Apprise and introduce the central notification adapter (#257)

- Added a hash-pinned Apprise dependency lock and package-build vendor step for `runtime/vendor` without runtime `pip` usage on Unraid.
- Introduced a provider-neutral Apprise adapter that loads only the bundled runtime, discovers supported providers and supports controlled validation/test delivery.
- Guarded provider discovery with a bounded timeout so Apprise provider metadata cannot block diagnostic or future UI flows indefinitely.

### Pre-publication: finalize settings storage and remove active backup.conf legacy key preservation (#143)

- Canonical global configuration ownership:
  - `backup.conf` now contains exactly the active global keys declared by the installed runtime schema.
  - Obsolete storage and repository settings are removed by the audited `canonical_backup_conf_v1` startup migration instead of remaining as inactive compatibility data.
  - `storages.json` and `repositories.json` are the sole runtime authorities for storage targets and Borg repositories; `settings.json` and persistent schema copies are no longer runtime inputs.
  - Settings writes, restore-test configuration and SMTP defaults now use the same version-owned schema and reject unsupported keys.
  - Migration snapshots, atomic writes, verification, rollback and maintenance-mode handling protect existing installations during the cutover.
  - Repository archive lists, background information refreshes, tests and maintenance now explicitly confirm access only for repository objects marked as unencrypted, while Borg's safety prompt remains active for unknown repositories.

## 2026.07.18.0057

### Report missing passphrase files clearly (#248)

- Restore tests now preserve repository encryption metadata and run repositories configured with `none` without a passphrase file.
- Encrypted repositories continue to require their configured passphrase file.

### Harden and streamline preflight, test-channel, and stable release workflow (#246)

- Bound the full preflight result to the exact pushed source commit.
- Build test packages from an exported staging tree with embedded provenance.
- Promote the exact tested package to stable without rebuilding it.
- Replaced mutable pending manifest notes with committed release-note fragments.
- Added a dedicated artifact-only preflight for stable release PRs.

### Enter maintenance mode after required migration failures (#216)

- Required startup migration failures now place the application in an explicit restricted maintenance mode instead of continuing normal processing.
- Repository reconciliation, schedule application, notification reminders and repository information refresh remain disabled until a later clean restart completes all migrations successfully.
- Operational and configuration-changing API requests return a clear maintenance response after normal authentication and role checks, while login, version, system health, migration diagnostics and support bundle creation remain available.
- A global bilingual UI notice identifies the failed migration and directs administrators to System Health & Migration; migration detection, application and runner failures are recorded without exposing secrets.
- Restricted navigation now keeps only Settings and Help available, replaces raw HTTP 503 states and endless loading indicators with a maintenance explanation, and marks the sidebar state as critical.
- System Health & Migration now shows the failed migration, failure phase, masked technical cause and prioritized recovery guidance while support bundle creation remains available.
- The startup registry now validates every migration detection and apply result, attributes contract violations to the exact migration phase, and blocks all later migrations after the first failure.
- Migration recovery documentation now distinguishes protected configuration snapshots from unsupported automatic plugin downgrades.

## 2026.07.16.1604

### Sanitize sensitive data in user manual screenshots (#242)

- Replaced the German and English user-manual screenshots with current light-theme captures from the present UI and restored the numbered guide callouts.
- Updated the manual to show the current Repositories workspace and removed the obsolete standalone Storage screenshot.
- Sanitized environment-specific SSH profile values in the packaged documentation assets.

### Cancel running jobs from the UI (#238)

- Running backup jobs can be cancelled cooperatively from the Jobs page. Active Borg processes receive SIGINT, Docker/VM stop phases finish before automatic recovery, and recovery failures remain visible as errors.
- The Jobs page keeps cancellation controls synchronized with the active backup phase and aligns running-job actions consistently without wrapping controls into unrelated columns.

### Show live log when a running restore test is detected (#239)

- Restore Tests now opens and reconnects the live log when a running test is detected during page load or refresh, not only after a conflicting start request.

### Rebuild bilingual in-app help and user manual (#236)

- Rebuilt the in-app help as a searchable bilingual operational guide with a generated table of contents, structured callouts and direct topic navigation.
- Expanded the German and English user manuals to cover the current menu order, roles, repositories, jobs, restore workflows, settings, troubleshooting, FAQ and operational best practices.
- Made the complete language-specific user manuals available offline inside the application alongside the concise quick help, with shared search and chapter navigation.
- Fixed help search chapter grouping so matching chapters and their navigation entries are visibly filtered instead of only updating the result count.
- Fixed a browser document-name collision that left the rendered help content empty after its table of contents had loaded.
- Added annotated guide images with numbered callouts plus a prioritized review of contextual-help and UI wording improvements.

## 2026.07.15.1415

### Replace unauthenticated secret export encryption with a versioned AEAD format (#231)

- New jobs, passphrase and profile-secret exports use a versioned authenticated encrypt-then-MAC envelope instead of unauthenticated AES-CBC alone.
- Wrong passwords, tampering and truncation are rejected before import data is written, without exposing cryptographic details or secrets.
- Failed preview attempts now show actionable password, integrity or format errors and invalidate any previously loaded preview and import payload.
- Existing AES-CBC exports remain explicitly importable as a visibly marked legacy format; every new export uses the authenticated format.

### Guarantee backup cleanup and lock release after recovery failures (#230)

- Backup finalization now attempts Docker recovery, VM recovery, status persistence and lock release independently, so one cleanup failure cannot skip the remaining safeguards.
- Runtime recovery failures force a failed backup result while preserving an original backup exception as the primary error.
- Cleanup diagnostics identify the failed phase without copying exception details that could contain credentials into the log.

### Add a read-only Homepage dashboard widget (#228)

- Added a dedicated read-only summary endpoint for Homepage dashboards with backup, restore-verification, overdue and active-run status.
- Homepage uses a separately managed widget token that cannot access the general Borg Backup UI API and is stored with restricted file permissions.
- Settings can create, rotate or revoke the widget token and provide a ready-to-copy Homepage Custom API configuration.
- Widget responses use local cached state only and omit repository paths, logs, raw errors, user data and secrets.

## 2026.07.14.1342

### Fix SMB profile protocol negotiation and mount diagnostics (#223)

- New and migrated SMB profiles use automatic modern SMB 2/3 protocol negotiation instead of forcing SMB 3.0.
- Administrators can still select SMB 3.1.1, 3.0, 2.1 or 2.0 explicitly; SMB1 is rejected and never used as an automatic fallback.
- SMB profile tests, backups, restores and restore tests now share the same protocol policy and provide actionable network, share, authentication, permission and protocol diagnostics without exposing credentials.

### Improve default theme and dark-mode contrast (#185)

- New users now follow the browser or operating-system theme instead of defaulting to dark mode.
- Existing explicit light, dark or system preferences remain unchanged.
- Secondary dark-theme text uses a WCAG-readable contrast token across shared UI components.

### Abort backups when required source paths are missing (#214)

- Backup runs now fail before Docker or VM shutdown and before Borg maintenance when any configured source path is missing.
- Failure status records include the stable `required_source_paths_missing` code and list every missing path with a corrective action.
- Existing USB, SMB and parity skip behavior remains unchanged.

### Wait for transient repository locks and document safe recovery (#218)

- Repository check, data verification, prune and compact now wait up to 30 seconds for transient Borg lock contention.
- Added a privacy-safe troubleshooting procedure for persistent repository locks without automatic lock removal.

### Track VM restart failures in runtime recovery (#215)

- VM restart recovery now validates only the VMs stopped by the current backup job.
- Failed VM restarts remain visible as open runtime-recovery entries and identify the affected VMs.

### Full project audit and remediation roadmap (#196)

- Static UI assets are now restricted to the resolved UI directory, including symlink and traversal containment checks.
- Job logs, restore-test logs, restore downloads and repository-check streams now use the central API authentication and role policy.
- Existing unreadable or malformed user stores fail closed with a service-unavailable response instead of reopening administrator bootstrap or disabling authentication.
- Added focused security regressions and a local user-store recovery procedure.

## 2026.07.13.2248

### Support source paths containing spaces (#206)

- Job source paths are now persisted and transported as JSON arrays, so spaces remain part of a path instead of being interpreted as separators.
- Added an audited, idempotent schema migration with a rollback backup for existing jobs and a clear failure state when a legacy value cannot be converted unambiguously.
- Job imports upgrade old source-path metadata only at the import boundary; normal Wizard, health and backup runtime paths no longer contain a legacy string fallback.

### Improve repository creation validation and Job Wizard editing/navigation (#205)

- Repository creation and import now classify local target paths before submission and return actionable conflict messages for existing Borg repositories, non-empty foreign directories, missing import targets and inaccessible paths.
- Failed repository creation restores or removes newly written passphrase material, and known `borg init` target conflicts no longer surface as generic internal server errors.
- Editing a backup job now preloads its enabled state and daily, weekly, monthly or custom schedule instead of showing misleading defaults; schedule persistence failures remain visible in the open Wizard.
- Previously validated Job Wizard steps are keyboard-accessible and can be selected directly without allowing required or conditional steps to be bypassed. The Repository Wizard remains sequential.

### Use consistent SSH keepalives and report interrupted repository operations (#208)

- Borg operations now use one shared SSH transport configuration across backups, repository maintenance, restores and restore tests.
- SSH keys no longer replace the configured keepalive options; interrupted WAN or SSH connections are classified consistently.
- Repository checks and restore tests now explain that a connection interruption leaves the operation incomplete without automatically implying repository damage.

### Add path picker for allowed Unraid paths (#186)

- Existing repository imports can browse directories inside the selected Local, USB, SMB or SSH/Storagebox target.
- The browser stays anchored to the canonical storage target, supports nested folders and preserves manual relative-path entry.
- Already managed repositories and unsupported repository path names are visible but cannot be selected for another import.
- Absolute paths, traversal segments and symlink escapes are rejected server-side; temporary SMB mounts are cleaned up after browsing.

## 2026.07.13.1144

### Add guided Storage and Repository wizard (#187)

- The Repository Manager now only selects storage targets that were configured and tested centrally under Settings.
- Duplicate Local, USB, SMB and SSH storage-target creation fields and logic were removed from the repository wizard.

- Storage:
  - Source-path suggestions support keyboard drill-down: Up/Down selects, Right opens the selected directory, and Enter adds the final source path.
  - Job source-path autocomplete now browses safely below `/mnt`, debounces input and prevents stale requests from clearing newer suggestions.

  - Repository paths can be typed naturally with internal hyphens; live input no longer removes a trailing hyphen before the next character is entered.
  - Added a three-step repository manager that selects or creates and tests Local, USB, SMB, and SSH/Storagebox targets before repository setup.
  - SMB targets receive a managed mount path; users no longer have to invent a technical temporary mount path.
  - Existing repository imports are validated with `borg info` and do not run `borg init`.
  - Job wizard repository handling now selects existing repository objects filtered by the exact storage target instead of accepting free-form repository paths.
  - Repository encryption metadata is owned by the repository object; jobs keep compression settings but no longer choose repository encryption.
  - Replaced the expandable repository table with a responsive master-detail workspace based on design variant A.
  - The repository sidebar groups repositories by exact storage target and keeps search, selection and status visible.
  - Repository details are split into Overview, Archives, Maintenance and Activities instead of exposing a technical live log.
  - Repository maintenance now stores structured, secret-masked results for Check, Verify Data, Prune and Compact.
  - Prune results list deleted archives, Compact reports reclaimed space when Borg provides it, and failed actions expose concise technical details.
  - The Archives tab loads the live archive inventory for the selected repository and shows names, IDs, timestamps and duration.
  - Borg repository information is refreshed in the background every 24 hours and cached; failed refreshes are retried after one hour.
  - Repository headers now use the configured repository display name instead of combining job and location names.
  - Display name, repository directory, absolute repository path and path inside the storage target are labeled separately.
  - Corrected repository header icon alignment.
  - Archive lists are sorted newest first and no longer show an unexplained empty duration column.
  - Verify Data, Prune and Compact confirmations now use an application-styled modal instead of the browser's native confirm dialog.
  - Removed the old job-based manual Borg Check card and the obsolete Job Wizard passphrase/repository-init path.
  - Repository info refresh now counts archives with `borg list --json` instead of assuming that `borg info --json` contains an archive list.
  - Repository Manager steps keep their numbered status circles, and the review distinguishes the display name from the path inside the storage target.
  - Running backup jobs are recovered from persistent resource locks when the UI process has lost its in-memory state, including live-log continuation from the active log file.
  - Automatic repository information refreshes are deferred while a backup uses the same repository and are shown as in use instead of as a repository failure.
  - Repository maintenance durations now use timezone-aware start times instead of collapsing valid runtimes to zero seconds.
  - The repository overview removes the redundant storage-relative path field, gives the absolute path the remaining row width, and drops the duplicate Activities tab until a real multi-run audit history exists.
  - Restore-test policies now survive Job Wizard edits instead of falling back to manual/L2 for local jobs.
  - Restore Tests now builds its sidebar from the already loaded plan and resolves all repository/storage assignments from one inventory snapshot per request.
  - Added a separate Repository Management tab with a non-destructive inventory removal and a guarded permanent Borg repository deletion.
  - Permanent deletion requires no linked jobs or running operations, revalidates repository ID/path/archive count, requires display-name plus `DELETE` confirmation, and records an audit entry.
  - Repository lifecycle audit entries now record the authenticated actor, role, authentication method and request ID; the general API log also identifies the repository action and outcome without exposing secrets.

### Group Dashboard backup rows by storage location (#203)

- Dashboard backup rows are grouped by storage location in the established Local, USB, SMB and Storagebox order, matching the Jobs workspace.
- The redundant per-row location column was removed to provide more room for run, restore and storage details.

### Prevent Job Wizard runtime lists from scrolling the background page (#202)

- Job Wizard Docker and VM selection lists keep wheel, touchpad and touch scrolling inside the modal instead of moving the application page when a list boundary is reached.
- Appdata and VM safety acknowledgements now use a compact inline layout, and the duplicated runtime heading was removed to leave more room for long container and VM lists.
- The application page is locked while the Job Wizard is open; only the Wizard body or its nested selection list can scroll.

### Add safe source exclusion paths to backup jobs (#199)

- Backup jobs can define multiple concrete file or directory exclusion paths in the Job Wizard.
- Exclusions must exist below a selected source root and are passed to Borg as safe path-prefix patterns.
- Existing jobs remain unchanged with an empty exclusion list; edit, preview and runtime logs show the configured exclusions.
- Job Wizard step 2 now presents sources/exclusions and backup target side by side without reserving space for hidden autocomplete results.

### Add a guarded factory reset workflow (#198)

- Added a guarded factory reset as the final entry under Settings > Maintenance.
- Reset requires four risk acknowledgements, the exact server name, the current administrator password and the phrase `FACTORY RESET`.
- Running jobs, restores, restore tests and repository maintenance block reset; managed repositories inside a deletion root also block reset.
- Active-operation blockers are deduplicated and shown with one localized, user-readable reason instead of repeated internal operation identifiers.
- Application configuration and operational data are removed, schedules are cleared and the initial directory layout is recreated without deleting Borg repositories or plugin installation files.
- Reset execution is recorded in a protected JSONL audit log without secrets.

### Move the Unraid plugin control panel to Settings (#197)

- Test-channel manifests now open the existing Borg Backup UI control panel below Unraid Settings when the plugin icon is selected.
- Stable promotion copies the tested Settings launch target into the separate release PR.

### Finish canonical migration UI and local path validation cleanup (#195)

- Job Wizard repository selection:
  - Repository options now show the human-readable repository name with its effective repository path instead of three unlabeled values.
  - Redundant confirmation lines below valid storage and repository selections were removed; both areas remain available for missing-selection warnings.
- Canonical storage validation and migration diagnostics:
  - Local storage profiles reject broad, unsafe or malformed paths such as `/mnt//backup` before saving instead of silently dropping or normalizing the entry.
  - The canonical baseline migration validates Local, USB and SMB paths and rolls back with an audited error when malformed legacy input is encountered.
  - German and English System Health terminology and operator documentation describe the canonical inventories and recovery path consistently.
  - Repository workspace responses now derive the complete Local, USB, SMB or SSH path from the canonical storage target and relative repository path, so headers and details no longer show an empty repository path.
  - Support bundles no longer synthesize a misleading `settings.sanitized.json`; canonical storage and repository inventories are included directly.
  - Removed unused `settings.json` compatibility facades and the obsolete unregistered storage-path migration from normal runtime code.
  - Transitional repository path and profile fields are readable only by the baseline migration phases; normal runtime inventory reads enforce the canonical repository contract.
  - Job Wizard, Restore Test and SMB mount requests no longer transport location-specific profile keys; the selected canonical storage target supplies its profile identity.

### Add complete migration, locking and upgrade regression coverage (#194)

- Canonical data-model migration and diagnostics:
  - Replaced the PR #189 repository/storage migration chain with one baseline migration, `canonical_data_model_v1`.
  - The baseline accepts the published legacy layout, partially migrated test installations and already canonical installations while preserving existing canonical IDs.
  - Migration phases now create one rollback snapshot, validate all storage/repository/job links and remove `settings.json` only after the final model passes validation.
  - Migration progress, phase results, affected files, object-ID changes, validation and rollback outcomes are written to the central state and JSONL audit files without secrets.
  - System Health hides superseded intermediate migration entries and reports the canonical storage inventory instead of requiring `settings.json`.
  - Support bundles now include sanitized storage/repository inventories plus central migration state and audit details.
  - Added direct legacy-to-canonical, partial-upgrade, idempotence, rollback and separate-process locking regression coverage.

### Complete canonical storage runtime cutover and consistency diagnostics (#193)

- Canonical storage runtime cutover:
  - SMB backup, restore, restore-test and mount operations now consume the resolved storage object from `storages.json` instead of `SMB_PROFILES_JSON` or profile arrays in `settings.json`.
  - Settings profile changes use a structured API payload and persist directly to the canonical storage inventory.
  - The legacy-shaped settings reader is now only a derived compatibility view over `storages.json`; legacy input remains confined to audited startup migrations.
  - Repository usage lists are reconciled from authoritative job `repository_key` assignments after startup migrations.
  - System Health reports missing repositories, missing storage targets and inconsistent usage metadata with a repair path through the Job Wizard.
  - Jobs with a broken repository assignment can still be opened in the Wizard, corrected and saved without manual JSON editing.

### Remove remaining repository-model legacy contracts and documentation drift (#192)

- Repository model cleanup:
  - Repository tests now accept only the canonical `repository_key`; direct repository paths and config keys are no longer public request parameters.
  - Persisted repository objects now contain only `storage_key` plus `relative_path`; effective local paths and SSH URIs are derived for API responses at runtime.
  - Added an audited, idempotent cleanup migration for repository inventories that already completed the earlier model migrations.
  - Removed stale help and manual instructions that described jobs as owners of repository paths, encryption or passphrases.
  - Added regression checks for canonical persistence, runtime job metadata access, translation parity and responsive Repository/Wizard layouts.

### Harden canonical repository and storage inventory consistency (#191)

- Performance:
  - Removed the blocking `modinfo cifs` subprocess from every System Health API request.
  - CIFS support is now detected through local kernel and `mount.cifs` capability checks without a three-second request timeout.
  - System Health now loads the canonical repository/storage inventory once per request instead of once per job.
  - Dashboard, sidebar and Settings now share one in-flight System Health request instead of downloading the same diagnostics repeatedly.
  - Split the large notification-reminder diagnostics from the general System Health response and load it through a dedicated Settings endpoint.
  - Normal Settings reads no longer run remote SSH authentication or target-detection probes; connection checks remain explicit user actions.
  - Repository and storage inventories reuse immutable in-process snapshots while their on-disk signatures remain unchanged.
  - Settings derives profile job counts from the canonical repository snapshot instead of rescanning every job for each profile type.
  - Static job metadata is cached with filesystem-signature invalidation while live run state and latest backup status remain uncached.
  - Settings menu switches reuse the existing page DOM instead of rebuilding all hidden panels and reloading backup history on every click.
  - The asynchronously loaded user list now updates its own panel without depending on a full Settings rerender.
  - Added regression coverage for the non-blocking capability probe.

- Canonical inventory consistency:
  - Repository and storage inventories now use a shared cross-process lock, restrictive permissions, and durable atomic writes with `fsync` and `os.replace`.
  - Existing malformed inventories stop safely and are reported through API errors and System Health instead of being interpreted as empty data.
  - Job metadata and repository link changes are persisted as a recoverable transaction with rollback on write failures.
  - `storages.json` is the canonical source for Local, USB, SMB, and SSH profiles; the baseline migration creates a rollback backup and removes the obsolete `settings.json` after validation.
  - Settings now provides managed Local Profiles for arbitrary Unraid pools below `/mnt`, while broad collection roots and unsafe paths remain blocked.
  - Effective repository paths are derived from the current storage target and relative repository path.

### Persist Borg keyfile encryption safely on Unraid (#190)

- Security:
  - Borg keyfile encryption now uses a persistent, plugin-owned `BORG_KEYS_DIR` with restrictive directory and file permissions across backup, restore, restore tests and repository maintenance.
  - Keyfile encryption was introduced with the canonical model and therefore writes directly to persistent storage; no unnecessary legacy-key migration is registered.
  - Existing keyfile repositories can import a `borg key export`; unrelated or conflicting keyfiles are never overwritten.
  - Encrypted job and secrets backups now include Borg keyfiles, while normal job exports and support bundles never contain key material.
  - Permanent repository deletion removes an exact unreferenced persistent keyfile and records the result in the lifecycle audit log.

### Introduce repository objects selectable by backup jobs (#184)

- Storage:
  - Added repository objects as a dedicated metadata inventory in `config/repositories.json`.
  - Existing wizard jobs are migrated to repository objects and receive a stable `repository_key`.
  - New or edited wizard jobs update the repository inventory automatically.
  - The Storage page now prefers managed repository objects and shows which jobs use each repository.
  - Repository objects now separate human-readable job, storage and repository names from technical IDs.
  - The Storage table shows display names by default and moves technical repository/job/storage IDs into the Details view.
  - Added `config/storages.json` as storage target inventory with stable `storage_*` IDs.
  - Existing repositories are migrated to reference storage objects and keep relative repository paths for the later repository wizard.
  - Repository objects now use deterministic hash-suffixed technical IDs such as `repo_flash_local_7f3c45ab`.
  - Storage objects now include the configured profile details needed by the later Storage/Repository wizard.
  - Missing repository encryption metadata is enriched once from linked job metadata instead of guessing a default value.
  - Jobs now keep only `repository_key`; repository paths, passphrase references, encryption and storage/profile links are resolved exclusively through the repository and storage inventories.
  - Added an audited, idempotent migration that validates effective legacy paths and secrets, creates a rollback backup, removes duplicate job fields and cleans deprecated repository/passphrase keys from `backup.conf`.
  - Backup, restore, restore-test, health, profile-usage and transfer paths now share the same canonical repository resolver and refuse unmigrated job metadata instead of silently falling back.

### Dashboard growth shows dash when weekly snapshot baseline is missing (#180)

- Dashboard:
  - Growth now falls back to the previous backup status for the same job when no weekly snapshot baseline exists, avoiding unnecessary dash-only growth values.

### Show existing SSH key generation as warning (#178)

- Settings:
  - SSH key generation for storage profiles now shows an existing key as a warning instead of a success, making clear that no new key was created and nothing was overwritten.

### Pre-publication: remove obsolete restore and status compatibility files after migration (#144)

- Maintenance:
  - Removed the obsolete dedicated Restore migration status endpoint/UI banner.
  - Kept the internal `restore_history_v1` startup migration so completed legacy restore runs are still imported safely on systems that have not run it yet.
  - Restore active-run tracking remains in `restore-runs.json`; completed restore history remains in canonical per-run files under `restore-history/runs`.
  - Weekly snapshot handling now imports the old status-directory snapshot file once if needed and then writes only the canonical snapshot file.
  - Removed runtime `STORAGEBOX_BASE` alias expansion from the backup status config parser; deprecated keys remain visible through the cleanup audit.

### Clarify backup overdue reminder diagnostics and fix table layout (#174)

- Notifications:
  - Reminder diagnostics now distinguish the monitored/missed backup run from the next scheduled cron run, making rows such as an overdue weekly USB backup easier to understand.
  - The reminder diagnostics table now uses a compact fixed layout with wrapped labels so the Settings page no longer needs page-level horizontal scrolling.

## 2026.07.05.1531

### Improve restore test failure details in reports (#171)

- Reports:
  - Failed restore verification banners now include the translated restore-test failure reason when the `.test` report contains a failure code such as `RT_NETWORK_ERROR`.
  - Restore verification metadata now forwards failure code, hint and category to job and dashboard/report API consumers without exposing raw command output.

## 2026.07.04.2328

### Improve restore test concurrency handling and support bundle sanitizing (#166)

- Restore Tests:
  - Starting a second restore test while one is already running now returns a clear conflict instead of a generic internal server error.
  - The Restore Tests UI opens the live log and explains that a restore test is already running.
- Support bundle:
  - Restore-test `.test` status files are now included in support bundles.
  - Support bundle sanitizing now masks additional privacy-sensitive values such as e-mail addresses, SMTP/ntfy endpoints and storage profile host/user fields.

## 2026.07.04.2139

### Fix SMTP STARTTLS handling for event email notifications (#163)

- Notifications:
  - Backup and restore-test event e-mails now use STARTTLS on port 587, matching the SMTP test mail and weekly report behavior.

## 2026.07.04.2054

### Prevent dashboard run status text from overlapping restore column (#158)

- UI:
  - Dashboard run-status details now wrap cleanly instead of overlapping the Restore column for longer duration text.

### Make backup event email recipient handling more robust (#160)

- Notifications:
  - Backup and restore-test event e-mails now fall back to the weekly-report recipient when the global e-mail recipient is empty.
  - Backup logs now show the configured e-mail notification events instead of the old failure-only wording.
  - SMTP test e-mails now require saving changed SMTP or e-mail settings first, so a successful test reflects the persisted runtime configuration.

## 2026.07.04.1425

### Align backup failure email format with notification events (#155)

- Notifications:
  - Backup event e-mails now use the same message format and include the backup log output below the summary when a log file is available.

### Email notification events are not delivered for selected backup and restore outcomes (#153)

- Notifications:
  - Backup jobs now pass the loaded job notification configuration into the central notification router, so selected e-mail events such as backup success are honored.
  - Added regression coverage for backup success and restore-test success e-mail event routing.

## 2026.07.04.0712

### Fix About and maintainer contact information (#150)

- UI:
  - The sidebar footer and Settings About card now show the maintainer contact e-mail address.
  - The Settings About card now uses the current GitHub repository link.
  - Version and Borg version metadata are kept in UI state so the About card remains populated after tab and language changes.

### Backup overdue reminders are sent despite diagnostics showing current (#148)

- Notifications:
  - Backup overdue reminders no longer send when the latest backup status for a scheduled job is missing or temporarily unreadable.
  - The scheduled reminder loop now waits for a boot grace period before its first check, avoiding false overdue notifications while Unraid mounts and status directories are still coming online.
  - Notification reminder diagnostics now show a dedicated missing-status state for these jobs.
  - Added regression coverage for the reported false-positive backup overdue reminder scenario.

### Pre-publication: move startup migrations into the central migration registry (#142)

- Maintenance:
  - Startup now executes migrations only through the central migration registry.
  - Removed legacy migration-state assembly from `borg_backup_ui.py`.
  - The central registry now owns `migration-state.json` and `migrations.log.jsonl`.
  - Removed the old Storage path migration status entry from the migration registry UI.
  - Registry migration tests now cover applied, idempotent and failed startup migration runs.

### Pre-publication: remove legacy script-job compatibility after one-time migration (#141)

- Maintenance:
  - Removed the remaining legacy backup-script migration, detection and parser paths.
  - Normal job discovery now reads canonical job metadata only.
  - Backup execution and Browse & Restore repository resolution now require wizard/scriptless job metadata.
  - Removed the legacy job import action from the Jobs UI and Wizard flow.
  - Wizard job save responses no longer carry legacy backup script filenames.
  - The integrated Restore Test runner remains as utility code and is not treated as a legacy backup job.

### Rewrite the bilingual handbook after the UI redesign (#53)

- Documentation:
  - Added a complete German user manual under `docs/user-manual/de/user-manual.md`.
  - Added an equivalent English user manual under `docs/user-manual/en/user-manual.md`.
  - Added current live-UI screenshots for both languages under `docs/user-manual/assets/`.
  - The manuals follow the application menu order and cover dashboard, jobs, storage, history, reports, browse/restore, restore tests, settings, help, notifications, users, system health, and migrations.

### Add pre-beta tests for security-critical backup and restore paths (#124)

- Tests:
  - Added pre-beta regression coverage for resource locks, selected Docker stop/start behavior, corrupt config/status recovery, and expanded secret masking.
  - Added `docs/maintainer/pre-beta-regression-tests.md` with a topic-based coverage map and manual Unraid follow-up checks.
  - Added a versioned pre-beta regression test report for `2026.07.03.0021`.

## 2026.07.03.0021

### Fix backup overdue reminder sending stale notifications (#137)

- Notifications:
  - Backup overdue reminder sending now shares the same expected-run calculation as reminder diagnostics.
  - Stale `backup_overdue` reminder keys are cleared per job once a newer backup status satisfies the scheduled run.
  - Added a regression test for mixed current and overdue backup jobs so only truly sendable overdue reminders are delivered.

## 2026.07.02.1117

### Improve backup runtime recovery and scheduler error visibility (#123)

- Runtime:
  - Backup runs now write `config/runtime-recovery.json` after Docker containers or VMs are stopped and before Borg work continues.
  - Normal cleanup marks the matching Docker/VM recovery entry as restarted; hard crashes or restarts leave pending entries for audit.
  - System health exposes pending runtime recovery entries with job name, runtime type, stopped timestamp, log file and affected targets.
  - Settings > System health & migration now shows a Runtime Recovery section and the sidebar health badge counts pending recovery entries.
  - Backup execution now prefers the packaged plugin runtime over older persistent data-root libraries, so Docker/VM recovery state is written reliably during running jobs.
  - Runtime recovery diagnostics now distinguish active backup runs from stale or failed recovery entries; active runs no longer turn system health into a warning.
  - Runtime recovery state is now a snapshot of open recovery problems; successfully restarted Docker/VM entries are removed instead of retained as history.
  - Runtime recovery warnings can now be marked as resolved after Docker containers or VMs have been checked or started manually.
- Schedules:
  - Crontab read/install failures now raise visible errors when schedules are saved or deleted.
  - Schedule API responses include crontab apply diagnostics for successful saves/deletes.

## 2026.07.02.1026

### Harden restore path safety and Borg subprocess handling (#125)

- Security:
  - Restore target handling now revalidates destination paths immediately before unlink, recursive removal, rename and cleanup operations.
  - Restore overwrite and rename staging directories are created exclusively inside the validated target directory instead of using predictable names.
  - Restore ownership normalization uses `lchown` and avoids following symlinked directories.
  - Restore downloads now collect Borg stderr concurrently while streaming stdout to the browser, preventing stderr pipe backpressure from stalling the process.
  - Restore downloads now use a watchdog timeout and clean up killed or disconnected Borg subprocesses.

## 2026.07.02.0951

### Add notification reminder diagnostics to system health (#133)

- Notifications:
  - System health now includes read-only diagnostics for active backup and restore-test overdue reminders.
  - Diagnostics show expected/due times, overdue thresholds, latest status/test data, reminder keys and next allowed reminder time without sending notifications or updating reminder state.
  - Diagnostics ignore stale backup overdue reminder state when a later successful backup status already satisfies the expected scheduled run.
  - Reminder diagnostics are shown under Settings > Advanced in a dedicated table layout instead of inside system health details.
  - Advanced settings now separate notification reminder diagnostics and per-repository passphrases into subtabs.
  - Reminder diagnostics use two-digit day and month formatting for more stable table alignment.
  - Reminder diagnostics use a lighter table surface and avoid unnecessary line breaks in job, status and timestamp columns.
  - Backup overdue diagnostics advance to the next scheduled run once the latest expected run has completed successfully.
  - Per-repository passphrase settings use the same lighter table surface as notification reminder diagnostics.

### Prevent dark theme flash before stored UI theme is applied (#132)

- UI:
  - The main app now applies the stored UI theme before loading stylesheets, avoiding a visible dark-theme flash when light mode is selected.

### Fix false overdue notifications for backups and restore tests (#130)

- Notifications:
  - Restore-test overdue reminders now require a concrete due timestamp and no longer create `restore_test_overdue:*:never` reminder entries.
  - Scheduled restore-test runs now use the same restore-status directory resolution as the UI/API and evaluate `test_date` instead of file modification time.
  - The scheduled restore-test runner no longer sends a restore-test overdue notification immediately before running a due test.
  - Backup overdue reminders can match latest status entries by `backup_type` and `location` when a status row does not expose a `key`.
  - Notification reminder state is cleaned up during reminder checks; stale entries older than 90 days and legacy `restore_test_overdue:*:never` entries are removed.
  - Backup overdue reminder state is cleared when a later successful backup status satisfies the missed scheduled run.

## 2026.07.01.1626

### Improve job wizard preview validation errors (#128)

- Wizard:
  - Job wizard API failures now prefer backend validation details for wizard error messages, so preview and save failures can show the affected field or path instead of only a generic bad-request text.

## 2026.07.01.1526

### Harden security-sensitive auth, schedule, and secret handling (#122)

- Security:
  - Schedule writes now validate job keys before persisting schedules and before regenerating crontab entries.
  - Generated cron commands wrap untrusted values with shell-safe quoting and structured JSON payloads.
  - The UI login flow no longer sets the global API token as a browser cookie; automation access remains available through explicit API token headers or bearer auth.
  - Shared secret masking now covers common key/value secrets, bearer tokens, URL userinfo, secret query parameters, Borg passcommand paths and Borg Backup UI secret file paths.
  - Repository test output is sanitized before it is returned to the UI.

## 2026.06.30.1729

### Configure allowed Browse & Restore target roots (#102)

- Browse & Restore:
  - Restore target roots are configurable under Settings > Restore > Browse & Restore.
  - `/mnt/user` remains the only default target root; additional roots such as `/mnt/data`, `/mnt/disk1`, `/mnt/disks/<name>` and `/mnt/remotes/<name>` must be added deliberately.
  - Broad or system-level roots such as `/`, `/mnt`, `/mnt/disks`, `/mnt/remotes`, `/boot`, `/etc`, `/usr` and `/var` are rejected by both UI validation and backend filtering.
  - Step 4 validates the target path against the configured roots before the precheck/start flow and displays the allowed roots dynamically.
  - Restore target root inputs validate while typing but normalize only on blur/save, so users can enter paths such as `/mnt/data` normally.

## 2026.06.30.0143

### Add configurable tolerance for missed scheduled backup notifications (#101)

- Notifications:
  - Backup overdue reminders now use the latest expected cron run plus configurable tolerance instead of only a broad schedule interval.
  - Settings expose `NOTIFY_BACKUP_OVERDUE_TOLERANCE_HOURS` for the backup overdue tolerance.
  - Reminder interval and backup overdue tolerance are shown in a central reminder settings card because they apply to all notification channels.
  - Reminder keys now use the expected run timestamp so each missed scheduled window is notified at most once.

### Add scheduled ntfy reminders for overdue restore tests (#92)

- Settings:
  - System health now lists recorded startup migrations such as `notification_events_v1` in an executed migrations section.
  - Migration entries show status, changed keys, execution timestamp and introduced version so central notification migrations are auditable from the UI.
  - Applied startup migrations now write to `migrations.log.jsonl`, so the latest migration summary uses the actual latest migration run.
  - Backup overdue reminders now support weekday cron ranges and lists such as `0 9 * * 1-5` instead of treating every day-of-week restriction as a weekly schedule.

## 2026.06.29.1813

### Add dedicated restore history with structured run details (#93)

- Browse & Restore:
  - Active restore runs remain in the wizard status banner and can still resume the live log.
  - Completed restore runs are stored in a dedicated Restore History with index and per-run detail files.
  - The Restore History UI shows status, timing, target, conflict mode, owner handling and the retained restore log in a separate view instead of above the wizard.
- Migration:
  - Legacy terminal entries from `config/restore-runs.json` are imported into `config/restore-history/index.json` and `config/restore-history/runs/<restore-id>.json`.
  - The migration writes `config/restore-history/migration-state.json` and `config/restore-history/migrations.log.jsonl` with migration id, status, timestamp, affected counts and errors.
  - The same migration is also reported through the central startup migration state so it is visible under Settings > System health & migration.
  - `restore-runs.json` is kept as active-run state only; stale running entries found after restart are marked aborted and moved to history.
  - Restore History keeps completed runs as individual detail files and allows users to delete history entries manually.

## 2026.06.27.1921

### Add selectable Docker and VM shutdown scope in job wizard (#82)

- Wizard:
  - Docker and VM control can be limited per job to all running entries or a saved selection.
  - Wizard lists local Docker containers and VMs via internal API endpoints.
  - For appdata and VM domain source paths, an explicit risk confirmation is required if not all related services are stopped.
  - The runtime selection was moved to its own wizard step so that basic data and Docker/VM selection are not mixed in a cramped view.
  - Risk confirmations for appdata and VM domains are only required for the complete default path, not for individual subfolders.
  - The runtime selection uses more wizard width, shows status values as high-contrast badges and lists selected Docker/VM targets in the flow preview.
  - Docker and VM selection are separate optional wizard steps so that long container and VM lists are not on the same page.
- Runtime:
  - Docker and VM managers can stop selectively and only restart entries that the respective backup run stopped itself.
  - Docker containers for the wizard selection are now detected in a more compatible way via a simple `docker ps -a` format.
  - Selective Docker runs now log only the actually selected containers in the container list.
  - Existing jobs without new runtime metadata remain compatible and are treated as full Docker/VM control as before.

## 2026.06.26.1347

### Build the shared UI design foundation (#28)

- UI (#28):
  - Introduced shared design tokens and reusable components for page header, context navigation, workspace, tables, forms, status fields, summaries, logs and actions.
  - Defined responsive rules for desktop, tablet and mobile as well as visible focus, loading, empty, warning, error, running and success states.
  - Status fields in the light theme use explicit high-contrast foreground and background colors.

### Redesign Dashboard and Jobs with the unified location workflow (#29)

- UI (#29):
  - Dashboard and Jobs use a shared location-based workflow with filter bar and selection summary.
  - The dashboard shows run, restore, storage, growth and repository check data in a compact table.
  - Jobs remain grouped by location and keep start, log, schedule, legacy and other action functions.
  - Desktop, tablet and light and dark appearance were tuned for the new views.

### Redesign History and Reports with compact analytical views (#30)

- UI (#30):
  - History uses a location navigation with compact type/status filters, paginated table and flexible detail band.
  - History counts locations over the complete filtered set instead of only the current page and uses the storage location icons.
  - Reports follow the approved variant C with searchable job sidebar, metrics ledger, trend table with sparklines and monthly status table.
  - Existing run, restore, repository, log and Borg detail data are preserved.

### Redesign Restore Tests planning and verification reports (#31)

- UI (#31):
  - Restore Tests uses a job sidebar grouped by location with search and the configured job icons.
  - Planning, runtime notes, policy table, live log and check reports are merged into a shared responsive workspace.
  - Plan and report summaries get higher visual priority; technical evidence and detail data remain available.
  - Check reports follow the approved evidence structure with result, overall verdict, execution, check scope, compact step sequence and collapsible technical evidence.

### Redesign Browse and Restore as a guided operational workspace (#32)

- UI (#32):
  - Browse & Restore uses a job sidebar grouped by location with the configured job icons and a clear five-step workflow.
  - Archive selection, file browser, single selection, target options, safety check and technical precheck output are merged into a shared responsive workspace.
  - Download size check, target restriction under `/mnt/user`, conflict and owner behavior as well as restore polling remain unchanged.

### Redesign Storage and remaining UI pages (#34)

- UI (#34):
  - Storage follows the approved variant A with location sidebar, repository table and the previous location icons.
  - Repository tests, SMB mount actions and the manual Borg Check are preserved in the new responsive workspace.
  - Help uses the shared base design with a table of contents generated automatically from the document headings.
  - Dialogs, wizard, schedule and technical outputs use uniform surfaces that are bounded and stay scrollable on small screens.
  - Location-based pages consistently use the terms `Standorte` and `Alle Standorte` in the German UI.

### Redesign Settings and profile management with contextual editing (#33)

- UI (#33):
  - Settings use a grouped side menu for System, Operations, Storage targets and Maintenance.
  - Configuration path, save action and section status stay visible while scrolling.
  - USB, SMB and SSH profiles use a master-detail view with read-only fields and an explicit edit mode.
  - Profile checks, SSH key actions, deletion protection and existing storage contracts are preserved.
  - Regular settings sections use calm horizontal field rows and responsive tablet/mobile rules.
  - Menu and storage status texts are now correctly translated from the Settings namespace.
  - System health and migration follow the compact overview of the design study; technical checks remain available as collapsible sections.
  - USB profiles show the actually assigned jobs from the job metadata.
  - SSH status and connection tests only update the result area and no longer reload the Settings page.
  - Already loaded settings stay visible during refreshes; user accounts are loaded afterwards.
  - The Unraid control page detects the version number from test and stable manifests.
  - The Settings menu uses uniform SVG icons; storage targets adopt the icons of the Storage page.
  - The redundant system status row below the Settings menu was removed.
  - `UI_SESSION_TIMEOUT_MINUTES` is part of the active `backup.conf` schema again and is no longer wrongly reported as deprecated.
  - Profile lists use the same location icons as Storage and the Settings navigation.
  - The redundant absolute `backup.conf` path in the Settings header was removed.
  - The dashboard run status separates and labels the last run and the run duration; relative times and units follow the selected UI language.
  - Dashboard columns and detail rows were rebalanced; restore data and storage sizes are stacked in order, location badges no longer wrap.
  - Restore and storage values use aligned label-value rows; the deduplicated size of the last run is clearly labeled.
  - Profile pages show the local save dialog even after the last profile was removed in edit mode.
  - USB, SMB and SSH profiles cannot be removed as long as jobs still use them; the check is done in UI and API.
  - Profile pages serialize the current DOM rows directly when saving, reload the backend state after profile saves and update empty hints dynamically.
  - The plugin install script checks after `upgradepkg` whether the app files were actually extracted and otherwise defensively extracts the package itself.
  - Test channel deploys abort before the push if the generated manifest is not valid XML or the package does not contain core app files.
  - Due restore tests no longer run against the old global location default for automatically selected USB, SMB and Storagebox jobs.
  - Restore test discovery detects profile-based USB and SMB repositories even if they are no longer present as a `REPO_*` value in `backup.conf`.
  - Settings saves now only write the values of the active section so that SMTP and weekly report configurations are not overwritten by hidden empty fields.
  - Profile secret import allows missing target profiles if they can be created from the settings payload contained in the package.
  - In-app help now describes SMTP, weekly report and profile-based import/secret import flows.

### Test-channel follow-up fixes (#72, #73, #74, #75, #76, #77, #78)

- Storage (#72):
  - Repositories are grouped by location in the overall view; SMB profiles only appear in the SMB context.
  - Repository test results offer a visible detail entry after success and failure.
  - Repositories use the icons configured in the associated job files; empty result slots are not shown before a test.
- Restore Tests (#76):
  - Overdue status is now highlighted in the plan overview only via the numeric value.
  - Sidebar states and technical evidence use consistent colors and do not fill empty grid cells.
- Dashboard (#77):
  - Column widths as well as backup, storage and check data were organized into clearly separated, readable rows.
  - Archive names stay on a single line in the backup column and still show the full value in the tooltip.
- Jobs (#78):
  - Full job descriptions remain visible; policy and restore test times are clearly arranged.
- History (#73):
  - Success status, error hints as well as archive and check details were revised in wording and visuals.
  - The check status occupies the complete last detail row so that no unused remaining area is left.
  - The archive field is kept as a placeholder even for failed runs so that the detail structure stays stable.
- Reports (#74):
  - Borg repository information distributes only available metrics without an empty filler column.
- Language selection (#75):
  - German and English are additionally marked with visible flag symbols; the language names and accessible labels are preserved.

### Standardize location sidebar ordering across redesigned pages (#70)

- UI (#70):
  - Location sidebars consistently use the fixed order Local, USB, SMB and Storagebox.
  - Non-existent location groups are omitted; selection, counting and filters remain unchanged.

## 2026.06.15.1213

- Reports:
  - Weekly report shows the success rate of the last 7 days instead of the historical overall rate.

## 2026.06.12.0027

- Reports:
  - Weekly report shows the Borg Backup UI icon in the mail header.
  - Job overview and log hints are sorted by location.
  - Removed the Exit column and reduced line breaks in the job table.
  - Log hints are now only shown for failed jobs and ignore normal INFO mail lines.

## 2026.06.12.0013

- Reports:
  - Weekly report by mail made more professional with header section, metrics, anomalies, extended job overview and log hints.
  - Relative run times in the weekly report are output in German.

## 2026.06.11.1013

- UI:
  - Login and initial configuration page use the current Borg Backup UI app icon.

## 2026.06.09.2219

- UI:
  - Removed PDF export for restore test check reports.
  - Removed unused PDF/QR render code; the check report UI is preserved.

## 2026.06.09.2206

- UI:
  - Restore test PDF header shows job, archive and report ID as separate lines.
  - PDF check steps hide further redundant base data.

## 2026.06.09.2150

- Fix:
  - Restore test UI shows the complete check step detail fields again.
  - PDF deduplication for check step details now only happens in the PDF renderer.

## 2026.06.09.2137

- UI:
  - Restore test check report removes redundant time/schema fields from the check step details.
  - PDF print layout explicitly requests color printing/backgrounds via print CSS.

## 2026.06.09.2121

- UI:
  - Restore test PDF report shows its own page numbering in the print layout.
  - QR code in the PDF displayed larger and filled with report ID, job, archive, test date and result.
  - QR caption centered below the code.

## 2026.06.09.2107

- UI:
  - Restore test PDF report refined with a more compact print layout for browser PDFs.
  - Report data in the PDF grouped more broadly so that report ID, job and archive do not wrap into narrow columns.
  - Added QR evidence ID to the PDF report.

## 2026.06.09.2051

- UI:
  - Restore test PDF report designed as a higher-quality check protocol with header, summary and report data.
  - Removed the level 3 active value from step 5 so that the sample values are displayed without gray empty area.

## 2026.06.09.2035

- UI:
  - Restore test additional information assigned directly to the respective check steps.
  - Rebuilt PDF/print export as a standalone, professional report template.

## 2026.06.09.2022

- UI:
  - Restore test check reports show additional detail information on archive, check scope, level 3 sample and tested entries.
  - Fixed step labels for restore probe and integrity check.
  - Added browser-based PDF/print export for individual check reports.

## 2026.06.09.1947

- UI:
  - Restore test check report metrics fill the report card without gray empty area.

## 2026.06.09.1936

- UI:
  - Restore test check reports displayed more professionally as a report card with metrics and a structured check step list.

## 2026.06.09.1623

- UI:
  - Recreated browser favicon for small tab display and linked 16px/32px variants in the HTML.

## 2026.06.09.1520

- UI:
  - Sidebar logo displayed vertically centered and UI icon delivered with transparent corners.

## 2026.06.09.1442

- UI:
  - Adopted the light icon variant as the uniform plugin, sidebar and favicon icon.
  - Sidebar logo displayed larger and logo text set on two lines.

## 2026.06.09.1421

- UI:
  - Plugin icon made more distinct and referenced in the plugin metadata instead of the database symbol.
  - Added separate light/dark icon variants for the sidebar.

## 2026.06.09.1407

- UI:
  - Added new Borg Backup UI icon for Unraid plugin page, sidebar and browser favicon.

## 2026.06.09.0827

- Maintenance:
  - Unraid control page shows Python runtime path and version.
  - Start/Restart checks for Python 3.10+ and clearly points to `Python 3 for Unraid`.

## 2026.06.09.0714

- Fix:
  - Linux VM desktop warnings are again executed in the context of the logged-in user.
  - VM notifications remain best-effort and log failures only as a hint.

## 2026.06.08.1252

- Docs:
  - Brought in-app help up to date and restructured it as a compact quick help.
  - Added structure for a detailed user manual.

## 2026.06.08.0856

- UI:
  - Sidebar system status is designed more clearly.
  - Settings show a loading state while refreshing instead of briefly showing an old system health.

## 2026.06.08.0832

- UI:
  - Sidebar shows a compact system status indicator for admins with a direct jump to Settings.

## 2026.06.08.0806

- UI:
  - Job wizard shows the SSH/Storagebox repository status as its own status row in the preview.
  - System health separates system, jobs, last migration run and initial setup/configuration/maintenance more clearly.
- Jobs:
  - Quick job health check for repo URI, source paths, passphrase file and storage profile references.
- Fix:
  - Storagebox repo URIs are now built centrally on the backend from storage profiles.

## 2026.06.08.0014

- Fix:
  - For SSH/Storagebox jobs, the job wizard checks in the preview whether the remote repository already exists and only requires the init confirmation when necessary.

## 2026.06.08.0004

- Fix:
  - Job wizard now correctly builds SSH repo URLs from storage profiles with a relative base path as a URI path, e.g. `:23/./backup/...`.

## 2026.06.07.2351

- Fix:
  - Dashboard system health now correctly detects `migration-state.json` v2 and no longer shows a false warning on a successful last run.

## 2026.06.07.1414

- UI:
  - Cleanup action is offered directly in the visible `Offene Punkte` area.
  - Technical details no longer contain a second cleanup button.
  - Visible cleanup texts use UTF-8 umlauts and a shorter description.

## 2026.06.07.1058

- UI:
  - Cleanup candidates are no longer additionally counted as `offen` and `geplant` in the action overview.
  - Maintenance need is shown as its own cleanup metric.

## 2026.06.07.1046

- UI:
  - `Systemzustand & Migration` shows setup/configuration status as visible metrics and an action list.
  - Open maintenance or cleanup items are no longer hidden only in the inventory row.

## 2026.06.07.1030

- UI:
  - Empty legacy cleanup planning is no longer counted as `geplant`.
  - Dry-run hint for cleanup is only shown when candidates actually exist.

## 2026.06.07.1019

- Maintenance:
  - `migration-state.json` fills the `config.backup_conf_schema` section with semantic `backup.conf` status.
  - Active legacy keys, already disabled legacy archive lines and protected internal markers are reported separately.

## 2026.06.07.0949

- Maintenance:
  - Switched `migration-state.json` to a clear v2 model with `last_run`, `migrations`, `checks` and `config`.
  - Storage path migration no longer writes a `MIGRATION_STORAGE_PATHS_VERSION` marker to `backup.conf`.
  - Startup migration no longer logs `no_changes` as a new audit log entry.
  - System health reads the new migration status and shows planned but unnecessary cleanup actions more clearly.

## 2026.06.07.0849

- Fix:
  - Legacy cleanup protects the internal marker `MIGRATION_STORAGE_PATHS_VERSION` from being commented out.
  - Setup status still detects a previously commented-out storage path marker.
  - Cleaned up the display `nicht nötig · geplant` for completed cleanup planning.

## 2026.06.07.0834

- Maintenance:
  - Added apply mechanism for legacy/deprecated `backup.conf` cleanup.
  - Cleanup comments out affected keys after explicit confirmation and creates a config backup beforehand.

## 2026.06.07.0045

- Maintenance:
  - Added dry-run plan for the later `backup.conf` legacy/deprecated cleanup migration.
  - Planned cleanup shows mode, candidate count and backup/rollback hint, but does not make any change yet.

## 2026.06.07.0035

- UI:
  - Registry inventory shown as `Setup & Konfiguration`, separate from real migrations.
  - Legacy/deprecated keys from `backup.conf` are now fully counted as cleanup candidates.

## 2026.06.07.0018

- UI:
  - Migration registry texts in `Einstellungen > Systemzustand & Migration` switched to German display.

## 2026.06.07.0007

- Maintenance:
  - Added read-only migration registry: known migrations, schema sync status and deprecated `backup.conf` cleanup candidates are inventoried.
  - System health shows registry summary and technical registry details.

## 2026.06.06.2346

- Maintenance:
  - System health API returns a structured `migration_summary`; the Settings UI prefers it for the migration display.

## 2026.06.06.2335

- UI:
  - Section `Einstellungen > Systemzustand & Migration` organized into overview, system checks, migration and technical details.

## 2026.06.06.2312

- Security:
  - Support/diagnostic package now fully masks `ssh://` repository URIs so that user, host and repo path do not end up in the export.

## 2026.06.06.2010

- Feature:
  - Support/diagnostic package extended: `.status`, `.state`, `.pid`, `.txt` and `.log` from status directories are included.
  - Plugin logs such as `/var/log/borg_backup_ui.log` and configured log candidates are exported limited and sanitized.
  - Added sanitizing report with included and skipped files.

## 2026.06.06.1945

- Feature:
  - Added support/diagnostic package as ZIP export in Settings.
  - Package contains sanitized config, settings, job metadata, system status and limited logs.
  - Known secrets are masked; secret files are not exported.

## 2026.06.06.1919

- Maintenance:
  - Moved USB profile normalization and USB profile status from `api/config_api.py` to `api/usb_profiles_api.py`.
  - Existing `config_api` entry points remain compatible.
  - Added direct tests for USB profile normalization and status messages.

## 2026.06.06.1843

- Fix:
  - Incomplete SSH/storage profiles are blocked on save instead of being silently removed from the profile list.
  - Error message names the missing required fields.

## 2026.06.06.1807

- Maintenance:
  - Moved Storagebox/SSH profile normalization, job references, save validation and profile resolver from `api/config_api.py` to `api/storage_profiles_api.py`.
  - Existing `config_api` entry points remain compatible.
  - Added direct tests for storage profile normalization, save validation and profile resolver.

## 2026.06.06.1715

- Maintenance:
  - Moved SMB profile management, status, cleanup and connection test from `api/config_api.py` to `api/smb_profiles_api.py`.
  - Existing `config_api` entry points remain compatible.
  - Added direct tests for SMB profile normalization and job deletion protection.

## 2026.06.06.1344

- Fix:
  - Storage profiles used by jobs may no longer be saved incompletely.
  - Draft/unused storage profiles may still be saved incompletely.
  - Error message now names the specific missing required fields instead of reporting a profile removal.

## 2026.06.06.1335

- Fix:
  - Legacy settings updates for `STORAGEBOX_HOST` now also save incomplete storage profiles in `settings.json`.
  - Fixes the still occurring false profile removal check when clearing the SSH host.

## 2026.06.06.1322

- Fix:
  - Storage profiles with empty host/user are no longer interpreted as deleted on save as long as key/name is present.
  - Fixes the false block `Storage-Profil ... kann nicht entfernt werden` when a referenced profile is only saved incompletely.

## 2026.06.06.1310

- Maintenance:
  - Moved Storagebox/SSH key setup and connection test from `api/config_api.py` to `api/storagebox_api.py`.
  - Existing `config_api.storagebox_*` entry points remain compatible.
  - Added tests for Storagebox profile normalization, SSH command construction and target type detection.

## 2026.06.06.1256

- Maintenance:
  - Moved SMTP test mail logic from `api/config_api.py` to `api/smtp_api.py`.
  - Existing API entry point `send_test_email()` remains compatible.
  - Added tests for SMTP configuration validation.

## 2026.06.06.1238

- Maintenance:
  - Moved auth/user/session store helpers to `api/auth_store.py`.
  - Existing HTTP/API behavior remains unchanged.
  - Extended auth tests with store and cookie parsing coverage.

## 2026.05.27.1133

- System health > Migration:
  - `keine Änderungen protokolliert` is no longer displayed as an error (`✗`).
  - Detail block is now correctly bound to `Letzte echte Migration`.

## 2026.05.27.1122

- System health > Migration reworked:
  - Details are now taken from `config/migrations.log.jsonl` (no longer from static texts).
  - Row `Letzte echte Migration` only shows runs with actual changes/errors.
  - Detail block shows dynamic `Grund` and `Details/Aktionen` information from the log event.
  - Duplicate success signals reduced (no redundant `Migration: Erfolgreich` anymore).

## 2026.05.27.1108

- Settings > System health & migration:
  - Migration details are now embedded directly at `Letzte Migration` as a collapsible `Details` block.
  - Contains: `Status`, `Letzter Lauf`, `Grund`, `Übernommene Datenpfade`, `Verschobene Elemente`, `Fehler`, `Details/Aktionen`.
  - `Technische Details` remain separately collapsible.

## 2026.05.27.1105

- Settings > System health & migration:
  - Migration status is now structured instead of free-text parsing:
    - `Status`, `Letzter Lauf`, `Grund`, `Übernommene Datenpfade`, `Verschobene Elemente`, `Fehler`, `Details/Aktionen`
  - Raw technical details remain in the collapsible area.
- Backend:
  - `migration-state.json` extended with structured fields (`reason_code`, `reason_text`, `details`).
  - New audit log `config/migrations.log.jsonl` (one event per startup migration run).

## 2026.05.27.1041

- Settings > System health & migration:
  - Last migration now summarized in a user-friendly way:
    - Migration (Successful/Failed)
    - Last run
    - Adopted data paths
    - Moved items
    - Errors
  - Raw technical details remain available via the collapsible area `Technische Details`.

## 2026.05.27.1004

- Scheduler fix:
  - Cron calls for `/api/jobs/run` and `/api/restore-tests/run` now send the API token header.
  - Fixes scheduled jobs not being triggered when API authentication is enabled.
- Storage UI fix:
  - Restored mouseover details on test status (`✓ OK` / error) (`title` with output/error message).

## 2026.05.27.0946

- Restore/Browse UX + auth fix:
  - Restore target is now prefilled with `/mnt/user/` by default.
  - Target path placeholder changed to `/mnt/user/`.
  - Target directory autocomplete restricted to `/mnt/user/...`.
- 401 fix when changing pages after restore:
  - added missing `credentials: include` to restore/history/setup status requests.

## 2026.05.27.0930

- Root-cause fix for P0 migration:
  - `GLOBAL_DATA_DIR` is now read primarily from `read_raw_conf()` for the storage migration
    (instead of only from `read_expanded_conf()`), with fallback.
  - This makes the migration run correctly even when `read_expanded_conf()` returns an empty value.
  - Legacy source paths for logs/status/restore status/cache are also determined robustly from raw+expanded.

## 2026.05.27.0917

- Fix for actual storage migration:
  - Cache migration now uses cross-device-safe moving (`shutil.move`) instead of `rename`.
  - This correctly migrates contents from `/mnt/cache/...` to `<GLOBAL_DATA_DIR>/cache`.
  - Migration report now additionally contains `move_errors`.
  - `MIGRATION_STORAGE_PATHS_VERSION` is only set to `1` if no move errors occurred.

## 2026.05.27.0906

- Fix startup robustness for P0 migration:
  - Added hard startup fallback check: if `GLOBAL_DATA_DIR` is set,
    `GLOBAL_BORG_CACHE_BASE=<GLOBAL_DATA_DIR>/cache` and `MIGRATION_STORAGE_PATHS_VERSION=1`
    are set directly in `backup.conf` if necessary.
  - Additional log: `Startup-Fallback: ...`.
- Fix rc start script:
  - Start now uses `python3` with fallback to `python`.
  - This avoids the message `python3: command not found`.

## 2026.05.27.0859

- Fix for storage path migration (persistence):
  - After migration, the target values in `backup.conf` are verified.
  - On mismatch, the affected keys (`GLOBAL_LOG_DIR`, `STATUS_DIR`, `RESTORE_TEST_STATUS_DIR`, `GLOBAL_BORG_CACHE_BASE`, `MIGRATION_STORAGE_PATHS_VERSION`) are forcibly rewritten.
  - Logging extended with `forced_conf_write`.

## 2026.05.27.0849

- Fix migration startup sequence:
  - Storage path migration (`GLOBAL_DATA_DIR` -> cache/remotes etc.) now runs independently of the job layout migration.
  - Errors in one partial migration no longer block the other migration.
  - Added explicit logging: result of the storage path migration (`changed/moved/settings_changed`).
  - Migration status is always written.

## 2026.05.27.0824

- P0 storage/path migration based on `GLOBAL_DATA_DIR`:
  - Runtime paths are derived from the base directory (`logs`, `status`, `restore-status`, `cache`, `remotes`).
  - When `GLOBAL_DATA_DIR` is set, `GLOBAL_LOG_DIR`, `STATUS_DIR`, `RESTORE_TEST_STATUS_DIR` and `GLOBAL_BORG_CACHE_BASE` are migrated/set automatically.
  - Migration state in `backup.conf` via `MIGRATION_STORAGE_PATHS_VERSION=1` instead of a marker file.
  - Legacy data paths are carefully adopted into the new target folders (only if the target object does not exist yet).
  - SMB mount paths under `/mnt/remotes/...` are normalized to `<GLOBAL_DATA_DIR>/remotes/...`.
- Restore hardening:
  - Restore target path is restricted to `/mnt/user/...` on both backend and frontend.
  - Target directory suggestions in Browse & Restore only under `/mnt/user`.
  - Directory restore improved: if target folder name == source folder name, restore goes directly into the target folder (no duplicate subfolder).
- Help updated (`ui/docs/help.md`) with new base directory/restore logic.

## 2026.05.26.1719

- Restore Test UI polish:
  - Button renamed to `Fällige Tests jetzt ausführen` (more technically precise).
  - Tooltip clarified: starts only due scheduled tests.
  - Hint text extended for when no tests are due (interval/schedule + manual start hint).
  - Test reports table slightly refined (row spacing/header readability).

## 2026.05.26.1705

- Restore Test -> test reports table improved:
  - added new column `Job` to the overview.
  - Column `Dedupliziert` renamed to `Abdeckung`.
  - Status label on success changed to `Erfolgreich`.
  - Column widths/line wrapping for better readability (esp. status on a single line).

## 2026.05.26.1656

- Restore Test -> test reports:
  - Presentation switched to the familiar collapsible test report layout (as in the screenshot).
  - Detail block per report with report ID, job, archive, location, level, start/end, coverage, error code.
  - Test steps table with `Schritt`, `Status`, `Dauer`, `Hinweis`, `Befehl`.

## 2026.05.26.1645

- Restore Tests UI reworked:
  - Tab layout for `Planung & Policy` and `Prüfberichte` unified.
  - `Prüfberichte` as its own view with filter bar (job, location, status, time range, problematic only).
- New test reports overview:
  - List with job, location, level, result, date, duration, report ID, valid until, coverage.
  - Clicking a report opens the full detail view directly below.

## 2026.05.26.1633

- Restore Tests structured as submenu:
  - Subtab `Planung & Policy`
  - Subtab `Prüfberichte`
- This clearly separates control from the report view.
- Test reports remain in the Restore Tests area and are no longer in the general History.

## 2026.05.26.1621

- Fix: test reports in the "Restore Tests" area visible again.
  - own block "Test reports" below "Planning & policy per job"
  - loads `GET /api/restore-tests` again and shows the test report list including details
  - general History continues to be without restore test reports

## 2026.05.26.1614

- Restore plan table more readable:
  - Sorting is now by location and, within a location, alphabetically by job name.
- History cleaned up:
  - Removed restore test reports from the general History.
  - Restore test reports remain centrally in the "Restore Tests" area.
  - Removed filter option "Restore test report" from History.

## 2026.05.26.1603

- Restore Tests UI further cleaned up:
  - Removed schedule icon from the header
  - removed old status/summary block
  - no more duplicate controls: focus on "Planning & policy per job"
- JS bindings reduced accordingly to the consolidated UI path.

## 2026.05.26.1550

- Issue `#32` phase 2a/2b:
  - Scheduler run (`scheduled=true`) now automatically selects only due jobs with policy `scheduled`.
  - If nothing is due, no run is started (`started=false`, `reason=no_due_jobs`).
  - Restore Tests UI consolidated: removed duplicate global run configuration.
  - New central trigger: `Geplante jetzt ausführen`.
  - Plan table extended with scheduler status (`Ja (fällig)`, `Ja (wartet)`, `Nein`).

## 2026.05.26.1537

- Fix: `POST /api/restore-tests/run-job` now uses the job policy level by default
  (`restore_test_policy.level`) instead of the global default level.
- As a result, the plan display and the generated restore test report (`test_level`) match again for
  "Test now".

## 2026.05.26.1525

- Issue `#32` phase 1 hardening:
  - Plan table: per-job loading/status hint for `Speichern` and `Jetzt testen`
  - targeted refresh after actions (`/api/restore-tests/plan` + `/api/restore-tests/running`)
  - guardrails for policy fields in UI+API (`interval_days >= 1`, `level in {1,2,3}`)
  - `run-job` API validates job key against known/active jobs (`unknown`/`disabled` => 400)
- Added mini contract tests: `tests/test_restore_tests_policy_contract.py`

## 2026.05.26.1517

- Fix for `POST /api/restore-tests/run-job`:
  - Single-job start now processes the request body correctly in one pass
  - no second read of the body stream anymore
  - fixes cases in which "Test now" in the plan table did not trigger a run

## 2026.05.26.1510

- Made Restore Tests plan buttons "Save"/"Test now" more robust:
  - explicitly set `type="button"`
  - click handler with `preventDefault()` + `stopPropagation()`
- fixes cases in which clicks in the plan area had no visible effect.

## 2026.05.26.1505

- Restore Tests plan actions now explicitly send session cookies (`credentials: include`):
  - `Jetzt testen` (per job)
  - Policy `Speichern`
  - manual restore test start
- fixes the error in environments with strict cookie handling:
  `API-Token fehlt oder ist ungültig`

## 2026.05.26.1459

- Fix for `GET /api/restore-tests/plan`:
  - removes faulty import `get_latest_statuses` from `status_api`
  - Plan construction now uses `list_jobs(config, {})` directly
  - fixes `internal_error` when loading restore planning/policy in the UI

## 2026.05.26.1418

- Restore Tests phase 1 (issue `#32`) implemented:
  - new plan endpoint `GET /api/restore-tests/plan` with job policies, due status and summary
  - new API `PUT /api/restore-tests/policy` for job-specific restore test policy
  - new API `POST /api/restore-tests/run-job` for a single test per job
- "Restore Tests" UI extended:
  - new section "Planning & policy per job"
  - per job: policy/interval/level editable + save
  - per job: "Test now" action

## 2026.05.26.1254

- History: restore test reports now show the executed `Befehl` per test step (e.g. `borg list`, `borg info`, `borg extract --dry-run`).
- Restore test reports are hidden in the default History and only appear with the explicit filter `Typ = Restore-Testbericht`.
- Restore test report schema extended: new `steps[].command` fields for better traceability in the test report.

## 2026.05.26.1229

- Release bump for Unraid update detection (History: restore test reports).
- History extended with real restore test reports:
  - own type `Restore-Testbericht` including filter
  - structured detail view with report ID, level, start/end, overall status, coverage
  - test steps with status/duration/hint in the detail view

## 2026.05.26.1215

- Release bump for Unraid update detection (Jobs card layout unified).
- Jobs cards aligned with the style of the Dashboard cards:
  - more consistent card height
  - more stable header/badge alignment
  - description limited to 3 lines for a uniform grid
  - compact restore status (`Restore: ...`)

## 2026.05.26.1208

- Release bump for Unraid update detection (fix for Dashboard tab switching).
- Fixes duplicate restore summary tiles when switching to Dashboard:
  - `restore-summary-bar` is fully replaced on each render (no appending)
  - empty data correctly cleans up the area

## 2026.05.26.1154

- Release bump for Unraid update detection (Dashboard card polish).
- Dashboard cards unified and readability improved:
  - more consistent card height
  - more stable header/badge alignment
  - better text wrapping for longer labels
  - more compact restore badges (`Restore: …`)

## 2026.05.26.1139

- Release bump for Unraid update detection after follow-up fix for Dashboard alignment.
- Contains the actually missing UI fix:
  - separate summary blocks (backup runs / restore evidence)
  - corrected badge alignment in Dashboard/job cards
  - Text: `Restore nicht geplant`

## 2026.05.26.1132

- Release bump for Unraid update detection after merge of MR `!407` (Dashboard/restore evidence UI polish).
- UI polish:
  - separate Dashboard sections for backup runs and restore evidence
  - improved badge alignment in Dashboard/job cards
  - Label changed: `Restore nicht geplant`

## 2026.05.26.1112

- UI integration for restore evidence implemented (issue `#31`):
  - Dashboard: aggregated evidence metrics (in-scope verified/overdue/failed/open + not required)
  - Dashboard/Jobs: evidence badges per backup/job
  - Reports: evidence status hint for the selected job
  - unified badge display in light/dark

## 2026.05.26.1029

- Release bump for Unraid update detection after merge of issue `#29`.
- Restore test evidence status (P0) added:
  - Status model `verified/stale/failed/never/not_required`
  - Job policy evaluation `off/scheduled/manual_only`
  - API fields in `/api/jobs` and `/api/status` extended for evidence/policy.

## 2026.05.26.0834

- Login UI set back to variant 1 (compact).
- Removed split info column from variant 2; focus back on a slim, clear login flow.

## 2026.05.26.0830

- Login page implemented as split layout (variant 2):
  - compact login block on the left
  - slim system/operations info on the right
  - responsive fallback to single column for smaller viewports

## 2026.05.26.0826

- Login page switched to compact utility variant (variant 1):
  - smaller, calmer card with consistent spacing
  - clearer field/label hierarchy and compact primary button
  - better visual fit with the existing Borg UI in light/dark

## 2026.05.26.0818

- P2 user management:
  - Added session transparency: display of active sessions in the Users tab (`eigene` and, for admins, also `gesamt`).
  - Hard-delete flow hardened: clear warning text + explicit confirmation by entering the username.
  - Deactivating remains the recommended default path for offboarding.

## 2026.05.26.0813

- Security audit log added (slim, without secrets) for user management/auth:
  - Login success/failure
  - Logout
  - Password change / password reset
  - Create/change/delete user
  - Setup admin
  - Logout all sessions
- Audit events contain `request_id` for correlation with API logs.

## 2026.05.26.0808

- P0 hardening of user management:
  - User mutations are now atomic via a central users lock (`create/update/reset/delete/change-password/setup-admin`).
  - Protection of the "last active admin" against race conditions on parallel changes improved.
  - First-run admin setup additionally secured against parallel duplicate creation.

## 2026.05.25.1559

- User management extended:
  - Change own password (`/api/auth/change-password`)
  - Log out sessions: own sessions or (as admin) all sessions (`/api/auth/logout-all-sessions`)
  - Per user, new quick action `Deaktivieren` as the preferred alternative to deleting
- UI added:
  - Users tab shows current user/role and actions for password change + session logout
  - Delete dialog points to "Deactivate" as the preferred way for active users

## 2026.05.25.1552

- Removed legacy auth via `UI_LOGIN_PASSWORD`; authentication is now done exclusively via user accounts (`users.json`).
- Login flow simplified: login always with username + password (no legacy password path anymore).
- Settings cleaned up: removed card `UI-Login & Session`; session timeout is now configurable in `Einstellungen -> Benutzer`.
- Server explicitly ignores remaining `UI_LOGIN_PASSWORD`/`UI_LOGIN_PASSWORD_CLEAR` updates.

## 2026.05.25.1542

- User management extended: a user can now be deleted directly in the tab `Einstellungen -> Benutzer`.
- New API added: `DELETE /api/auth/users`.
- Protection rules on delete: the currently logged-in user cannot be deleted; the last active admin cannot be deleted.
- Sessions of the deleted user are invalidated immediately.

## 2026.05.25.1531

- Release bump for Unraid update detection (packaging-only release).
- No functional code changes compared to `2026.05.25.1522`.

## 2026.05.25.1522

- Role UI gating extended: `viewer` no longer sees active operating actions (start/change jobs, storage tests/mount, restore start, restore test start/planning).
- Navigation hardened: `Einstellungen` is hidden for non-admins; direct access is redirected to Dashboard.
- Dynamic UI elements (cards/buttons rendered after loading) are consistently updated with role permissions via an observer.
- Additional click guard defensively blocks forbidden viewer actions even on dynamically shown controls.

## 2026.05.25.1505

- Issue `#24` implemented: admin user management added to the UI (create users, change role/status, reset password).
- New auth API endpoints: `GET /api/auth/users`, `POST /api/auth/users`, `PUT /api/auth/users`, `POST /api/auth/users/password-reset`.
- Protection rule implemented: the last active admin cannot be deactivated or set to non-admin.
- UI extended: the currently logged-in user including role is shown in the sidebar footer.

## 2026.05.25.1452

- Issue `#23` implemented: server-side role authorization per API route (`viewer`, `operator`, `admin`) with a central guard in `_handle_api`.
- Default hardening: unknown/unmapped API routes require `admin`.
- Compatibility for automations: a valid API token via header/Bearer is still treated as `admin`.

## 2026.05.25.1447

- UI added: new sidebar button `Abmelden`.
- Logout flow connected: button calls `POST /api/auth/logout` and then redirects to `/login`.

## 2026.05.25.1417

- Fix session persistence: session state is now kept consistently in the shared server state (class-wide) instead of request-local.
- Fixes empty `sessions.json` despite successful login and the resulting `HTTP 401` on subsequent requests.

## 2026.05.25.1411

- Fix for sporadic `HTTP 401` on page changes: session store now writes atomically (`sessions.json.tmp` -> `rename`) instead of directly to the target file.
- Made session access thread-safe (locking) and session refresh without file write on every request, to avoid race conditions under parallel requests.

## 2026.05.25.1354

- Fix login/asset MIME: `/ui/*` files are no longer redirected to HTML pages in the logout/setup case.
- Prevents browser errors such as `Uncaught SyntaxError: expected expression, got '<'` and wrong MIME type for JS files on `/login`.

## 2026.05.25.1352

- Fix auth flow after login: with UI login active, a valid UI session now counts directly as API authorization for browser requests.
- This avoids the error `Fehler beim Laden: HTTP 401 Unauthorized` after successful login when the API token cookie is not available in the browser in time.

## 2026.05.25.1347

- Issue `#22` implemented: session handling hardened with persistent session store `config/sessions.json` (including writing with file permissions `600`).
- Session logic extended: idle timeout (configured) plus absolute session lifetime (12h hard limit), including pruning of expired sessions.
- Login/logout improved: session cookie gets `Max-Age`, logout invalidates the session in the persistent store.
- `/api/auth/status` extended with `session_absolute_timeout_minutes`.

## 2026.05.25.1339

- P0 `#21` implemented: user store `config/users.json` introduced (schema v1, file permissions `600` on write).
- First-run admin setup added: new route `/setup-admin` for creating the first admin user.
- Auth flow extended: login now supports username+password from `users.json`; legacy mode with `UI_LOGIN_PASSWORD` remains compatible.
- Bootstrap protection: without existing users and without legacy login, the UI is directed to `/setup-admin`, followed by automatic login.

## 2026.05.23.0854

- Login page visually aligned with Borg UI (card layout, logo, typography, colors).
- Theme support active on login: light/dark/system is taken from the same UI theme preference (`bbui_theme_preference`).

## 2026.05.23.0043

- Fix UI login activation: login checks now read `UI_LOGIN_PASSWORD` and `UI_SESSION_TIMEOUT_MINUTES` from the active `backup.conf` (not only from the server startup configuration), so changes from the settings take effect immediately.

## 2026.05.23.0038

- Settings extended: new section `UI-Login & Session` with configurable fields for `UI_LOGIN_PASSWORD` and `UI_SESSION_TIMEOUT_MINUTES`.
- Security UX improved: UI shows only the state `Passwort gesetzt` (no plain text); an empty password field does not overwrite the existing UI login password.
- UI login can now be explicitly removed via checkbox `UI-Login deaktivieren (Passwort löschen)`.

## 2026.05.23.0033

- Security hardening: optional UI login with session timeout introduced (`UI_LOGIN_PASSWORD`, `UI_SESSION_TIMEOUT_MINUTES`). With login active, authentication is required before UI/API access.
- System health extended: check of sensitive file permissions for `600` on secret-relevant files (`.smb-*.cred`, `.borg-passphrase-*`, `.api-token`, optionally `.ui-auth.json`, `config/settings.json`) including display of deviations.

## 2026.05.23.0015

- API hardening: all `/api/*` endpoints are now protected by API token (header `X-API-Token` / `Authorization: Bearer` or HttpOnly cookie from the UI session).
- Security fix: `/api/settings` no longer returns `GLOBAL_SMTP_PASSWORD` in plain text; `GLOBAL_SMTP_PASSWORD_SET` is provided instead.
- Settings save hardened: an empty SMTP password no longer unintentionally overwrites existing credentials.
- SMTP UI adjusted: field stays empty, but shows the state `SMTP-Passwort (gesetzt)` when a secret exists.

## 2026.05.22.1040

- Restore messages unified: normal hints/status (e.g. `Lade Archive...`, `Prüfe Downloadgröße...`, `Direkt-Download zu groß ...`) now use the same orange hint style.
- Download confirmation for large downloads now uses the native in-app dialog (no browser default dialog anymore in the regular flow).

## 2026.05.22.1023

- Release bump after merge of MR !375 so that Unraid detects a new update.

## 2026.05.22.0948

- Browse & Restore: confirmation for large downloads (`>5 GB`) now uses a native in-app dialog instead of browser/Windows `confirm`.
- Dialog flow integrated into the existing modal design including Cancel/Start and click on backdrop to close.

## 2026.05.22.0923

- Browse & Restore UX improved: a visible loading state (`Prüfe Downloadgröße...`) is now shown during the download precheck.
- If the download precheck is blocked or fails, the message is shown visibly directly in the Browse area.

## 2026.05.22.0911

- Browse & Restore download secured: server-side size check before direct download with thresholds `>5 GB` (confirmation required) and `>20 GB` (hard-blocked, hint to restore to a target folder).
- New API `GET /api/restore/download-check` for download pre-check; UI flow extended with a confirmation dialog for large downloads.

## 2026.05.22.0848

- Browse & Restore download fixed: `borg export-tar` for directory downloads now uses stdout mode (`-`) with a path filter so TAR files are not empty.

## 2026.05.22.0844

- Browse & Restore download: Borg path type detection extended; now also supports short types `d` (directory) and `-` (file) so downloads work on older/differing Borg versions.

## 2026.05.22.0837

- Browse & Restore download fix: directory download now uses `borg export-tar` instead of `borg extract --stdout`, so folder downloads are valid TAR archives again.
- Added path type detection (`file`/`dir`) and adjusted download headers (`application/x-tar` for directories).

## 2026.05.22.0016

- Reports tiles layout adjusted: `seit X Tagen` is now shown consistently on a second line for `Zuwachs 30 Tage` and `Ø Zuwachs/Tag`.

## 2026.05.22.0003

- Reports tooltips extended: now also in `Neue Daten`, `Dauer` and `Status-Verlauf` with context-specific detail values.
- Growth tiles made more robust: `Zuwachs 30 Tage` and `Ø Zuwachs/Tag` use a fallback with short history and show `seit X Tagen` instead of `0/—`.

## 2026.05.21.2351

- Reports extended: tooltips in `Repository-Größe über Zeit` now show date, size, delta to previous day and delta to previous week.
- Reports extended with growth tiles: `Zuwachs 7 Tage`, `Zuwachs 30 Tage`, `Ø Zuwachs/Tag`, `Letzter Zuwachs`.

## 2026.05.21.1645

- Restore select button styling hardened: active state now reliably visible (incl. hover/focus and SVG stroke inheritance).
- Restore step hints (`Bitte zuerst ...`) now shown in warning color instead of neutral text.

## 2026.05.21.1626

- Restore selection UX improved: active selection symbol (`✓`) is highlighted clearly in color.
- `Auswahl entfernen` now fully resets the restore context (selection, target path, mode, pre-check, confirmation, marker).
- Select button supports toggle: clicking an already selected item clears the selection directly.

## 2026.05.21.1619

- Restore wizard flow fixed: selecting a job loads archives in the background but stays in step 1; moving to step 2 now only happens via `Weiter`.
- Step 3 hint added: only one selection (file or directory) is possible at a time.

## 2026.05.21.1613

- Restore hints per step clarified: global error hints are reset on step change and no longer shown permanently across all steps.
- Step 3 (`Auswahl`) extended with a clear symbol hint (`⬇` download, `✓` selection for restore; file or directory).
- Step 5 completion UX improved: after a successful restore, `Zurück` becomes `Schließen` and reloads `Browse & Restore`.

## 2026.05.21.1555

- Restore flow simplified: manual `Vorprüfung ausführen` removed.
- Pre-check now runs automatically when switching to step 5 (`Prüfen & Start`).
- Start remains protected: `Wiederherstellen starten` only after a successful pre-check + confirmation.
- Auto-recheck added: changes to target folder, conflict mode or dry run automatically trigger a new pre-check in step 5.

## 2026.05.21.1547

- Restore selection fixed: second button in the file browser is now `Auswählen` (stays in step 3), moving to `Ziel & Modus` only happens via `Weiter`.
- Restore step bar visually reworked: framed, rounded step badges with clear active highlighting.

## 2026.05.21.1538

- Browse & Restore labels restored (page + navigation to `Browse & Restore`).
- Selection display in the restore wizard extended: type (`Datei`/`Verzeichnis`), path and a short effect hint are shown explicitly.
- Action `Auswahl entfernen` added: resets the selection and returns in a controlled way to the selection step.

## 2026.05.21.1529

- Restore area rebuilt as a guided wizard: fixed step sequence `Job -> Archiv -> Auswahl -> Ziel & Modus -> Prüfen & Start`.
- New step bar with forward/back navigation instead of a scattered single flow.
- Selection is made in the `Auswahl` step and kept visible as `Ausgewählt`.
- Start validation remains strict: complete selection + successful pre-check + confirmation required.

## 2026.05.21.1521

- Restore page UX reworked: clear 2-step flow (`1. Backup durchsuchen`, `2. Wiederherstellen`) with purely German labels.
- New block `Aktuelle Auswahl` shows job, archive, selection count and target folder directly in the restore area.
- Start logic hardened: `Wiederherstellen starten` only with complete selection + successful pre-check + confirmation.
- Texts in the restore flow unified (`Vorprüfung`, `Testlauf`, `Wiederherstellen`).

## 2026.05.21.1358

- Wizard runner USB fix: with `location=usb`, the USB mount is now explicitly checked via the USB profile before `borg create`.
- A missing USB mount now results in a clean skip (instead of `Repository ... does not exist` with exit 2).

## 2026.05.21.1351

- USB/parity skip made robust: skip status is now also saved as `.status` when the skip is triggered outside the `with BackupJob(...)` context.
- Duplicate skip status files prevented: skip status is written only once per run.

## 2026.05.21.1345

- Dashboard summary fixed: `Warnungen` no longer additionally counts `Übersprungen`; `skipped` stays separate.

## 2026.05.21.1325

- Skipped runs implemented as their own status `skipped` (incl. `skip_reason_code`/`skip_reason_text` in status files).
- Parity/USB skips now write regular `.status` entries and therefore appear in history/dashboard instead of only a mini log.
- History extended: new status filter `Übersprungen`, badge label adjusted and skip reason visible in detail.
- Dashboard/Jobs extended: `Übersprungen` as its own status incl. display of the skip reason.
- Reports/mail status mapping added: `skipped` is displayed consistently.

## 2026.05.21.1306

- Parity skip in live log clarified: with active parity, `Backup wird übersprungen` incl. action/progress is now explicitly logged.

## 2026.05.21.1302

- Wizard runner parity handling fixed: `ABORT_ON_PARITY_CHECK` is now evaluated instead of always checking parity.
- With parity abort disabled, the job continues after SMB mount/repo init into the actual backup phase (`Validierung`/`borg create`) again.
- Runner logging added: clear status line showing whether the parity check is enabled or disabled.

## 2026.05.21.1016

- Import/Export UI simplified: reduced to 6 actions (Jobs export/preview/import, SMB export/preview/import).
- Preview states decoupled: loading a jobs preview clears the SMB preview and vice versa (no more mixed display).
- File selection hardened: type prefix check for encrypted files (`bbui-jobs-secure-*`, `bbui-profile-secrets-*`) with a clear error message for the wrong file.

## 2026.05.21.0941

- Jobs import/export extended: new encrypted jobs bundle flow (`bbui-job-bundle-secure-v1`) incl. job passphrase files.
- New API endpoints for encrypted job bundles: `/api/settings/jobs-export-secure`, `/api/settings/jobs-import-secure-preview`, `/api/settings/jobs-import-secure`.
- Secure import automatically restores job passphrases after import with file permissions `0600`.
- SMB/SSH secrets import extended: manual profile mapping per secret entry (`map-to-profile`) in the preview dialog.

## 2026.05.21.0906

- Import/Export extended: new two-step SMB/SSH secrets flow with a separate, encrypted package (`bbui-profile-secrets-v1`).
- New `manifest`-based mapping via `profile_type + profile_key + secret_type` (no file name match).
- New API endpoints: `/api/settings/profile-secrets-export`, `/api/settings/profile-secrets-preview`, `/api/settings/profile-secrets-import`.
- Settings UI extended: preview and selection dialog for SMB/SSH secrets with status (`vorhanden`, `abweichend`, `fehlt`, `Profil fehlt`) and import mode `skip|overwrite`.

## 2026.05.21.0839

- Issue #6 test coverage added: new `unittest` contract tests for API errors/logging (`tests/test_issue6_api_contract.py`).
- Covered among others: secret masking, context resolution (body/query), exception->HTTP mapping and `X-Request-Id` header on success.

## 2026.05.21.0028

- Logging context extended: `job_key`, `profile_key`, `location` are now also read from query parameters.
- `GET /api/jobs/running` automatically adds running `job_key` values (if any) to the success log.

## 2026.05.21.0021

- Issue #6 logging extended: structured success logs (`API ok`) with `request_id`, HTTP method/path, runtime (`duration_ms`), response size and context (`job_key`, `profile_key`, `location`).

## 2026.05.21.0016

- Issue #6 logging hardening: secret masking now also applied to error log context fields (`job_key`, `profile_key`, `location`).

## 2026.05.21.0000

- API error format unified (P0): responses now return `code`, `message`, `details`, `request_id` (plus `error` still for compatibility).
- API error handling extended: `ValueError->400`, `FileNotFoundError->404`, `PermissionError->403`, otherwise `500`.
- Error logging improved: `request_id` + context (`job_key`, `profile_key`, `location`) and simple secret masking for error messages.

## 2026.05.20.2324

- SMB profile check: step order changed to `Port -> Auth -> Temporärer Mount -> Share -> Schreibtest -> Unmount`.
- SMB profile check: after the first failure, subsequent steps are shown as `Nicht getestet` instead of `Fehler`.

## 2026.05.20.2316

- SMB profile UI: status indicator next to `Entfernen` removed (no more duplicate OK/error display).
- SMB profile check: on failure, `Temporärer Mount möglich` now only shows `Fehler - SMB Test-Mount fehlgeschlagen`; technical details remain under `Details anzeigen`.
- SMB profile check: line spacing and wrapping of error messages improved.

## 2026.05.20.2307

- SSH profile UI: success text box below the check actions removed (no more duplicate info); only the SMB-style check block remains as status display.
- SSH profile UI: card title changed to `SSH Setup & Check`.

## 2026.05.20.2305

- SSH profile UI: success text box below the check actions removed (no more duplicate info); only the SMB-style check block remains as status display.
- SSH profile UI: card title changed to `SSH Setup & Check`.

## 2026.05.20.2257

- SSH profile UI: contradictory duplicate status display removed; only the real check block (SMB style) remains as the status source.

## 2026.05.20.2251

- SSH storage test: disruptive OpenSSH noise lines about `known_hosts ... Operation not permitted` are filtered from detail messages; only relevant error causes are shown.

## 2026.05.20.2244

- SSH profile status display aligned with the SMB design: structured check rows with `OK/Fehler` and a short text per check step.
- SSH profile: `Details anzeigen` added for test/diagnostic output.

## 2026.05.20.1628

- Storagebox wizard persistence improved: for `ssh://` repo URIs without a user, saving now writes the user from the selected storage profile into the URI (`user@host`).

## 2026.05.20.1621

- SSH setup UI: `Status prüfen` no longer runs a connection test but only checks key/public key (manual test remains via `Verbindung testen`).
- SSH setup UI: target type hints/override removed, interface simplified.
- SSH setup UI: clearer status label (`SSH-Setup Status`).

## 2026.05.20.1609

- UI Settings/SSH profiles: tab renamed from `Storagebox` to `SSH-Profile`.
- UI Settings/SSH profiles: `Zugangsdaten` card removed (data maintenance happens via storage profiles).
- UI Settings/SSH profiles: setup area slimmed down (compact status + `Verbindung testen` directly with the actions).

## 2026.05.20.1552

- Storage profiles extended: each profile can now maintain its own SSH key path (`ssh_key_path`).
- Storagebox setup actions (key status/generate/public/deploy/test) now work per profile instead of only with the global `BORG_SSH_KEY`.
- Settings/Storagebox UI extended: profile selection in setup and SSH key field directly in the storage profile.

## 2026.05.20.1211

- Jobs import extended: settings payload (USB/SMB profiles) with preview and mode selection (`ignore`/`merge`/`replace`).
- Default behavior is now `merge` with `skip` on conflicts; conflicts can be set per profile to `overwrite` or `rename`.
- Before applying settings from the import, a `settings.json` backup is created automatically; the import result shows applied/conflict counters.

## 2026.05.20.1154

- Profile storage migrated: USB/SMB profiles are now stored in `config/settings.json`; legacy keys `USB_PROFILES_JSON`/`SMB_PROFILES_JSON` are removed from `backup.conf`.
- Settings API/runtime unified: reading/writing profiles now goes centrally through `settings.json` (incl. SMB mount workflows).
- Jobs export/import extended: bundle now additionally contains `settings_payload` (SMB/USB profiles), import can restore it.
- Config backups remain change-based: snapshot only on an actual file change (no backup for no-op migrations).

## 2026.05.20.1018

- SMB profile delete dialog aligned with the job delete style: warning + options + confirmation input in one dialog, red `Löschen` button.

## 2026.05.20.1004

- SMB profile removal UX reworked: one combined dialog (unmount, mount point cleanup, credentials cleanup) instead of multiple prompts; removal then saves directly so profiles do not reappear after refresh.

## 2026.05.20.0957

- SMB profile removal extended: optional deletion of the credential file (`.smb-<key>.cred`) added, selectable separately and explicitly requiring confirmation.

## 2026.05.20.0950

- SMB profile removal in settings now uses the existing UI dialog instead of browser `alert`/`confirm` (consistent dialog flow incl. optional mount point cleanup).

## 2026.05.20.0900

- SMB profile lifecycle: when removing an unused SMB profile, the mount point can optionally be cleaned up as well (only if not mounted and empty).
- Release/MR workflow added: new preflight script `plugin/mr-preflight.sh` checks the delta against `origin/main` and push sync to avoid "MR contains no changes".
- Help/docs added: SMB mount point behavior after unmount and recommended cleanup documented.

## 2026.05.20.0822

- System health/CIFS check improved: counts as OK if CIFS is already loaded or available as a kernel module.
- UI detail text for CIFS clarified (`geladen` / `verfügbar (lädt beim ersten Mount)` / `fehlt`).

## 2026.05.19.2352

- Help/docs extended with SMB: quickstart, wizard options (`smb`, mount/unmount), storage behavior (mount as prerequisite for repo test) and SMB troubleshooting added.

## 2026.05.19.2339

- Storage/SMB fine-tuning: mount status (`Gemountet`/`Nicht gemountet`) is now in the profile row directly next to the share URL instead of below it.
- Storage/SMB fine-tuning: SMB repository sub-list now uses the same gray card background as the other storage lists (no more white block).

## 2026.05.19.2332

- Storage/SMB layout reworked: SMB profile header (share + mount status + actions) and repository list are now visually separated, with clear rows/spacing for better readability.
- SMB repositories are displayed within an indented sub-block per profile; mobile display of the SMB header row improved (wrap instead of overflow).

## 2026.05.19.2327

- Storage/SMB restructured: SMB repositories are now shown per SMB profile in the storage block (analogous to Local/USB/Storagebox).
- Repository test for SMB now happens at repo level per entry; if the share is not mounted, the test button is disabled (`Erst SMB mounten`).
- SMB mount status in storage now only serves as an executability prerequisite (mount/unmount separately per profile).

## 2026.05.19.2316

- Wizard extended: SMB mount options are now visible in step 2 (`mount_before_run`, `unmount_after_run`) and can be saved per job.
- Wizard edit added: existing SMB mount options are now correctly loaded from the metadata when editing a job.

## 2026.05.19.2311

- UI cosmetics Dashboard/Jobs: location badge for `SMB` added (`.loc-badge.smb`), visually aligned with Local/USB/Storagebox.

## 2026.05.19.2304

- SMB profile UI fix: `jobs_count`/`job_refs` are preserved when normalizing profile data; the `Jobs: X` display now shows the backend value correctly instead of always `0`.

## 2026.05.19.2254

- SMB profile job counter fixed further: now additionally considers legacy job folder `.../jobs` (not only `.../config/jobs`) and thus counts SMB jobs correctly in older/differing layouts.
- SMB profile mapping unified: key lookup for `jobs_count` is now case-insensitive everywhere.

## 2026.05.19.2245

- SMB profile counter hardened further: additional recursive search for `config/jobs` under the usual `/boot/config/...` roots to reliably capture differing runtime layouts.

## 2026.05.19.2242

- SMB profile counter fixed: `Jobs: X` now considers additional job metadata paths (canonical, conf-based, GLOBAL_DATA_DIR-based) for robust detection in different runtime layouts.

## 2026.05.19.2233

- SMB profile job counter corrected: SMB jobs are now also assigned correctly when the repo path is resolved via `repo.conf_key` from `backup.conf`.

## 2026.05.19.2222

- Storage/SMB UI cosmetics: mount status as a compact badge instead of a wide bar.
- Storage/SMB: test/action status remains visible per profile after refresh.
- Storage/SMB: own coloring added, analogous to Local/USB/Storagebox.

## 2026.05.19.2215

- SMB profile mapping hardened: job usage is detected more robustly (incl. repo/mount path matching) so that `Jobs: X` is displayed correctly.
- History filter extended: location now supports `SMB` and `Custom`; type filter extended with `Custom`.
- Storage extended with its own SMB section with profile status (mounted/not mounted) and actions `Mount`, `Unmount`, `Test`.
- New API endpoint for SMB storage actions: `POST /api/storage/smb-action`.
- Restore tests extended: location `SMB` available and optional auto-mount/unmount logic added per SMB job run.

## 2026.05.19.2151

- SMB integrated into restore/browse/manual check: SMB jobs now ensure the mount also outside the runner.
- SMB job options `mount_before_run` and `unmount_after_run` added (wizard metadata + runner behavior).
- System health extended: checks availability of `mount/umount` and CIFS support.
- Secrets transfer extended: export/import now also includes SMB credential files (`.smb-*`).
- Jobs/Dashboard: own location section for SMB jobs.
- SMB profile delete protection: removal blocked while profiles are still referenced by jobs (incl. UI hint).
- Release with SMB integration and consistency fixes (restore/check, profile lifecycle, system checks, UI grouping).

## 2026.05.19.2016

- SMB port check implemented without `nc` (native Python socket check on TCP 445) so that Unraid without netcat no longer produces an error message.

## 2026.05.19.2011

- SMB status check fixed: `checks` field is again delivered correctly in the SMB result (`checks` error fixed).
- SMB profile row made more compact (smaller field/button heights, tighter spacing, better width distribution).

## 2026.05.19.2003

- SMB profiles in settings made more compact: required fields now in one row.
- Optional SMB fields (`vers`, `sec`) implemented as a collapsible section per profile.
- SMB status check extended: clear check matrix per profile (Port/Auth/Share/Mount/Write/Unmount) with details view.

## 2026.05.19.1920

- SMB mount options extended: profile fields `vers` (default `3.0`) and `sec` (optional) added.
- SMB test mount now uses `vers/sec`; on failures, the feedback per tested SMB version is clearly displayed.
- Share normalization hardened (`share` without leading slash) to avoid `Invalid argument` with `mount.cifs`.

## 2026.05.19.1915

- SMB status check extended: if the path is not mounted, an active test mount (incl. write test) is now performed and then unmounted again.
- This allows the SMB connection to be verified end-to-end before the runner.

## 2026.05.19.1905

- Phase C2 SMB runner: `location=smb` mounts SMB automatically before the backup and unmounts after the run (incl. cleanup on errors).
- Locking extended: SMB profiles are locked as their own resource (`smb-mount:<profile>`) to avoid parallel mount races.
- SMB status check automatically creates missing mount paths under `/mnt/remotes/...` (instead of a hard existence error).

## 2026.05.19.1840

- SMB profile UX simplified: no manual `password_file` field in the UI anymore.
- New SMB password field (masked): on save, `/boot/config/borg-backup/secrets/.smb-<key>.cred` is created/updated automatically.
- Existing passwords are kept if no new password is entered when editing.

## 2026.05.19.1827

- Phase C1 SMB profiles extended: `username` and `password_file` as required fields in the settings tab.
- SMB status check now additionally checks the credentials file (exists/readable, `username=` + `password=` present).
- SMB validation hardened: incomplete profiles and non-absolute password file are clearly rejected.

## 2026.05.19.1814

- Phase B wizard: new location `SMB` with profile selection in the wizard (analogous to USB).
- Wizard generates the repo path for SMB from the profile mount (`<mount_path>/borg-backup-<type>`), incl. validation when the profile is missing.
- Job metadata extended with `smb_profile_key`; load/edit correctly pre-selects the SMB profile again.
- Job/check base compatibility: `smb` allowed as a valid location in job discovery/runner.

## 2026.05.19.1800

- Phase A SMB base structure: new settings tab `SMB-Profile` with CRUD, storage in `SMB_PROFILES_JSON` and basic validation.
- New API endpoint `/api/settings/smb-profiles-status` for SMB profile checks (path exists, directory, mounted as SMB).
- `backup.conf` defaults and settings output extended with `SMB_PROFILES_JSON`/`smb_profiles`.

## 2026.05.19.1509

- Storage connection test extended: for Synology/Generic now additionally checks `borg --version` on the target system.
- With missing remote Borg, a clear error message: `Remote-Borg fehlt ... borg installiert`.
- UI status shows new step `Borg: OK/FEHLER` in `Status pruefen` and `Verbindung testen`.

## 2026.05.19.1445

- Hotfix wizard preview: duplicate `params` declaration in `_wizardPreview()` removed (fixes `can't access lexical declaration 'params' before initialization`).

## 2026.05.19.1440

- Wizard: `create_repo_if_missing` is now enabled by default for `storagebox` (like local/USB) so new remote repositories can be initialized automatically.
- Protection for remote init: creating a Storagebox repo is only allowed with explicit confirmation in the wizard and is validated server-side for a valid `ssh://` URI + base path.

## 2026.05.19.1407

- Deploy dialog: `Abbrechen`/`Schließen` get a direct `onclick` fallback so the dialog always responds.

## 2026.05.19.1401

- Hotfix deploy PTY: interactive key deploy now uses `pty.fork()` instead of `Popen(openpty)` so SSH gets a real controlling TTY.
- Expected effect: password prompt remains interactively available instead of an immediate `Permission denied` abort.

## 2026.05.19.1354

- Rebuild release after merge of MR !275, without additional code changes.
- Serves as a clean, newly versioned test basis for deployment validation.

## 2026.05.19.1337

- Hotfix deploy auth: interactive SSH deploy enforces password/keyboard-interactive (pubkey disabled for the deploy session) to avoid immediate `Permission denied` aborts.
- Hotfix deploy TTY: deploy process runs in its own session (`start_new_session`) for more stable prompt handling.
- Hotfix cancel: `Abbrechen` closes the dialog locally right away and ends the session asynchronously.

## 2026.05.19.1331

- Hotfix interactive key deploy: SSH now starts with TTY (`-tt`) and password authentication order for stable prompt input.
- Deploy dialog: `Senden` now clearly reports when the session has already ended.
- Deploy dialog: `Abbrechen` ends the session and closes the dialog immediately.

## 2026.05.19.1319

- Interactive key deploy implemented without `sshpass` (TTY-based, standard tools only).
- New deploy console dialog with live output, input, cancel and completion status.
- Passwords are processed in RAM only (no storing/logging), incl. session timeout.
- Target type override for deploy added (Auto/Storagebox/Synology/Generic).

## 2026.05.19.1313

- Storage target detection added: automatic classification into `storagebox`, `synology` or `generic` (heuristic + optional probe hint).
- Storagebox setup shows the detected target type incl. detection hint in the UI.
- Status/connection test output now additionally contains the detected target type.

## 2026.05.19.1203

- Hotfix wizard USB hint: correct warning class (`warning-state`) set so the color highlighting is visible.

## 2026.05.19.1158

- Wizard USB hint: "No USB profile available ..." is now displayed as a prominent warning box.
- When a profile exists, the hint stays compact as normal info text.

## 2026.05.19.1151

- Wizard: validation hints (e.g. empty required fields) clearly highlighted.
- Error texts in the wizard are now compact with a colored background/border instead of inconspicuous default text.

## 2026.05.19.1136

- USB profiles: warning hint only for a truly empty profile list; tab order adjusted (near Storagebox).
- USB profiles: new **Check status** check (path exists, directory, mounted) with result per profile.
- Wizard/job metadata: `usb_profile_key` is saved and used for preselection when editing.
- Config writing hardened: values are quoted robustly (fix for JSON strings such as `USB_PROFILES_JSON`).

## 2026.05.19.1116

- Settings: new tab **USB profiles** (multiple profiles with name + mount path).
- Wizard: with `Location=USB`, profile selection via dropdown; repository path is built automatically from profile + type.
- Wizard validation: USB jobs are blocked as long as no USB profile exists.

## 2026.05.19.1013

- Help/docs: quickstart considerably extended (settings, job creation, schedule, first run, history/reports).
- Notes in the docs section clarified (e.g. Python note for Unraid CA).

## 2026.05.19.0916

- New page **Help & Documentation** added to the UI.
- Docs are loaded from `ui/docs/help.md` and rendered in the UI.
- Supports visual content: images via Markdown `![Alt](/ui/docs/images/...png)`.

## 2026.05.19.0901

- Control page: direct installation link for Python removed.
- Note remains: please install `Python 3 for Unraid` via Unraid Apps.

## 2026.05.19.0851

- Control page: now checks whether `python3` is present.
- If Python is missing, shows a clear warning incl. a hint to the plugin `Python 3 for Unraid`.
- Start/restart are disabled on the control page while Python 3 is missing (also intercepted server-side).

## 2026.05.15.2207

- Storagebox setup flow refined: less duplicate info and clearer action results.
- `Status prüfen` runs an overall check (key/public + connection) with a clear OK/FAIL summary.
- `Key erzeugen` shows stable feedback; `Public Key` is now a toggle (show/hide).
- `Verbindung testen` delivers clearly separated, unambiguous output.

## 2026.05.15.2215

- Phase 4 Import/Export 2.0:
  - Jobs import preview with job list (name, type, location, schedule, features).
  - Conflict strategy per job (skip/overwrite/rename) + selective job import.
  - Passphrase conflicts visible (present/missing/differing) via SHA256 metadata.
  - Secrets backup preview + selective import (per file).
  - New endpoints: `/api/settings/jobs-import-preview`, `/api/settings/secrets-backup-preview`.

## 2026.05.15.2222

- Phase 5 Wizard UX:
  - Description hint shortened to "The Description field allows Markdown."
  - Info button added to the description field.
  - Help dialog with Markdown basics and example text.

## 2026.05.15.2236

- Wizard source paths: autocomplete for directories under `/mnt` added.
- Enter accepts the current suggestion as a path; entries appear as a removable chip.
- Server-side validation added: source path must exist and be a directory.

## 2026.05.15.2244

- Release for merged fix: stable height in the wizard's source path autocomplete (no jumping suggestion window).

## 2026.05.15.2249

- Wizard source path autocomplete: suggestion window now always reserves the same space (no layout jump while typing).

## 2026.05.15.2254

- Wizard dialog: uniform step size introduced (based on step 2), no size change between steps 1-7.
- Overflow is scrolled within the step area instead of changing the modal height.

## 2026.05.15.2258

- Wizard step 2: clear scroll hint added so that further settings are immediately noticeable.

## 2026.05.15.2311

- Wizard source path autocomplete:
  - visible preview limited to 4 entries
  - arrow key navigation automatically scrolls the active entry into view

## 2026.05.15.2324

- Wizard source path autocomplete: suggestion limit raised from 25 to 100 so that all directories under /mnt/user are visible.

## 2026.05.15.2330

- <Short change 1>
- <Short change 2>

## 2026.05.15.2156

- Settings design polish for phase 3: tabs visually reworked (hover/active/focus, dark/light consistent).
- Storagebox setup as clearer step cards with status badges (OK/Open) and a more structured action bar.

## 2026.05.15.2145

- Release provided for merged phase 3 changes (settings tabs, Storagebox setup UX, UI dialogs instead of prompt/confirm).

## 2026.05.15.2135

- Phase 2 started:
  - History pagination (20 entries/page) with back/next.
  - Jobs: `enabled` fully usable (enable/disable in the menu, disabled jobs cannot be started, schedule is switched off when disabling).
  - Job delete dialog extended: optionally delete only the job or additionally remove artifacts (status/logs/restore test).

## 2026.05.15.2128

- Weekly snapshot refinement: weekly report forces a snapshot write (`force_snapshot_write`) before sending the mail, even if size values have not changed.

## 2026.05.15.2121

- Refinement fix: weekly report now forces a snapshot write even without a size change (`force_snapshot_write`) so that `weekly-snapshots.json` is reliably updated when sending.

## 2026.05.15.2118

- Weekly report endpoint now actively refreshes the status data before sending.
- As a result, `weekly-snapshots.json` is reliably written for manual/cron-based weekly reports.

## 2026.05.15.2111

- Fix `weekly-snapshots.json`: snapshot file is written reliably again.
- Snapshot path standardized to `${STATUS_DIR}/../weekly-snapshots.json` and maintained in parallel, compatibly, in the legacy path `${STATUS_DIR}/weekly-snapshots.json`.
- Reading primarily uses the new path and falls back to the legacy file.

## 2026.05.15.2104

- Performance: new lightweight endpoint `/api/setup-status`; dashboard/jobs no longer use the expensive `/api/settings` call for setup gates.
- Restore tests phase 1:
  - Manual start now always runs immediately (`--force`), interval check is only used for scheduled runs.
  - Restore test entries can be deleted per job in the UI.
  - When deleting a job, the associated `*.test` file is removed too.
  - Start dialog shows concrete job names for a single selection instead of just "X selected jobs".

## 2026.05.13.2255

- Fix Storagebox connection test: shell write test correctly normalizes `STORAGEBOX_BASE_PATH` for the restricted shell.
- Borg URI with `/./...` remains unchanged; test commands use a compatible relative path.

## 2026.05.13.2247

- Fix Storagebox connection test: result/error message stays visible and is no longer hidden immediately by the automatic settings refresh.

## 2026.05.13.2243

- Hotfix: unresolved merge conflict markers in the plugin XML (`.plg`) removed.
- Fixes update detection/parsing in Unraid.

## 2026.05.13.2236

- Storagebox SSH auth status made more robust: login counts as OK as long as no explicit auth/network errors are detected.
- OpenSSH PQ warning is treated as a hint and no longer blocks the setup status.

## 2026.05.13.2228

- Storagebox connection test hardened to a confirmed command list: `mkdir`, `touch`, `stat`, `rm`, `rmdir`.
- Improves the reliability of the write test on the restricted Storagebox shell.

## 2026.05.13.2218

- Fix Storagebox wizard: SSH auth test now uses a Storagebox-compatible command (`help`) instead of `true`.
- Connection test switched to a compatible write test (`mkdir` + `rmdir` probe directory).
- Fixes the status error "Command not found" on Hetzner Storagebox.

## 2026.05.13.2213

- Phase B Storagebox wizard added:
  - Check/generate SSH key, show public key, optional key deploy via password, connection test.
- New API endpoints: `/api/storagebox/key-status`, `/api/storagebox/key-generate`, `/api/storagebox/key-public`, `/api/storagebox/key-deploy`, `/api/storagebox/test`.
- Setup status display in settings + wizard hint extended with SSH status.

## 2026.05.13.2204

- Phase A Storagebox UX: profile fields added (`STORAGEBOX_HOST`, `STORAGEBOX_PORT`, `STORAGEBOX_USER`, `STORAGEBOX_BASE_PATH`).
- With `location=storagebox`, the wizard builds the repository URI automatically from the profile.
- Technical repo field for Storagebox set to readonly, incl. a clear hint for an incomplete profile.
- Step 2 validation blocks with an understandable error message if the Storagebox profile is incomplete.

## 2026.05.13.2200

- Hotfix jobs loading: `iconKey` is again correctly initialized locally in `renderJobCard()`.
- Accidental global `iconKey` declaration removed (fixes `can't access lexical declaration ... before initialization`).

## 2026.05.13.2141

- Hotfix jobs page: JS error `can't access lexical declaration 'iconKey' before initialization` fixed.
- `iconKey` is again correctly initialized in `renderJobCard()`; faulty global declaration removed.

## 2026.05.13.2137

- Fix jobs icon regression: an invalid `job.icon` now correctly falls back to the type icon (`backup_type`) again.
- With "Automatic", the wizard no longer saves a forced icon and loads missing icons as empty (auto mode).

## 2026.05.13.1811

- Wizard: added live icon preview (instant display of the chosen/automatic icon selection).
- Extended icon list (including database, server, home, music, video, documents, code, camera, USB, security).
- Jobs keep the existing behavior with fallback to the type icon when no custom icon is set.

## 2026.05.13.1806

- Fix: resolved `/api/jobs` HTTP 500 after the icon feature.
- Cause: internal job factory call with `icon=...`, but the function signature had no `icon` parameter.
- Job loading works again, icon metadata is applied correctly.

## 2026.05.13.1804

- Jobs/Wizard: added icon selection without additional dependencies.
- The chosen icon is stored in the job metadata file (`icon`) and used in the jobs view.
- The fallback remains the type-based default (when no icon is chosen).

## 2026.05.13.1757

- Storage traffic light fully removed (API/backend/UI), because runtimes were too long in practice.
- Storage uses the previous fast, manual repository test via the test button again.

## 2026.05.13.1711

- Theme Slice 2: improved light theme contrast (status/location badges, running outline, status box border, job description color, dropdown shadow).
- Converted more hard-coded colors to theme variables for consistent dark/light behavior.

## 2026.05.13.1703

- Theme Slice 1: added switchable UI theme (Dark/Light/System).
- Theme preference is stored locally (`localStorage`) and applied at startup.
- Added basic light theme tokens in `ui/style.css`.

## 2026.05.13.1655

- Fix jobs empty state: the `Ersten Job erstellen` button additionally gets a direct click binding as a fallback.
- This way the wizard opens reliably even if the delegated event binding fails in rare cases.

## 2026.05.12.2037

- Phase 4 Slice 11: switched restore tests details and core settings link to event delegation.
- Removed inline `onclick` in restore tests rows/entry headers (`data-rt-action` + `onRestoreTestsContentClick()`).
- Setup warning link now uses `data-core-action="goto-settings"` instead of inline JavaScript.

## 2026.05.12.2027

- Phase 4 Slice 10: switched storage and settings action buttons to event delegation.
- Removed inline `onclick` in `storage.js`/`settings.js` (repo test, import/export, config backups, SMTP test, send weekly report).
- Actions run via `data-storage-action`/`data-settings-action` and central click handlers.

## 2026.05.12.2020

- Phase 4 Slice 9: switched history table to event delegation.
- Removed inline `onclick` for row expand and log open.
- Actions run via `data-history-action` + `onHistoryContentClick()`.

## 2026.05.12.2014

- Phase 4 Slice 8: switched Browse & Restore breadcrumb and file list to event delegation.
- Removed inline `onclick`; actions run via `data-restore-action` + `onRestoreBrowserClick()`.
- Behavior unchanged (browse/download/restore), but more stable decoupling with dynamic rendering.

## 2026.05.12.1938

- Phase 4 Slice 7: switched job card actions to event delegation (`data-jobs-action` + `onJobsGridClick()`).
- Removed inline `onclick` in the generated jobs HTML (start/log/menu/edit/adopt/schedule/delete).
- Behavior unchanged, but cleaner separation between markup and event logic.

## 2026.05.12.1925

- Phase 4 Slice 6: switched the confirm modal in the jobs area to a central action state (`start`/`delete`).
- No more dynamic switching of `modal-confirm-btn.onclick`; the primary action runs via `confirmModalPrimaryAction()`.
- Enter handling in the confirm input uses the same dispatch path.

## 2026.05.12.1911

- Wizard fix: passphrase button `Kopieren` with robust fallback (also without `navigator.clipboard`/secure context).
- Restore tests: `Jetzt testen` now uses a UI confirm modal instead of the browser default dialog.

## 2026.05.12.1857

- Phase 4 Slice 5: removed remaining inline event handlers from `ui/index.html`.
- Added central event bindings in `_initApp()` for wizard, schedule, restore tests, jobs log and settings actions.
- Behavior unchanged, but cleaner event structure and less global HTML coupling.

## 2026.05.12.1847

- Fix wizard save path: job metadata is now always written to the canonical jobs path under `/boot/config/borg-backup/config/jobs` when editing/saving.
- This reliably persists description changes in the correct job JSON (also with runtime script paths).

## 2026.05.12.1838

- Wizard fix: the description is now saved reliably when editing, even if the job was initially created without a description.
- The cause was a race during asynchronous prefilling; the form is now briefly disabled while loading.

## 2026.05.12.1818

- Phase 4 Slice 4: removed inline handlers for wizard/schedule modal buttons.
- Frequency/weekday buttons (wizard + schedule modal) wired centrally via `data-*` and event binding.
- Behavior unchanged, only decoupling from inline JavaScript.

## 2026.05.12.1809

- Phase 4 Slice 3: removed inline handlers in the restore/confirm modal area.
- Event binding for restore selectors, precheck/start, confirm checkbox and modal actions centralized in `_initApp()`.
- Behavior unchanged, including Enter handling in the delete confirm input.

## 2026.05.12.1802

- Phase 4 Slice 2: removed further inline handlers (storage check, history filter, reports selector/Borg info button).
- Added the event binding for these centrally in `_initApp()`.
- Behavior unchanged, only decoupling from inline JavaScript.

## 2026.05.12.1744

- Phase 4 Slice 1: removed first inline handlers from `ui/index.html` (navigation, mobile header/backdrop, refresh buttons on dashboard/jobs/history).
- Event binding for these placed centrally in `_initApp()`.
- Behavior unchanged, only decoupling from inline JavaScript.

## 2026.05.12.1736

- Phase D3 completion: documented refactor status and remaining items in `docs/refactor-phase-d.md`.
- Contains target picture, already implemented D1/D2 slices, global compatibility inventory and next steps.

## 2026.05.12.1729

- Phase D2 (Slice 4): `wizard.js` writes schedule data preferably via `BBUI.core.*`.
- Global fallbacks remain active (compatible transition).
- No functional change, just another decoupling step.

## 2026.05.12.1723

- Phase D2 (Slice 3): `restore-tests.js` uses schedule data preferably via `BBUI.core.*`.
- Global fallbacks remain active (compatible transition).
- No functional change, just another decoupling step.

## 2026.05.12.1716

- Phase D2 (Slice 2): `dashboard.js` and `jobs.js` use core data preferably via `BBUI.core.*`.
- Global fallbacks are retained (compatible transition).
- No functional change, just a decoupling step.

## 2026.05.12.1708

- Phase D2 (Slice 1): additionally registered core functions under `BBUI.core.*`.
- Backward compatible: existing global calls remain usable unchanged.
- Preparation for further decoupling without functional change.

## 2026.05.12.1649

- Phase D1: moved core navigation/setup gates to `ui/js/core/app-core.js`.
- Bootstrap now additionally loads the core module `ui/js/core/app-core.js`.
- `ui/app.js` is slimmed down further (shell + init + log viewer).

## 2026.05.12.1633

- Phase C core cleanup: moved shared format/DOM helpers from `ui/app.js` to `ui/js/utils/format.js` and `ui/js/utils/dom.js`.
- Removed unused legacy code (`highlightPython`) from `ui/app.js`.
- No functional change, just structural cleanup.

## 2026.05.12.1617

- app.js refactor phase B: moved dashboard logic to `ui/js/pages/dashboard.js`.
- Bootstrap now additionally loads the page module `ui/js/pages/dashboard.js`.
- Functional behavior remains unchanged (structural extraction).

## 2026.05.12.1604

- app.js refactor phase B: moved jobs logic to `ui/js/pages/jobs.js`.
- Bootstrap now additionally loads the page module `ui/js/pages/jobs.js`.
- Functional behavior remains unchanged (structural extraction).

## 2026.05.12.1423

- Fix job detection: custom/newly created backup jobs are no longer filtered out as utility.
- Browse & Restore and Manual Borg Check display these jobs correctly again.

## 2026.05.12.1410

- app.js refactor phase B: moved wizard logic to `ui/js/pages/wizard.js`.
- Bootstrap now additionally loads the page module `ui/js/pages/wizard.js`.
- Functional behavior remains unchanged (structural extraction).

## 2026.05.12.1357

- app.js refactor phase B: moved history logic to `ui/js/pages/history.js`.
- Bootstrap now additionally loads the page module `ui/js/pages/history.js`.
- Functional behavior remains unchanged (structural extraction).

## 2026.05.12.1353

- Settings: after saving, the list under "Config backups & rollback" is reloaded immediately.
- New backup snapshots are thus visible right away without changing pages.

## 2026.05.12.1343

- app.js refactor phase B: moved settings logic to `ui/js/pages/settings.js`.
- Bootstrap now additionally loads the page module `ui/js/pages/settings.js`.
- Functional behavior remains unchanged (structural extraction).

## 2026.05.12.1323

- Fix storage test: the passphrase is now resolved via the matching job metadata (repo-based), including `_local`, `_usb`, `_storagebox`.
- Fallback to global legacy keys only if no matching job is found.

## 2026.05.12.1310

- app.js refactor phase B: moved storage and manual Borg check logic to `ui/js/pages/storage.js`.
- Bootstrap now additionally loads the page module `ui/js/pages/storage.js`.
- Functional behavior remains unchanged (structural extraction).

## 2026.05.12.1302

- app.js refactor phase B: moved reports logic to `ui/js/pages/reports.js`.
- Bootstrap now additionally loads the page module `ui/js/pages/reports.js`.
- Functional behavior remains unchanged (structural extraction).

## 2026.05.12.1249

- app.js refactor phase B: moved restore tests logic to `ui/js/pages/restore-tests.js`.
- Bootstrap now additionally loads the page module `ui/js/pages/restore-tests.js`.
- Functional behavior remains unchanged (structural extraction).

## 2026.05.12.1225

- Refactor fix: app initialization now also runs when `app.js` is loaded after `DOMContentLoaded` has already fired.
- Fixes empty dashboard after UI start/F5 in bootstrap loader mode.

## 2026.05.12.1216

- app.js refactor phase B: moved Browse & Restore logic from `ui/app.js` to `ui/js/pages/restore.js`.
- Bootstrap now additionally loads the page module `ui/js/pages/restore.js`.
- Functional behavior remains unchanged (structural extraction).

## 2026.05.12.1154

- app.js refactor phase A: introduced new entry script `ui/js/app-main.js`.
- Created basic structure for future modules (`ui/js/api`, `ui/js/utils`).
- `ui/index.html` now loads the new bootstrap entry point; runtime behavior remains unchanged.

## 2026.05.12.1128

- Browse & Restore: removed duplicate loading indicator (spinner stays, additional text above is dropped).

## 2026.05.12.1112

- Browse & Restore: a visible spinner is now shown in the file area when loading large archives.

## 2026.05.12.1108

- Browse & Restore: new option `Original Owner/Group beibehalten` in the restore wizard.
- Restore API: `preserve_owner` controls the metadata mode (keep backup metadata vs. target directory owner/group).

## 2026.05.12.1103

- Browse & Restore: restored files/folders now recursively receive the owner/group of the target directory.
- Prevents `root:root` ownership after restore for regular share target paths.

## 2026.05.12.1056

- Browse & Restore: dry-run output in the precheck is now merged (stdout+stderr) into one block.
- Browse & Restore: assist button order and hints in the dialog arranged more clearly.
- Browse & Restore: replaced native browser confirm on restore with a UI-native confirmation modal.

## 2026.05.11.1956

- Settings: export/import job configurations as a bundle (dry run + import modes skip/overwrite/rename).
- Settings: encrypted backup/restore for per-repo passphrase files (password-protected).
- Docs: refactor concept for splitting `ui/app.js` under `docs/app-js-refactor-konzept.md`.

## 2026.05.11.1939

- Restore Tests: detail cards (archive information/test execution) unified in wording (German).
- Restore Tests: unified table terms (`Ort`, `Abdeckung`) for consistent wording.
- Restore Tests: renamed level 3 section to `Stichproben-Restore-Ergebnis`.

## 2026.05.11.1935

- Restore Tests: duration column now shows runtime value and category neatly stacked.
- Better readability of the runtime category in the table.

## 2026.05.11.1929

- Restore Tests: improved coverage column with clear sampling hints (including tooltip).
- Restore Tests: duration column additionally shows runtime category (`kurz`/`mittel`/`lang`) and tooltip.
- Restore Tests: added column tooltips for coverage and duration.

## 2026.05.11.1923

- Restore target path autocomplete: more robust against fast typing (request guard + small prefix cache).
- Restore target path autocomplete: Enter on an exact match normalizes the path with `/` and loads matching subfolders.
- Restore API: suggest limit is parameterizable (`limit`), capped server-side.

## 2026.05.11.1735

- Restore Tests: the hint area is now shown as a clear, always visible info block.
- Better readability of runtime hints (instead of an inconspicuous collapsible section).

## 2026.05.11.1555

- Browse & Restore: target path field with Unraid-style autocomplete for directories under `/mnt`.
- Restore API: new endpoint `/api/restore/target-dirs` (whitelist on `/mnt`, free text remains allowed).

## 2026.05.11.1532

- Browse & Restore: modern icon buttons (download/restore) instead of arrow symbols.
- Browse & Restore: better readability and consistent style of actions in the file list.

## 2026.05.11.1508

- Browse & Restore: restore wizard with dry-run precheck, target path validation and conflict strategy (skip/overwrite/rename).
- Browse & Restore: explicit summary + confirmation before restore start.

## 2026.05.11.1442

- Browse & Restore: restore wizard with dry-run precheck, target path validation and conflict strategy (skip/overwrite/rename).
- Browse & Restore: explicit summary + confirmation before restore start.

## 2026.05.11.1427

- Settings: config backups can now be deleted individually.
- Settings: added action "Delete all except newest" for config backups.

## 2026.05.11.1422

- Settings: new card "Config backups & rollback" with list and restore action for backup.conf.
- API: /api/settings/backup-history and /api/settings/backup-restore.
- Settings save now automatically creates rotating backup.conf snapshots.

## 2026.05.11.1342

- UI: initial configuration is enforced as long as `GLOBAL_DATA_DIR` is missing.
- UX: automatic redirect to settings at startup; navigation outside settings is blocked until configured.

## 2026.05.11.1316

- UI: moved system health card from dashboard to settings.
- Dashboard: now shows only a compact warning when the system health is not OK.

## 2026.05.11.1312

- Fix: system health/migration no longer shows an import error (jobs_api), status correct at startup.

## 2026.05.11.1308

- Dashboard: new system health card with data root/jobs/secrets and last migration status.
- API: new endpoint `GET /api/system-health` for quick update diagnostics.

## 2026.05.11.1301

- First install: bootstrap automatically creates data directories (`config/jobs`, `secrets`, `locks`, `scripts`) under `/boot/config/borg-backup`.
- First install: `config/backup.conf` is automatically created from `runtime/config/backup.conf.example` if the file is missing.

## 2026.05.11.1235

- Migration: job metadata is canonically located under `/boot/config/borg-backup/config/jobs` (runtime/config/jobs is no longer a target).
- Migration: secrets consolidation to `/boot/config/borg-backup/secrets` including automatic move of old files.
- Runtime: removed root symlink dependency for passphrases; passphrase files are used directly from the secrets folder.
- Startup: idempotent data migration (jobs/secrets/passphrase paths in metadata and backup.conf).

## 2026.05.11.1047

- UI: third-party licenses in the About section as a readable entry with a link to the official Borg license.

## 2026.05.11.1042

- Fix: a broken `/usr/bin/borg` link is automatically repaired at startup.
- Fix: fallback for shell CLI: if the symlink does not work, `/usr/local/bin/borg` is copied to `/usr/bin/borg`.

## 2026.05.11.1034

- Fix: if Borg is not executable under `/boot/...`, the bundled binary is staged to `/usr/local/bin/borg` and used from there.
- Startup/Python: PATH contains `/usr/local/bin` before plugin paths so that the staged Borg binary is preferred.

## 2026.05.11.1026

- Fix: bundled Borg works on Unraid flash without symlink support.
- Startup: prefers `runtime/bin/borg/borg`, falls back to the versioned Borg file.
- Runtime: Python startup uses the same Borg fallback instead of the `current` symlink.

## 2026.05.11.1001

- Fix: Browse & Restore loads the job list robustly via API fallback (including fallback to the check job list on empty response).
- Fix: `/api/jobs` remains available even if status data cannot be loaded temporarily.

## 2026.05.11.0958

- Fix: unified scripts path resolution (base folder vs. scripts subfolder) for job discovery.
- Fix: Browse & Restore also shows jobs when `BORG_SCRIPTS_DIR` points to the Borg base folder.
- Fix: Manual Borg Check and Browse/Restore use the same normalized job source path.

## 2026.05.11.0950

- Fix: Browse & Restore loads the job list reliably again (job discovery with scripts path fallback as in the check flow).
- Fix: Manual Borg Check shows job names with location suffix (e.g. Appdata (local/usb/storagebox)).

## 2026.05.11.0939

- Storage UI cleaned up: removed static config/backup.conf hint in the header.
- Storage UI cleaned up: removed refresh button in the header.
- Storage UI cleaned up: removed per-repository edit function (repositories are job-controlled).

## 2026.05.11.0919

- Fix: Storage reads repositories dynamically from wizard jobs (fallback) when no static REPO_* variables are maintained.
- Fix: resolved missing `json` import in config_api, so the storage list is no longer silently empty.

## 2026.05.11.0915

- Release refresh: published dynamic storage repositories and check job list after merge to main.

## 2026.05.11.0859

- Fix: Storage shows wizard repositories from job metadata (not only REPO_* from backup.conf).
- Fix: Manual Borg Check finds jobs robustly with fallback to <BACKUP_SCRIPTS_DIR>/scripts.

## 2026.05.11.0830

- Fix: job execution sets `PYTHONPATH` to the plugin runtime so that `import lib...` works reliably in wizard/legacy jobs.

## 2026.05.11.0823

- Fix: resolved API 500 after runtime lib migration (status/jobs import paths)
- Build/Installer: runtime/* is packaged correctly, release cleanup path corrected

## 2026.05.11.0801

- Switched runtime structure to `runtime/`:
  - `runtime/lib`, `runtime/scripts`, `runtime/config`
- UI/runner now use libs exclusively from the plugin runtime (`/boot/config/plugins/borg-backup-ui/runtime/lib`)
- Removed legacy fallback to `/boot/config/borg-backup/lib`
- Installer cleans up the old legacy lib under `/boot/config/borg-backup/lib`
- Installer cleans up release artifacts and keeps only the current + previous version

## 2026.05.10.2350

- Extended restore tests: level/location/single-job selection in the UI
- Adjusted restore test defaults to production-validated values
- UI improvements/texts:
  - Scope -> Umfang
  - Hint block with runtime expectations and test frequency
  - Empty message: "Restore test has not been run yet."
- Settings message "Directories active ..." appears only when `GLOBAL_DATA_DIR` is set for the first time

## 2026.05.09.1100

- Layout: overflow-x: clip on main-content prevents implicit scroll-container (fixes bottom clipping on all pages)
- Layout: page bottom padding increased to 56px as additional safety margin

## 2026.05.09.1000

- Reports: Borg Repository Info section gets padding-bottom so cards are no longer clipped at the bottom edge

## 2026.05.09.0900

- Reports: empty state with icon, title and step cards shown when no job is selected
- Browse & Restore: empty state with icon, title and step cards shown when no job is selected

## 2026.05.09.0800

- Storage: fixed Manual Borg Check - showEl was undefined, causing a silent ReferenceError on button click

## 2026.05.09.0700

- Settings: new "Weekly Status Report" card - enable/disable, day of week, time, optional custom recipient
- Settings: "Send now" button to dispatch the weekly report on demand
- Settings: report cron job applied automatically when settings are saved
- Reports: weekly report sends an HTML email with status, last run time, repo size and duration per job
- Storage: new "Manual Borg Check" card with job selector and live log output (SSE stream)
- About: Borg version displayed in sidebar footer and Settings About card

## 2026.05.08.1050

- Dashboard: weekly growth snapshot now written automatically on every dashboard refresh
- Dashboard: no longer depends on external borg_summary_mail.py for "growth since last week"
- Dashboard: .status files are no longer moved or archived, so Reports page always has full history

## 2026.05.08.1040

- General: version number and author displayed in the sidebar footer
- Settings: new "About" section showing version, author, license and repository link
- Build: APP_VERSION is automatically injected into borg_backup_ui.py on every build

## 2026.05.08.1030

- Reports: replaced unreliable "Savings" card with "New Data (last run)" showing deduplicated_size
- Reports: new "New Unique Data per Run" chart (green bars, shows incremental backup growth)
- Reports: added "Borg Repository Info" section at the bottom of the page
- Reports: clicking "Load" runs borg info and shows accurate deduplication statistics on demand

## 2026.05.08.1020

- Reports: savings calculation fixed - now compares repository size against total original size across all runs

## 2026.05.08.1010

- Reports: savings calculation fixed - now uses repository_size vs original_size (not deduplicated_size)

## 2026.05.08.1000

- Reports: new "Reports" navigation item (between History and Browse & Restore)
- Reports: job selector reads available jobs directly from .status files - no borg call needed
- Reports: summary cards showing run count, success rate, average duration, repo size, original size, new data
- Reports: SVG chart - repository size over time (bars colored by run status)
- Reports: SVG chart - backup duration per run
- Reports: SVG chart - stacked status bars per month (green/yellow/red)
- Storage: removed borg-based repository stats section (replaced by Reports page)

## 2026.05.08.0900

- Browse & Restore: archive index now caches full listing for instant directory navigation
- Browse & Restore: shell variable expansion (${VAR}) in BORG_REPO resolved from backup.conf
- Browse & Restore: six regex patterns to extract BORG_REPO from wizard and hand-written scripts
- Browse & Restore: storagebox scripts using _DEFAULT_REPO variable now work correctly
- Browse & Restore: passphrase file path parsed from script instead of derived from type ID

## 2026.05.07.1600

- Settings: SMTP test login logic revised - works with external mail servers (GMX, Gmail) and internal servers without auth

## 2026.05.07.1545

- Settings: SMTP test skips login when server does not offer AUTH extension (fix for local/internal mail servers)

## 2026.05.07.1530

- Settings: "Send test email" button in the SMTP section
- Settings: sends a test mail using current SMTP settings, result shown immediately
- Settings: authentication and connection errors displayed in plain text

## 2026.05.07.1500

- Wizard: new step 6 "Schedule" - optional cron schedule directly when creating a job
- Wizard: schedule step supports daily, weekly, monthly and custom frequencies
- Wizard: if no schedule is enabled the step is skipped silently (not required)
- Wizard: schedule is written to schedules.json and crontab automatically on save

## 2026.05.07.1207

- Plugin settings page: service status (RUNNING/STOPPED), version number, open UI button
- Plugin settings page: Start / Stop / Restart buttons
- Plugin settings page: Port and Bind Address configuration with Apply / Default

## 2026.05.07.1156

- Navigation: all pages refresh automatically on every menu switch (no stale data)
- Wizard: "Keep existing" button shows active state and green confirmation line when selected
- Wizard: switching between keep/replace correctly resets state and visual indicators

## 2026.05.07.1133

- Wizard: Python syntax highlighting in script preview (keywords, strings, comments, numbers, decorators)
- Wizard: highlighting is built-in, no external CDN or library required

## 2026.05.07.1127

- Jobs: delete modal shows "delete passphrase file" checkbox when a key exists for the job type
- Jobs: passphrase file and /root/ symlink are deleted when checkbox is checked
- Jobs: success message lists deleted passphrase file if applicable

## 2026.05.07.1105

- Wizard: passphrase conflict detection when re-creating a job with an existing type_id
- Wizard: step 4 shows "keep existing" / "set new passphrase" choice when conflict detected
- Wizard: "set new passphrase" shows a prominent warning about the repository becoming unreadable
- Wizard: keeping the existing passphrase sends an empty passphrase field (no overwrite on save)

## 2026.05.07.1054

- Settings: new "Per-Repo Passphrases" card showing all keys in /boot/config/borg-secrets/ dynamically
- Settings: table with type ID, flash path and last-modified date per key

## 2026.05.07.1034

- Wizard: passphrase file stored on flash at /boot/config/borg-secrets/ (survives reboots)
- Wizard: /root/.borg-passphrase-<type_id> created as a symlink to the flash file
- Startup: rc.borg_backup_ui restores all /root/ passphrase symlinks from flash on every boot

## 2026.05.07.0810

- Wizard: new Passphrase step (step 4) for encrypted repositories
- Wizard: passphrase generator using crypto.getRandomValues(), copy-to-clipboard, show/hide toggle
- Wizard: passphrase step is skipped automatically when encryption is set to "none"
- Wizard: passphrase written to /boot/config/borg-secrets/ with chmod 600 on save
- Wizard: generated scripts omit BORG_PASSCOMMAND entirely when encryption is "none"

## 2026.05.07

- Jobs/Dashboard: color-coded type icons per backup type (flash, appdata, photos, VMs, other)
- Dashboard: fixed badge and icon alignment in "never run" cards

## 2026.05.06.2211

- Jobs: wizard to create new backup jobs (name, sources & target, retention, description, preview)
- Jobs: delete job button with typed confirmation to prevent accidents
- Restore Tests: run test immediately with live log output
- Restore Tests: schedule automated restore tests via cron

## 2026.05.06.1908

- Jobs: per-job cron schedule (daily, weekly, monthly, custom) with next-run preview on job cards
- Jobs: page auto-refreshes when a scheduled job starts

## 2026.05.06.1828

- Mobile UI: hamburger menu, slide-in sidebar, responsive grids and tables
- Dashboard: now also shows jobs that have never been run
- Dashboard: check status and restore tests marked as outdated when older than the check interval
- Restore Tests: new page with detailed view (archive info, level-3 restore, file list with SHA256)
- Storage: repository test button no longer jumps when displaying results
- History: log viewer now opens at the beginning of the file
- General: check interval from settings consistently used for all status indicators

## 2026.05.06

- Initial release
- Dashboard: backup status of all repositories at a glance
- Jobs: manually start backup scripts with live log
- Storage: manage and test Borg repositories
- History: search all backup runs, open log files
- Settings: edit backup.conf directly in the browser
