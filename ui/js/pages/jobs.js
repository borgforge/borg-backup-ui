'use strict';

// ══════════════════════════════════════════════════════════════════════════════
// JOBS PAGE
// ══════════════════════════════════════════════════════════════════════════════

window.BBUI = window.BBUI || {};
window.BBUI.jobsState = window.BBUI.jobsState || {
  loaded: false,
  jobs: [],
  pendingJobKey: null,
  pendingDeleteJobKey: null,
  confirmAction: 'start',
  activeEventSource: null,
  logTransportCheckTimer: null,
  logAutoScroll: true,
  pollingTimer: null,
  lastRunningSnapshot: '{}',  // JSON-String der zuletzt bekannten Running-States
  selectedLocation: 'all',
  confirmCloseSnapshot: '',
};
const jobsState = window.BBUI.jobsState;
let jobsRefreshRevision = 0;
let jobsRefreshPending = 0;
let jobsPollPending = false;
const JOBS_LOCATION_ORDER = ['local', 'usb', 'smb', 'storagebox', 'utility'];

window.BBUI.scheduleModalState = window.BBUI.scheduleModalState || {
  jobKey: null,
  frequency: 'daily', // 'daily' | 'weekly' | 'monthly' | 'custom'
  dow: 1,             // 0=So..6=Sa
  closeSnapshot: '',
};
const scheduleModalState = window.BBUI.scheduleModalState;

function jobsT(key, params = {}) {
  return window.BBUI?.components?.i18n?.t?.(key, params) || key;
}

function scheduleModalHelpers() {
  return window.BBUI?.components?.modal || {};
}

function scheduleCloseSnapshotPayload() {
  const modal = document.getElementById('schedule-modal');
  return JSON.stringify({
    form: scheduleModalHelpers().formSnapshot?.(modal) || '',
    frequency: scheduleModalState.frequency || '',
    dow: scheduleModalState.dow ?? '',
  });
}

function scheduleCaptureCloseSnapshot() {
  scheduleModalState.closeSnapshot = scheduleCloseSnapshotPayload();
}

function scheduleHasUnsavedChanges() {
  const modal = document.getElementById('schedule-modal');
  if (!modal || modal.classList.contains('hidden')) return false;
  return !!scheduleModalState.closeSnapshot && scheduleCloseSnapshotPayload() !== scheduleModalState.closeSnapshot;
}

function captureConfirmModalCloseSnapshot() {
  jobsState.confirmCloseSnapshot = scheduleModalHelpers().formSnapshot?.(document.getElementById('confirm-modal')) || '';
}

function confirmModalHasUnsavedInput() {
  const modal = document.getElementById('confirm-modal');
  if (!modal || modal.classList.contains('hidden')) return false;
  return !!jobsState.confirmCloseSnapshot
    && scheduleModalHelpers().formSnapshot?.(modal) !== jobsState.confirmCloseSnapshot;
}

function jobsLocationLabel(location) {
  return {
    local: jobsT('jobs.locationLocal'),
    usb: jobsT('jobs.locationUsb'),
    smb: jobsT('jobs.locationSmb'),
    storagebox: jobsT('jobs.locationStoragebox'),
  }[location] || location || '–';
}

function _coreSchedules() {
  return window.BBUI.core.getSchedulesData();
}

function _coreSetSchedules(next) {
  window.BBUI.core.setSchedulesData(next);
}

function _coreState() {
  return window.BBUI.core.state;
}

function _isDataDirReady() {
  return window.BBUI.core.isGlobalDataDirReady();
}

/**
 * Normalize Docker/VM control, falling back to legacy enable flags.
 * @param {object} job Job metadata from the API.
 * @param {'docker'|'vm'} kind Runtime type.
 * @returns {{mode: string, selected: string[]}} Effective control selection.
 */
function jobRuntimeControl(job, kind) {
  const legacyEnabled = kind === 'docker' ? !!job?.has_docker : !!job?.has_vm;
  const raw = job?.[`${kind}_control`] && typeof job[`${kind}_control`] === 'object'
    ? job[`${kind}_control`]
    : {};
  const modes = kind === 'docker' ? ['all', 'selected', 'except_selected', 'none'] : ['all', 'selected', 'none'];
  const mode = modes.includes(raw.mode)
    ? raw.mode
    : (legacyEnabled ? 'all' : 'none');
  const selected = Array.isArray(raw.selected)
    ? raw.selected.map(item => String(item || '').trim()).filter(Boolean)
    : [];
  return { mode, selected };
}

function jobRuntimeWarningText(job, kind) {
  const control = jobRuntimeControl(job, kind);
  if (control.mode === 'none') return '';
  if (control.mode === 'selected') {
    const names = control.selected.length
      ? control.selected.map(name => escHtml(name)).join(', ')
      : escHtml(jobsT('jobs.runtimeSelectionStored'));
    return jobsT(kind === 'docker' ? 'jobs.dockerSelectedWarning' : 'jobs.vmSelectedWarning', { names });
  }
  if (kind === 'docker' && control.mode === 'except_selected') {
    const names = control.selected.length
      ? control.selected.map(name => escHtml(name)).join(', ')
      : escHtml(jobsT('jobs.runtimeSelectionStored'));
    return jobsT('jobs.dockerExceptSelectedWarning', { names });
  }
  return jobsT(kind === 'docker' ? 'jobs.dockerWarning' : 'jobs.vmWarning');
}

// ── Jobs laden ────────────────────────────────────────────────────────────────

/** Load jobs, run status and schedules, then refresh the jobs workspace. */
async function refreshJobs() {
  const revision = ++jobsRefreshRevision;
  jobsRefreshPending++;
  const btn = document.getElementById('jobs-refresh-btn');
  if (btn) btn.classList.add('loading');
  hideJobsMessage();

  try {
    await window.BBUI.core.updateDataDirWarning();
    const [jobsRes, schedRes, runningRes] = await Promise.all([
      fetch('/api/jobs'),
      fetch('/api/schedules'),
      fetch('/api/jobs/running'),
    ]);
    // Read the saved report after runtime state so a completed run is published atomically.
    const statusRes = await fetch('/api/status');
    if (!jobsRes.ok) throw new Error(`Jobs: HTTP ${jobsRes.status}`);
    if (!statusRes.ok) throw new Error(`Status: HTTP ${statusRes.status}`);
    if (!runningRes.ok) throw new Error(`Running jobs: HTTP ${runningRes.status}`);

    const jobsData   = await jobsRes.json();
    const statusData = await statusRes.json();
    const runningData = await runningRes.json();
    if (schedRes.ok) {
      const nextSchedules = await schedRes.json();
      if (revision === jobsRefreshRevision) _coreSetSchedules(nextSchedules);
    }

    await window.BBUI.jobGroups?.load();
    if (revision !== jobsRefreshRevision) return;
    const statusMap = {};
    for (const b of (statusData.backups || [])) {
      statusMap[b.key] = b;
    }

    jobsState.jobs = (jobsData.jobs || []).map(j => ({
      ...j,
      ...statusMap[j.key] ? {
        saved_status: { ...statusMap[j.key], ...Object.fromEntries(Object.entries(j).filter(([key]) => key.startsWith('restore_verification_'))) },
        last_status:    statusMap[j.key].status,
        last_time_ago:  statusMap[j.key].time_ago,
        last_timestamp: statusMap[j.key].timestamp,
        last_exit_code: statusMap[j.key].exit_code,
        last_borg_steps: statusMap[j.key].borg_steps || {},
        last_job_steps: statusMap[j.key].job_steps || [],
        last_successful_backup: statusMap[j.key].last_successful_backup || {},
        last_duration_seconds: statusMap[j.key].duration_seconds,
        last_run_id: statusMap[j.key].run_id || '',
        last_log_file: statusMap[j.key].log_file || '',
      } : {},
      ...jobRuntimeState(runningData[j.key], j),
    }));
    jobsState.lastRunningSnapshot = JSON.stringify(runningData);

    jobsState.loaded = true;
    renderJobsGrid(jobsState.jobs);
    updateBorgProgressDisplays(runningData);
  } catch (err) {
    if (revision === jobsRefreshRevision) showJobsError(jobsT('jobs.loadError', { message: err.message }));
  } finally {
    jobsRefreshPending--;
    if (btn && !jobsRefreshPending) btn.classList.remove('loading');
  }
}

// ── Jobs-Polling (erkennt Cron-gestartete Jobs) ─────────────────────────────

function startJobsPolling() {
  if (jobsState.pollingTimer) return;
  jobsState.pollingTimer = setInterval(_pollRunningStates, 3_000);
}

function stopJobsPolling() {
  if (jobsState.pollingTimer) {
    clearInterval(jobsState.pollingTimer);
    jobsState.pollingTimer = null;
  }
}

/** Poll one snapshot at a time; publish finished runs together with their saved report. */
async function _pollRunningStates() {
  if (_coreState().currentPage !== 'jobs' || jobsPollPending || jobsRefreshPending) return;
  jobsPollPending = true;
  const revision = jobsRefreshRevision;
  try {
    await window.BBUI.jobGroups?.load();
    const res = await fetch('/api/jobs/running');
    if (!res.ok) return;
    const running = await res.json();
    if (revision !== jobsRefreshRevision) return;
    const runFinished = jobsState.jobs.some(j => j.running && !running[j.key]?.running);
    if (runFinished) {
      // Keep the existing timeline on screen until the completed report is loaded.
      await refreshJobs();
      return;
    }
    const snapshot = JSON.stringify(running);
    if (snapshot === jobsState.lastRunningSnapshot) {
      updateBorgProgressDisplays(running);
      return;
    }
    jobsState.lastRunningSnapshot = snapshot;
    jobsState.jobs = jobsState.jobs.map(j => ({...j, ...jobRuntimeState(running[j.key], j)}));
    renderJobsGrid(jobsState.jobs);
  } catch {
    // Keep the last displayed state on transient network errors; retry next poll.
  } finally {
    jobsPollPending = false;
  }
}

function jobRuntimeState(runtime, previous = {}) {
  return {
    running: runtime?.running ?? false,
    run_log_available: runtime?.log_available ?? previous.run_log_available ?? true,
    run_id: runtime?.run_id ?? previous.run_id ?? '',
    run_file_activity: runtime ? runtime.file_activity === true : (previous.run_file_activity ?? false),
    run_phase: runtime?.phase ?? '',
    borg_progress: runtime?.borg_progress ?? null,
    run_borg_steps: runtime?.running ? (runtime.borg_steps ?? {}) : {},
    run_job_steps: runtime?.running ? (runtime.job_steps ?? []) : [],
    run_start_time: runtime?.start_time ?? previous.run_start_time ?? '',
    group_name: runtime?.group_name ?? '',
    group_run_id: runtime?.group_run_id ?? '',
    cancel_allowed: runtime?.cancel_allowed ?? false,
    cancellation_deferred: runtime?.cancellation_deferred ?? false,
    cancel_requested: runtime?.cancel_requested ?? false,
    cancel_message_key: runtime?.message_key ?? '',
  };
}

/**
 * Render process progress immediately, separately from persisted log text.
 * Create estimates cover archive creation only; rates expire after 30 seconds
 * without a byte measurement. Missing estimates retain indeterminate progress.
 * @param {Object|null} runtime Active run with phase and transient borg_progress.
 * @param {number} now Current Unix time in seconds for rate freshness.
 * @returns {string} Escaped status markup, or an empty string outside a supported Borg process.
 */
function renderBorgProgress(runtime, now = Date.now() / 1000) {
  const progress = runtime?.borg_progress;
  const phase = runtime?.phase ?? runtime?.run_phase;
  if (!runtime?.running || !['borg_create', 'borg_prune', 'borg_compact', 'borg_check'].includes(phase) || !progress) return '';
  if (typeof progress.started_at !== 'number' || !Number.isFinite(progress.started_at)) return '';
  if (progress.phase && progress.phase !== phase) return '';
  const creating = phase === 'borg_create';
  const maintenance = ['borg_prune', 'borg_compact'].includes(phase);
  const validMetric = value => typeof value === 'number' && Number.isFinite(value) && value >= 0;
  const estimateReady = creating && progress.source_size_status === 'ready';
  const rawPercent = creating ? (estimateReady ? progress.estimated_percent : null) : progress.percent;
  const percent = validMetric(rawPercent) ? Math.min(creating ? 99.9 : 100, rawPercent) : null;
  const freshRate = validMetric(progress.rate_updated_at) && now - progress.rate_updated_at <= 30;
  const label = jobsT('jobs.compact.liveProgress');
  const counters = [];
  if (creating) {
    if (Number.isSafeInteger(progress.nfiles) && progress.nfiles >= 0) {
      counters.push(jobsT('jobs.createFiles', { count: jobMetricNumber(progress.nfiles) }));
    }
    if (Number.isSafeInteger(progress.original_size) && progress.original_size >= 0) {
      counters.push(jobsT('jobs.createBytes', { size: borgProgressSize(progress.original_size) }));
    }
  }
  if (creating && Number.isSafeInteger(progress.deduplicated_size) && progress.deduplicated_size >= 0) {
    counters.push(jobsT('jobs.workflow.newData', {size: borgProgressSize(progress.deduplicated_size)}));
  }
  if (creating) {
    if (freshRate && validMetric(progress.processing_speed_bytes_per_sec)) {
      counters.push(jobsT('jobs.liveMetrics.processing', {speed: borgProgressSize(progress.processing_speed_bytes_per_sec)}));
    }
    if (estimateReady && Number.isSafeInteger(progress.estimated_total_bytes)) {
      counters.push(jobsT('jobs.liveMetrics.total', {size: borgProgressSize(progress.estimated_total_bytes)}));
      counters.push(freshRate && validMetric(progress.estimated_remaining_seconds)
        ? jobsT('jobs.liveMetrics.remaining', {time: borgProgressDuration(progress.estimated_remaining_seconds)})
        : jobsT('jobs.liveMetrics.remainingUnknown'));
    } else {
      const statuses = {scanning: 'scanning', unsupported: 'unsupported', failed: 'failed',
        timed_out: 'timedOut', cancelled: 'cancelled', outgrown: 'outgrown'};
      if (Object.hasOwn(statuses, progress.source_size_status)) {
        counters.push(jobsT(`jobs.liveMetrics.${statuses[progress.source_size_status]}`));
      }
    }
  }
  const details = creating ? counters : [jobsT(maintenance ? 'jobs.borgCurrentStep' : 'jobs.checkStep')];
  if (typeof progress.updated_at !== 'number' || !Number.isFinite(progress.updated_at)) details.push(jobsT('jobs.borgWaiting'));
  return `<div class="borg-progress">
    <div class="borg-progress-heading"><strong>${escHtml(label)}</strong>${percent === null ? '' : `<strong>${escHtml(creating ? jobsT('jobs.liveMetrics.percent', {percent: jobMetricNumber(percent, 1)}) : `${percent} %`)}</strong>`}</div>
    <progress max="100"${percent === null ? '' : ` value="${percent}"`} aria-label="${escHtml(jobsT(creating ? 'jobs.createRunning' : 'jobs.borgCurrentStep'))}"></progress>
    <div class="borg-progress-metrics">${details.map(detail => `<small class="borg-progress-metric">${escHtml(detail)}</small>`).join('')}</div>
  </div>`;
}

/** Format a measured value in the selected UI language.
 * @param {number} value Validated count or size to display.
 * @param {number} digits Number of fractional digits (zero for counts).
 * @returns {string} Localized number without a unit.
 */
function jobMetricNumber(value, digits = 0) {
  const language = window.BBUI?.components?.i18n?.getLanguage?.() === 'de' ? 'de' : 'en';
  return new Intl.NumberFormat(language, {minimumFractionDigits:digits, maximumFractionDigits:digits}).format(value);
}

/** Format a validated non-negative byte count using binary units. */
function borgProgressSize(bytes) {
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB', 'PiB'];
  const index = bytes > 0 ? Math.max(0, Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)) : 0;
  return `${jobMetricNumber(bytes / 1024 ** index, index ? 1 : 0)} ${units[index]}`;
}

/** Format an elapsed duration without suggesting a remaining-time estimate. */
function borgProgressDuration(seconds) {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor(seconds % 3600 / 60);
  const s = seconds % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
    : `${m}:${String(s).padStart(2, '0')}`;
}

/** Return known run steps including managed database exports; older reports retain their Borg ledger. */
function jobWorkflowSteps(job) {
  const configured = job.running ? job.run_job_steps : job.last_job_steps;
  const allowed = ['pre_script', 'database_backup', 'stop_docker', 'stop_vms', 'create', 'start_docker', 'start_vms', 'prune', 'compact', 'check', 'post_script'];
  if (Array.isArray(configured) && configured.length) {
    return configured.filter(step => step && allowed.includes(step.id));
  }
  const legacy = job.running ? job.run_borg_steps : job.last_borg_steps;
  return legacy && typeof legacy === 'object'
    ? ['create', 'prune', 'compact', 'check'].filter(id => legacy[id]).map(id => ({...legacy[id], id})) : [];
}

/** Accessible, shape-distinct SVG symbols; running alone uses a rotating ring. */
function jobStepIcon(state) {
  const circle = '<circle cx="12" cy="12" r="9"/>';
  const paths = {
    success: circle + '<path d="m8 12 3 3 5-6"/>',
    error: circle + '<path d="m9 9 6 6m0-6-6 6"/>',
    warning: '<path d="m12 3 10 18H2Z"/><path d="M12 9v5m0 3v.1"/>',
    interrupted: '<path d="m12 3 10 18H2Z"/><path d="M12 9v5m0 3v.1"/>',
    cancelled: circle + '<rect x="9" y="9" width="6" height="6"/>',
    skipped: circle + '<path d="M8 12h8"/>', pending: circle,
    running: '<circle class="job-step-ring-track" cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 9 9"/>',
  };
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[state] || circle}</svg>`;
}

/** Resolve labels and measured duration without inferring a terminal success. */
function jobStepView(step, job, now) {
  const allowed = ['success', 'warning', 'error', 'cancelled', 'skipped', 'pending', 'running', 'interrupted'];
  let state = allowed.includes(step.status) ? step.status : 'pending';
  if (state === 'running' && !job.running) state = 'interrupted';
  const reasons = ['not_due', 'keep_all', 'not_run', 'after_cancel', 'post_condition', 'unavailable'];
  let reason = state === 'skipped' && reasons.includes(step.reason) ? step.reason : state;
  if (state === 'pending' && !job.running) reason = 'not_run';
  const status = jobsT(`jobs.borgStep.${reason}`);
  const valid = value => typeof value === 'number' && Number.isFinite(value) && value >= 0;
  const seconds = state === 'running' && valid(step.started_at) ? Math.max(0, now - step.started_at) : step.duration_seconds;
  const duration = !['skipped', 'pending', 'interrupted'].includes(state) && valid(seconds)
    ? borgProgressDuration(Math.floor(seconds)) : status;
  const label = ['create', 'prune', 'compact', 'check'].includes(step.id) ? `borg ${step.id}` : jobsT(`jobs.workflow.names.${step.id}`);
  return {state, status, duration, label};
}

/** Format allowlisted measured results, keeping problems but omitting redundant success/exit 0. */
function jobStepDetails(step, view) {
  const details = step.details || {};
  const parts = [];
  const count = key => Number.isSafeInteger(details[key]) && details[key] >= 0;
  if (step.id === 'database_backup') {
    const results = details.results || (details.result ? [details.result] : []);
    for (const result of results) for (const file of result.files || []) {
      parts.push(`${file.database}: ${borgProgressSize(file.bytes)} / ${borgProgressDuration(Math.floor(file.duration_seconds || 0))} / ${jobsT(result.archived ? 'jobs.databaseArchived' : 'jobs.databaseDumped')}`);
    }
    if (details.error_code) parts.push(apiErrorMessage({code: details.error_code}));
  }
  if (count('target_count')) {
    const action = ['stop_docker', 'stop_vms'].includes(step.id) ? 'targetsStopped'
      : ['start_docker', 'start_vms'].includes(step.id) ? 'targetsStarted' : 'targetsDone';
    parts.push(count('completed_count') ? jobsT(`jobs.workflow.${action}`, {done: details.completed_count, total: details.target_count})
      : jobsT('jobs.workflow.targets', {count: details.target_count}));
  }
  if (count('forced_count') && details.forced_count) parts.push(jobsT('jobs.workflow.forced', {count: details.forced_count}));
  if (count('nfiles')) parts.push(jobsT('jobs.createFiles', {count: jobMetricNumber(details.nfiles)}));
  if (count('original_size')) parts.push(jobsT('jobs.createBytes', {size: borgProgressSize(details.original_size)}));
  if (count('deduplicated_size')) parts.push(jobsT('jobs.workflow.newData', {size: borgProgressSize(details.deduplicated_size)}));
  if (count('freed_bytes')) parts.push(jobsT('jobs.workflow.freedSpace', {size: borgProgressSize(details.freed_bytes)}));
  if (count('kept_archives')) parts.push(jobsT('jobs.workflow.kept', {count: details.kept_archives}));
  if (count('pruned_archives')) parts.push(jobsT('jobs.workflow.pruned', {count: details.pruned_archives}));
  if (['pre_script', 'post_script'].includes(step.id) && typeof details.script_name === 'string' && details.script_name) parts.push(details.script_name);
  if (Number.isInteger(step.exit_code) && step.exit_code !== 0) parts.push(jobsT('jobs.workflow.exitCode', {code: step.exit_code}));
  if (details.hook_status === 'timeout') parts.push(jobsT('jobs.workflow.timeout'));
  return (view.state === 'success' && parts.length ? parts : [view.status, ...parts]).join(' · ');
}

/** Format stored local timestamps and a live relative age in the selected language. */
function jobBackupDate(timestamp, now) {
  const date = new Date(String(timestamp || '').replace(' ', 'T'));
  if (!Number.isFinite(date.getTime())) return '';
  const language = window.BBUI?.components?.i18n?.getLanguage?.() === 'en' ? 'en' : 'de';
  const seconds = Math.max(0, Math.floor(now - date.getTime() / 1000));
  const [unit, divisor] = seconds >= 86400 ? ['day', 86400] : seconds >= 3600 ? ['hour', 3600] : seconds >= 60 ? ['minute', 60] : ['second', 1];
  return `${date.toLocaleString(language, {year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit'})} · ${new Intl.RelativeTimeFormat(language, {numeric:'always'}).format(-Math.floor(seconds / divisor), unit)}`;
}

/** Keep the last successful backup visible independently of the latest run outcome. */
function renderJobBackupFooter(job, now) {
  const success = job.last_successful_backup?.timestamp ? job.last_successful_backup
    : job.last_status === 'success' ? {timestamp:job.last_timestamp, duration_seconds:job.last_duration_seconds} : null;
  const lines = [];
  const line = (key, stamp, duration) => {
    const date = jobBackupDate(stamp, now);
    if (!date) return '';
    const measured = typeof duration === 'number' && Number.isFinite(duration) && duration >= 0;
    return jobsT(key, {date}) + (measured ? ' · ' + jobsT('jobs.borgTotalDuration', {time:borgProgressDuration(Math.floor(duration))}) : '');
  };
  if (!job.running && job.last_timestamp && job.last_timestamp !== success?.timestamp) lines.push(line('jobs.borgCompletedAt', job.last_timestamp, job.last_duration_seconds));
  if (success) lines.push(line('jobs.workflow.lastSuccess', success.timestamp, success.duration_seconds));
  else if (job.last_timestamp || jobWorkflowSteps(job).length) lines.push(jobsT('jobs.workflow.noSuccess'));
  return lines.filter(Boolean).map(text => `<small class="borg-run-summary">${escHtml(text)}</small>`).join('');
}

const jobWorkflowOpen = new Set();
const jobDataView = new Set();
let jobStatusTarget = null;

/**
 * Render each configured step once, with measured results and duration, inside job details.
 * @param {Object} job Current job and its live or saved step ledger.
 * @param {number} now Current Unix time in seconds.
 * @returns {string} Escaped workflow table or a no-results message.
 */
function renderBorgRun(job, now = Date.now() / 1000) {
  const steps = jobWorkflowSteps(job);
  const footer = renderJobBackupFooter(job, now);
  if (!steps.length) return `<p class="job-status-empty">${escHtml(jobsT('jobs.compact.noSteps'))}</p>${footer}`;
  return `<div class="job-workflow-details"><table>
    <caption>${jobsT('jobs.workflow.details')}</caption>
    <colgroup><col class="job-detail-step-col"><col><col class="job-detail-duration-col"></colgroup>
    <thead class="job-details-sr"><tr><th>${jobsT('jobs.workflow.step')}</th><th>${jobsT('jobs.workflow.result')}</th><th>${jobsT('jobs.workflow.duration')}</th></tr></thead>
    <tbody>${steps.map(step => {
      const view = jobStepView(step, job, now);
      const duration = ['skipped', 'pending', 'interrupted'].includes(view.state) ? '—' : view.duration;
      const explanation = step.id === 'create' ? jobsT('jobs.workflow.createMeaning') : step.id === 'compact' ? jobsT('jobs.workflow.compactMeaning') : '';
      return `<tr class="is-${view.state}" data-step="${escHtml(step.id)}"${view.state === 'running' ? ' aria-current="step"' : ''}><th scope="row"><span class="job-detail-name"><span class="job-detail-icon" role="img" aria-label="${escHtml(view.status)}">${jobStepIcon(view.state)}</span>${escHtml(view.label)}</span></th><td${explanation ? ` title="${escHtml(explanation)}"` : ''}>${escHtml(jobStepDetails(step, view))}</td><td class="job-detail-duration">${escHtml(duration)}</td></tr>`;
    }).join('')}</tbody>
    </table></div><div class="job-detail-backup-summary">${footer}</div>`;
}

/**
 * Name the active action immediately and distinguish step duration from total run duration.
 * @param {Object} job Current job with runtime metadata.
 * @param {number} now Current Unix time in seconds.
 * @returns {string} Escaped active-action summary, empty for idle jobs.
 */
function renderJobOperation(job, now = Date.now() / 1000) {
  if (!job.running) return '';
  const active = jobWorkflowSteps(job).find(step => step.status === 'running');
  const view = active && jobStepView(active, job, now);
  const borgNames = {create:'create', prune:'prune', compact:'compact', check:'check'};
  const phase = job.run_phase || job.phase;
  const phaseStep = {borg_create:'create', borg_prune:'prune', borg_compact:'compact', borg_check:'check'}[phase];
  const borgStep = active ? borgNames[active.id] : phaseStep;
  const label = borgStep ? jobsT(`jobs.compact.actions.${borgStep}`) : view?.label
    || (phase ? jobsT(`jobGroups.phases.${phase}`) : jobsT('jobs.running'));
  const progressStart = phaseStep && (!job.borg_progress?.phase || job.borg_progress.phase === phase) ? job.borg_progress?.started_at : null;
  const stepStart = active ? active.started_at : progressStart;
  const stepElapsed = typeof stepStart === 'number' && Number.isFinite(stepStart) && stepStart >= 0
    ? borgProgressDuration(Math.max(0, Math.floor(now - stepStart))) : '';
  const start = Date.parse(job.run_start_time || '');
  return `<div class="job-active-step"><strong>${escHtml(jobsT('jobs.compact.currentAction', {action:label}))}</strong>
    ${stepElapsed ? `<small>${escHtml(jobsT('jobs.compact.stepElapsed', {time:stepElapsed}))}</small>` : ''}
    ${Number.isFinite(start) ? `<small>${escHtml(jobsT('jobs.borgTotalElapsed', {time:borgProgressDuration(Math.max(0, Math.floor(now - start/1000)))}))}</small>` : ''}</div>`;
}

/**
 * Keep the latest successful backup visible even while a later run fails or is running.
 * @param {Object} job Job containing its latest successful backup reference.
 * @param {number} now Current Unix time for relative age formatting.
 * @returns {string} Escaped success summary or explicit missing-history text.
 */
function renderJobBackupSummary(job, now = Date.now() / 1000) {
  const success = job.last_successful_backup?.timestamp ? job.last_successful_backup
    : job.last_status === 'success' ? {timestamp:job.last_timestamp} : null;
  const date = success && jobBackupDate(success.timestamp, now);
  return `<small class="job-last-success">${escHtml(date ? jobsT('jobs.workflow.lastSuccess', {date})
    : jobsT(job.last_timestamp || job.running ? 'jobs.workflow.noSuccess' : 'jobs.neverRun'))}</small>`;
}

/**
 * Combine saved storage/check facts and the current policy in one detail view.
 * @param {Object} job Job configuration and optional saved status.
 * @returns {string} Description, policy and saved facts as escaped/sanitized markup.
 */
function renderJobDataSettings(job) {
  const retention = [job.retention_daily, job.retention_weekly, job.retention_monthly, job.retention_yearly]
    .map(value => String(value ?? '').trim());
  const policy = job.retention || {};
  const retentionText = policy.mode === 'all' ? jobsT('wizard.retentionAllSummary')
    : policy.mode === 'last' ? jobsT('wizard.retentionLastSummary', {count:policy.last})
    : [Number(policy.hourly) > 0 ? `${jobsT('wizard.retentionHourly')}: ${policy.hourly}` : '',
       retention.every(Boolean) ? retention.join('/') : '',
       policy.within ? jobsT('wizard.retentionWithinSummary', {count:policy.within}) : ''].filter(Boolean).join(' · ');
  return `${job.description ? `<div class="job-description">${renderDescriptionMarkdown(job.description)}</div>` : ''}
    <section class="job-settings-facts"><h3>${escHtml(jobsT('jobs.policy'))}</h3><dl>
      <div><dt>${escHtml(jobsT('jobs.compressionShort'))}</dt><dd>${escHtml(job.compression || '—')}</dd></div>
      ${job.location === 'storagebox' ? `<div><dt>${escHtml(jobsT('wizard.uploadLimit'))}</dt>
        <dd>${escHtml(job.upload_limit ? `${job.upload_limit.value} ${job.upload_limit.unit}` : jobsT('wizard.uploadUnlimited'))}</dd></div>` : ''}
      <div><dt>${escHtml(jobsT('jobs.retentionShort'))}</dt><dd>${escHtml(retentionText || '—')}</dd></div>
      <div><dt>${escHtml(jobsT('jobs.compact.archivePrefix'))}</dt><dd>${escHtml(job.archive_prefix || '—')}</dd></div>
    </dl></section>${renderJobSavedStatus(job)}`;
}

/**
 * Render two intrinsic-height detail panels in one grid cell. The inactive panel
 * remains measurable but is invisible and inert, so switching never changes height.
 * Closed jobs omit both panels. All data is escaped by the underlying renderers.
 * @param {Object} job Job configuration and runtime/saved result metadata.
 * @param {number} now Current Unix time in seconds for elapsed durations.
 * @returns {string} Detail tabs and panels, or an empty string for a closed job.
 */
function renderJobDetails(job, now = Date.now() / 1000) {
  if (!jobWorkflowOpen.has(job.key)) return '';
  const base = `job-details-${job.key}`;
  const data = jobDataView.has(job.key);
  return `<div class="job-detail-tabs" role="tablist" aria-label="${escHtml(jobsT('jobs.workflow.details'))}">
    ${[['workflow','jobs.compact.workflow',!data],['data','jobs.compact.dataSettings',data]].map(([view,label,selected]) =>
      `<button type="button" role="tab" id="${escHtml(base)}-tab-${view}" aria-controls="${escHtml(base)}-${view}" aria-selected="${selected}" tabindex="${selected ? '0' : '-1'}" data-jobs-action="select-details" data-job-key="${escHtml(job.key)}" data-job-view="${view}">${escHtml(jobsT(label))}</button>`).join('')}
    </div><div class="job-detail-panels">
      <section class="job-detail-panel" id="${escHtml(base)}-workflow" role="tabpanel" aria-labelledby="${escHtml(base)}-tab-workflow"${data ? ' aria-hidden="true" inert' : ''}>
        ${renderJobSavedMessage(job)}<div id="job-workflow-${escHtml(job.key)}">${renderBorgRun(job, now)}</div>
      </section>
      <section class="job-detail-panel" id="${escHtml(base)}-data" role="tabpanel" aria-labelledby="${escHtml(base)}-tab-data"${data ? '' : ' aria-hidden="true" inert'}>${renderJobDataSettings(job)}</section>
    </div>`;
}

/**
 * Reconcile generated job/dashboard markup in place, preserving animations and focused controls.
 * Keys are local element IDs or step IDs; unchanged attributes are never rewritten.
 * Only trusted render-function markup is accepted. Container event delegation is retained.
 * @param {Element} target Existing view container.
 * @param {string} html Escaped markup produced by the view renderers.
 */
function patchJobMarkup(target, html) {
  const template = document.createElement('template');
  template.innerHTML = html;
  const key = node => node.nodeType === 1 ? node.id || node.getAttribute('data-step') || '' : '';
  const compatible = (a, b) => a && a.nodeType === b.nodeType && a.nodeName === b.nodeName && key(a) === key(b);
  const sync = (parent, desired) => {
    let cursor = parent.firstChild;
    for (const next of Array.from(desired.childNodes)) {
      let current = cursor;
      if (!compatible(current, next)) {
        current = key(next) ? Array.from(parent.childNodes).find(node => compatible(node, next)) : null;
        if (current) parent.insertBefore(current, cursor);
        else {
          parent.insertBefore(next.cloneNode(true), cursor);
          continue;
        }
      }
      if (current.nodeType === 1) {
        for (const attr of Array.from(current.attributes)) {
          if (!next.hasAttribute(attr.name)) current.removeAttribute(attr.name);
        }
        for (const attr of Array.from(next.attributes)) {
          if (current.getAttribute(attr.name) !== attr.value) current.setAttribute(attr.name, attr.value);
        }
        sync(current, next);
      } else if (current.nodeValue !== next.nodeValue) current.nodeValue = next.nodeValue;
      cursor = current.nextSibling;
    }
    while (cursor) {
      const next = cursor.nextSibling;
      parent.removeChild(cursor);
      cursor = next;
    }
  };
  sync(target, template.content);
}

/** Refresh counters and relative ages without replacing the running SVG or progress element. */
function updateBorgProgressDisplays(running) {
  for (const job of jobsState.jobs) {
    const current = {...job, ...jobRuntimeState(running[job.key], job)};
    const progress = document.getElementById(`job-borg-progress-${job.key}`);
    if (progress) patchJobMarkup(progress, renderJobOperation(current));
    const metrics = document.getElementById(`job-live-metrics-${job.key}`);
    if (metrics) patchJobMarkup(metrics, renderBorgProgress(current));
    const summary = document.getElementById(`job-backup-summary-${job.key}`);
    if (summary) patchJobMarkup(summary, renderJobBackupSummary(current));
    const target = document.getElementById(`job-workflow-${job.key}`);
    if (target) patchJobMarkup(target, renderBorgRun(current));
  }
}

// ── Jobs rendern ──────────────────────────────────────────────────────────────

function renderJobsGrid(jobs) {
  if (window.BBUI.jobGroups?.state.view === 'groups') { window.BBUI.jobGroups.render(); return; }
  const el = document.getElementById('jobs-grid');
  if (!el) return;
  const jobsNewBtn = document.getElementById('jobs-new-btn');

  const logOutput = document.getElementById('log-output');
  jobsState.activityLog?.onScroll();
  const savedLogScrollTop = logOutput ? logOutput.scrollTop : 0;
  const savedLogDistanceFromBottom = logOutput
    ? (logOutput.scrollHeight - logOutput.scrollTop)
    : 0;

  const logPanel = document.getElementById('log-panel');
  let rescuedSlotId = null;
  if (logPanel && el.contains(logPanel)) {
    rescuedSlotId = logPanel.parentElement?.id || null;
    el.after(logPanel);
  }

  if (!jobs || jobs.length === 0) {
    jobsState.selectedLocation = 'all';
    if (jobsNewBtn) jobsNewBtn.classList.add('hidden');
    renderJobsLocationSidebar([]);
    updateJobsSelection([]);
    el.innerHTML = '';
    showJobsEmpty(`${jobsT('jobs.empty')}<br><button class="btn btn-primary btn-sm" id="jobs-empty-create-btn" data-jobs-action="open-wizard" style="margin-top:10px">${jobsT('jobs.createFirst')}</button>`);
    // Defensive fallback: keep direct binding in case delegated handlers are unavailable.
    document.getElementById('jobs-empty-create-btn')?.addEventListener('click', openWizard);
    return;
  }
  if (jobsNewBtn) jobsNewBtn.classList.remove('hidden');

  if (jobsState.selectedLocation !== 'all' && !jobs.some(job => jobsLocationKey(job) === jobsState.selectedLocation)) jobsState.selectedLocation = 'all';
  const visible = jobs
    .filter((job) => jobsState.selectedLocation === 'all' || jobsLocationKey(job) === jobsState.selectedLocation)
    .sort((a, b) => {
      const locationDelta = JOBS_LOCATION_ORDER.indexOf(jobsLocationKey(a))
        - JOBS_LOCATION_ORDER.indexOf(jobsLocationKey(b));
      if (locationDelta) return locationDelta;
      return String(a.name || a.display_name || '').localeCompare(String(b.name || b.display_name || ''));
    });

  // Dashboard problem links open the full outcome; other links keep saved facts selected.
  const targetJob = jobStatusTarget && jobs.find(job => String(job.key) === String(jobStatusTarget));
  if (targetJob?.saved_status && dashboardRunMessage(targetJob.saved_status).cls) jobDataView.delete(String(jobStatusTarget));

  renderJobsLocationSidebar(jobs);
  updateJobsSelection(visible);

  if (visible.length === 0) {
    el.innerHTML = `<div class="ui-empty">${escHtml(jobsT('jobs.noLocationJobs'))}</div>`;
  } else {
    const groups = jobsState.selectedLocation === 'all'
      ? JOBS_LOCATION_ORDER
      : [jobsState.selectedLocation];
    patchJobMarkup(el, groups.map((location) => {
      const locationJobs = visible.filter((job) => jobsLocationKey(job) === location);
      return locationJobs.length ? renderJobsLocationGroup(location, locationJobs) : '';
    }).join(''));
  }

  if (jobStatusTarget) {
    const card = document.getElementById(`job-card-${jobStatusTarget}`);
    if (card) {
      card.scrollIntoView({block: 'center'});
      card.querySelector('[data-jobs-action="toggle-workflow"]')?.focus({preventScroll: true});
      jobStatusTarget = null;
    }
  }

  if (rescuedSlotId) {
    const newSlot = document.getElementById(rescuedSlotId);
    if (newSlot) newSlot.appendChild(logPanel);
  }

  if (logOutput) {
    if (jobsState.logAutoScroll) {
      logOutput.scrollTop = logOutput.scrollHeight;
    } else {
      const target = logOutput.scrollHeight - savedLogDistanceFromBottom;
      logOutput.scrollTop = Math.max(0, target);
      if (Math.abs(logOutput.scrollTop - target) > 4) {
        logOutput.scrollTop = savedLogScrollTop;
      }
    }
    if (jobsState.activityLog) jobsState.activityLog.syncScroll();
    else checkScrollHint(logOutput);
  }
}

function jobsLocationKey(job) {
  if (job?.is_utility) return 'utility';
  const location = String(job?.location || '').toLowerCase();
  return JOBS_LOCATION_ORDER.includes(location) && location !== 'utility' ? location : 'local';
}

function jobsLocationName(location) {
  return location === 'utility' ? jobsT('jobs.otherScripts') : jobsLocationLabel(location);
}

function jobsLocationGlyph(location) {
  return locationIcon(location);
}

function jobsCount(count) {
  return jobsT(count === 1 ? 'jobs.jobCountOne' : 'jobs.jobCountMany', { count });
}

/** Show only populated destinations; All locations remains available for an empty list. */
function renderJobsLocationSidebar(jobs) {
  const el = document.getElementById('jobs-location-list');
  if (!el) return;
  const locations = ['all', ...JOBS_LOCATION_ORDER.filter(location => jobs.some(job => jobsLocationKey(job) === location))];
  el.innerHTML = locations.map((location) => {
    const count = location === 'all' ? jobs.length : jobs.filter((job) => jobsLocationKey(job) === location).length;
    const label = location === 'all' ? jobsT('jobs.allLocations') : jobsLocationName(location);
    const detail = location === 'all' ? jobsT('jobs.overview') : jobsCount(count);
    return `<button class="ui-context-nav__item ${jobsState.selectedLocation === location ? 'is-active' : ''}" data-jobs-location="${location}" ${jobsState.selectedLocation === location ? 'aria-current="page"' : ''}>
      <span class="location-nav-glyph ${location}">${jobsLocationGlyph(location)}</span>
      <span class="location-nav-copy"><strong>${escHtml(label)}</strong><small>${escHtml(detail)}</small></span>
      <span class="ui-badge location-nav-count">${count}</span>
    </button>`;
  }).join('');
  el.querySelectorAll('[data-jobs-location]').forEach((button) => {
    button.addEventListener('click', () => {
      jobsState.selectedLocation = button.dataset.jobsLocation || 'all';
      renderJobsGrid(jobs);
    });
  });
}

function updateJobsSelection(visible) {
  const title = document.getElementById('jobs-selection-title');
  const count = document.getElementById('jobs-selection-count');
  if (title) {
    title.textContent = jobsState.selectedLocation === 'all'
      ? jobsT('jobs.allLocations')
      : jobsLocationName(jobsState.selectedLocation);
  }
  if (count) count.textContent = jobsCount(visible.length);
}

/** Group only populated destinations; selected locations already have a page heading. */
function renderJobsLocationGroup(location, jobs) {
  if (!jobs.length) return '';
  return `<section class="jobs-location-group" id="jobs-location-${escHtml(location)}">
    ${jobsState.selectedLocation === 'all' ? `<header class="jobs-location-group__header">
      <div class="jobs-location-group__identity">
        <span class="location-nav-glyph ${location}">${jobsLocationGlyph(location)}</span>
        <span><h3>${escHtml(jobsLocationName(location))}</h3><small>${escHtml(jobsCount(jobs.length))}</small></span>
      </div>
      <span class="ui-badge">${jobs.length}</span>
    </header>` : ''}
    <div class="jobs-location-group__body"><div class="jobs-column-headings" aria-hidden="true"><span>${jobsT('jobs.compact.job')}</span><span>${jobsT('jobs.operatingState')}</span><span>${jobsT('jobs.compact.dates')}</span><span><span class="jobs-actions-heading">${jobsT('jobs.compact.actionsLabel')}</span></span></div>${jobs.map(renderJobCard).join('')}<div class="group-log-slot" id="log-slot-${location}"></div></div>
  </section>`;
}

function renderJobCard(job) {
  const isRunning = job.running;
  const titleName = job.name || job.display_name || 'Backup';
  const iconKey = resolveJobIcon(job);
  const iconColorKey = resolveJobIconColor(job);
  const iconColorClass = iconColorKey ? ` type-icon-color-${iconColorKey}` : '';

  const schedules = _coreSchedules();
  const sched = schedules[job.key];
  const schedActive = sched && sched.enabled;

  const features = [];
  if (job.has_docker) {
    features.push(`<span class="feature-badge">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <rect x="3" y="3" width="18" height="18" rx="2"/>
        <path d="M3 9h18"/>
      </svg>Docker
    </span>`);
  }
  if (job.has_vm) {
    features.push(`<span class="feature-badge">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <rect x="2" y="3" width="20" height="14" rx="1"/>
        <line x1="8" y1="21" x2="16" y2="21"/>
        <line x1="12" y1="17" x2="12" y2="21"/>
      </svg>VMs
    </span>`);
  }

  if (job.has_database) {
    features.push(`<span class="feature-badge" data-job-feature="database" title="${escHtml(jobsT('database.jobBadgeHint'))}">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/></svg>${escHtml(jobsT('database.jobBadge'))}
    </span>`);
  }

  // The existing group overview loads current script assignments for every job,
  // including jobs without group membership. Do not infer configuration from past runs.
  const hooks = window.BBUI.jobGroups?.state?.hooks?.[job.key] || {};
  for (const [phase, labelKey] of [['pre', 'wizard.preScript'], ['post', 'wizard.postScript']]) {
    if (typeof hooks[phase] !== 'string' || !hooks[phase].trim()) continue;
    const label = jobsT(labelKey);
    const condition = phase === 'post' ? ` · ${jobsT(hooks.post_when === 'always' ? 'wizard.postAlways' : 'wizard.postSuccess')}` : '';
    features.push(`<span class="feature-badge" data-job-feature="${phase}" title="${escHtml(`${label}: ${hooks[phase]}${condition}`)}">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3m6 0h4"/></svg>${escHtml(label)}
    </span>`);
  }

  const nextRun = schedActive ? (sched.next_run_at ? new Date(sched.next_run_at) : calcNextRun(sched.cron)) : null;
  const schedHtml = (job.enabled === false) ? '' : (sched
    ? `<div class="job-schedule-info ${schedActive ? '' : 'disabled'}">
         <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="12" height="12">
           <circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>
         </svg>
         ${schedActive
           ? (nextRun ? jobsT('jobs.nextRun', { date: fmtDateShort(nextRun) }) : sched.cron)
           : jobsT('jobs.scheduleDisabled')}
       </div>`
    : `<div class="job-schedule-info disabled">${jobsT('dashboard.nextRunTime')}: ${jobsT('dashboard.notScheduled')}</div>`);

  const stateClass = isRunning ? 'info' : job.enabled === false ? 'warning' : (job.last_status === 'cancelled' ? 'warning' : (job.last_status || 'unknown'));
  const stateLabel = isRunning
    ? jobsT(job.cancel_requested ? 'jobs.compact.cancelPendingStatus' : 'jobs.running')
    : job.enabled === false
      ? jobsT('jobs.disabled')
      : job.last_status
        ? (job.last_status === 'success' && jobWorkflowSteps(job).length ? jobsT('jobs.borgSuccessful') : statusLabel(job.last_status))
        : jobsT('jobs.ready');
  const stateIcon = isRunning ? (job.cancel_requested ? 'cancelled' : 'running') : job.enabled === false ? 'warning' : job.last_status || 'pending';
  const verificationHtml = renderJobRestoreVerification(job);

  return `<article class="jobs-redesign-row ${isRunning ? 'is-running' : ''} ${job.enabled === false ? 'is-disabled' : ''}" id="job-card-${escHtml(job.key)}">
    <div class="jobs-redesign-cell jobs-redesign-main">
      <div class="job-card-title">
        <button type="button" class="job-details-disclosure" data-jobs-action="toggle-workflow" data-job-key="${escHtml(job.key)}" aria-expanded="${jobWorkflowOpen.has(job.key)}" aria-controls="job-details-${escHtml(job.key)}" aria-label="${escHtml(jobsT(jobWorkflowOpen.has(job.key) ? 'jobs.compact.closeJob' : 'jobs.compact.openJob', {name:titleName}))}"><span aria-hidden="true">${jobWorkflowOpen.has(job.key) ? '⌄' : '›'}</span></button>
        <div class="type-icon${iconColorClass}">${typeIcon(iconKey)}</div>
        <div><div class="type-name">${escHtml(titleName)}</div><span class="type-sub">${escHtml(job.archive_prefix || '')}</span></div>
      </div>
      ${window.BBUI.jobGroups?.membership(job) || ''}
      <div class="job-meta">${features.join('')}</div>
    </div>
    <div class="jobs-redesign-cell jobs-redesign-operation">
      <span class="badge ${stateClass}"><span class="job-status-icon ${stateIcon === 'running' ? 'is-running' : ''}">${jobStepIcon(stateIcon)}</span>${escHtml(stateLabel)}</span>
      ${renderJobBackupOverdue(job)}
      <div id="job-borg-progress-${escHtml(job.key)}">${renderJobOperation(job)}</div>
      <div id="job-backup-summary-${escHtml(job.key)}">${renderJobBackupSummary(job)}</div>
      ${job.running && job.group_name ? `<span class="jobs-redesign-detail">${escHtml(jobsT('jobGroups.startedBy', { name: job.group_name }))}</span>` : ''}
    </div>
    <div class="jobs-redesign-cell jobs-redesign-policy">
      <span class="jobs-redesign-label">${jobsT('jobs.compact.dates')}</span>
      ${verificationHtml}
      ${job.groups?.length ? `<span class="jobs-redesign-detail">${escHtml(jobsT('jobGroups.individualSchedule'))}</span>` : ''}
      ${schedHtml || (job.enabled === false ? `<span class="jobs-redesign-detail">${jobsT('jobs.scheduleDisabled')}</span>` : '')}
      ${window.BBUI.jobGroups?.schedules(job) || ''}
    </div>
    <div class="jobs-redesign-cell jobs-redesign-actions">
      ${renderJobActions(job)}
      <div class="job-card-menu">
            <button class="job-menu-btn" data-jobs-action="toggle-menu" data-job-key="${escHtml(job.key)}" title="${jobsT('jobs.options')}" aria-label="${jobsT('jobs.options')}">
              <svg viewBox="0 0 24 24" fill="currentColor" width="14" height="14">
                <circle cx="12" cy="5" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="12" cy="19" r="1.5"/>
              </svg>
            </button>
            <div class="job-menu-dropdown hidden" id="job-menu-${escHtml(job.key)}">
              <button class="job-menu-item" data-jobs-action="edit-job" data-job-key="${escHtml(job.key)}">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="14" height="14">
                  <path d="M12 20h9"/>
                  <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>
                </svg>
                ${jobsT('jobs.edit')}
              </button>
              ${job.enabled === false ? '' : `<button class="job-menu-item ${schedActive ? 'sched-active' : ''}" data-jobs-action="show-schedule" data-job-key="${escHtml(job.key)}">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="14" height="14">
                  <circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>
                </svg>
                ${jobsT('jobs.schedule')}${schedActive ? ' <span class="menu-active-dot"></span>' : ''}
              </button>`}
              <button class="job-menu-item" data-jobs-action="toggle-enabled" data-job-key="${escHtml(job.key)}" data-job-enabled="${job.enabled === false ? 'false' : 'true'}">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="14" height="14">
                  ${job.enabled === false
                    ? '<path d="M12 2v20"/><path d="M2 12h20"/>'
                    : '<polyline points="20 6 9 17 4 12"/>'}
                </svg>
                ${job.enabled === false ? jobsT('jobs.enable') : jobsT('jobs.disable')}
              </button>
              <button class="job-menu-item danger" data-jobs-action="delete-job" data-job-key="${escHtml(job.key)}">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="14" height="14">
                  <polyline points="3 6 5 6 21 6"/>
                  <path d="M19 6l-1 14H6L5 6"/>
                  <path d="M10 11v6"/><path d="M14 11v6"/>
                  <path d="M9 6V4h6v2"/>
                </svg>
                ${jobsT('jobs.deleteJob')}
              </button>
            </div>
          </div>
    </div>
    <div class="job-live-metrics" id="job-live-metrics-${escHtml(job.key)}">${renderBorgProgress(job)}</div>
    <div class="job-details" id="job-details-${escHtml(job.key)}"${jobWorkflowOpen.has(job.key) ? '' : ' hidden'}>${renderJobDetails(job)}</div>
  </article>`;
}

/**
 * Return a decorative action symbol; visible button labels supply accessible names.
 * @param {'start'|'log'|'cancel'} action Symbol to render.
 * @returns {string} SVG markup; unknown actions return an empty SVG.
 */
function jobActionIcon(action) {
  const shapes = {
    start: '<path d="m7 4 14 8-14 8Z"/>',
    log: '<path d="M8 6h12M8 12h12M8 18h12"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>',
    cancel: '<rect x="5" y="5" width="14" height="14" rx="1"/>',
  };
  return `<svg class="job-action-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${shapes[action] || ''}</svg>`;
}

/**
 * Render stable Start, Log and Cancel slots across idle, active and protected phases.
 * Unavailable actions remain disabled; cancellation reasons are accessible tooltips.
 * @param {Object} job Job configuration with current runtime and saved-log metadata.
 * @returns {string} Escaped action markup; does not initiate any action.
 */
function renderJobActions(job) {
  const running = !!job.running;
  const startDisabled = running || !_isDataDirReady() || job.enabled === false;
  const startHint = running ? jobsT('jobs.running') : job.enabled === false ? jobsT('jobs.disabled') : !_isDataDirReady() ? jobsT('jobs.dataDirRequired') : jobsT('jobs.start');
  const logAvailable = running ? job.run_log_available !== false : !!job.last_log_file;
  const logHint = logAvailable ? jobsT(running ? 'jobs.showLiveLog' : 'jobs.showLog') : jobsT('jobs.compact.noLog');
  const cancelDisabled = !running || !job.cancel_allowed || job.cancel_requested || !job.run_id || _coreState().currentRole === 'viewer';
  const cancelHint = running && job.cancel_message_key ? jobsT(job.cancel_message_key)
    : job.cancel_requested ? jobsT('jobs.cancelPending') : jobsT('jobs.cancelJob');
  return `<div class="job-action-stack">
    <button class="btn btn-primary btn-sm" data-jobs-action="start-job" data-job-key="${escHtml(job.key)}" title="${escHtml(startHint)}" ${startDisabled ? 'disabled' : ''}>${jobActionIcon('start')}<span>${escHtml(jobsT('jobs.startAction'))}</span></button>
    <button class="btn btn-secondary btn-sm job-log-action" data-jobs-action="open-job-log" data-job-key="${escHtml(job.key)}" title="${escHtml(logHint)}" aria-label="${escHtml(logHint)}" ${logAvailable ? '' : 'disabled'}>${jobActionIcon('log')}<span>${escHtml(jobsT('jobs.compact.log'))}</span><span class="job-log-live ${running && logAvailable ? '' : 'is-idle'}" aria-hidden="true">●</span></button>
    <span class="job-cancel-slot" title="${escHtml(cancelHint)}"><button class="btn btn-secondary btn-sm job-cancel-action" data-jobs-action="cancel-job" data-job-key="${escHtml(job.key)}" aria-label="${escHtml(cancelHint)}" ${cancelDisabled ? 'disabled' : ''}>${jobActionIcon('cancel')}<span>${escHtml(jobsT('jobs.compact.cancel'))}</span></button></span>
  </div>`;
}

/** Render proof validity separately from the latest cancelled test attempt. */
function renderJobRestoreVerification(job) {
  const status = String(job.restore_verification_status || '').toLowerCase();
  if (!status) return '';
  const map = {
    verified: { cls: 'success', text: jobsT('jobs.restoreVerified') },
    stale: { cls: 'warning', text: jobsT('jobs.restoreStale') },
    failed: { cls: 'error', text: jobsT('jobs.restoreFailed') },
    never: { cls: 'unknown', text: jobsT('jobs.restoreOpen') },
    not_required: { cls: 'neutral', text: jobsT('jobs.restoreNotRequired') },
  };
  const item = map[status];
  if (!item) return '';
  const cancelled = job.restore_verification_last_test_result === 'cancelled';
  const details = [
    cancelled && job.restore_verification_evidence_date ? ['lastCompletedTest', job.restore_verification_evidence_date] : null,
    job.restore_verification_last_test_date ? [cancelled ? 'lastTestCancelled' : 'lastTest', job.restore_verification_last_test_date] : null,
    job.restore_verification_valid_until ? ['validUntil', job.restore_verification_valid_until] : null,
  ].filter(Boolean);
  const detailText = details.map(([key, date]) => jobsT('jobs.' + key, {date})).join(' · ');
  return `<div class="job-restore-proof"><span class="restore-v-badge ${item.cls}" title="${escHtml(detailText || item.text)}"><span class="job-status-icon">${jobStepIcon(item.cls === 'neutral' ? 'skipped' : item.cls)}</span>${item.text}</span>${details.length ? `<dl class="jobs-restore-dates">${details.map(([key, date]) => `<dt>${escHtml(jobsT(`jobs.compact.${key}`))}</dt><dd>${escHtml(date)}</dd>`).join('')}</dl>` : ''}</div>`;
}

function resolveJobIcon(job) {
  const allowed = new Set([
    'flash', 'appdata', 'photos', 'vms', 'sonstiges',
    'docker', 'folder', 'cloud', 'archive',
    'database', 'server', 'home', 'music', 'video',
    'documents', 'code', 'camera', 'usb', 'shield',
  ]);
  const icon = String(job?.icon || '').trim().toLowerCase();
  if (icon && allowed.has(icon)) return icon;
  return 'archive';
}

function resolveJobIconColor(job) {
  const allowed = new Set([
    'blue', 'indigo', 'purple', 'pink',
    'green', 'lime', 'violet',
    'amber', 'orange',
    'red', 'rose',
    'teal', 'cyan', 'gray', 'theme-blue', 'theme-orange', 'theme-purple', 'theme-green',
  ]);
  const color = String(job?.icon_color || '').trim().toLowerCase();
  return allowed.has(color) ? color : '';
}

function statusLabel(s) {
  return {
    success: 'OK',
    skipped: jobsT('jobs.statusSkipped'),
    warning: jobsT('jobs.statusWarning'),
    cancelled: jobsT('jobs.statusCancelled'),
    error: jobsT('jobs.statusError'),
  }[s] || s;
}

function toggleJobMenu(e, key) {
  e.stopPropagation();
  const menu = document.getElementById(`job-menu-${key}`);
  if (!menu) return;
  const isHidden = menu.classList.contains('hidden');
  closeAllJobMenus();
  if (isHidden) menu.classList.remove('hidden');
}

function closeAllJobMenus() {
  document.querySelectorAll('.job-menu-dropdown').forEach(m => m.classList.add('hidden'));
}

document.addEventListener('click', closeAllJobMenus);

function _showDeleteJobModalForKey(jobKey) {
  const job = jobsState.jobs.find(j => j.key === jobKey);
  if (!job) return;
  showDeleteJobModal(jobKey, job.display_name || job.name || job.key);
}

function onJobsGridClick(event) {
  const btn = event.target.closest('[data-jobs-action]');
  if (!btn || btn.disabled) return;

  const action = btn.dataset.jobsAction || '';
  const jobKey = btn.dataset.jobKey || '';

  if (action === 'toggle-workflow' || action === 'select-details') {
    if (action === 'toggle-workflow') {
      jobWorkflowOpen.has(jobKey) ? jobWorkflowOpen.delete(jobKey) : jobWorkflowOpen.add(jobKey);
    } else {
      btn.dataset.jobView === 'data' ? jobDataView.add(jobKey) : jobDataView.delete(jobKey);
    }
    renderJobsGrid(jobsState.jobs);
    // Keep keyboard focus on the trigger while an explicit opening may reveal the card.
    document.getElementById(`job-card-${jobKey}`)?.querySelector(action === 'toggle-workflow'
      ? '[data-jobs-action="toggle-workflow"]' : `[data-job-view="${jobDataView.has(jobKey) ? 'data' : 'workflow'}"]`)?.focus({preventScroll:true});
    if (action === 'toggle-workflow' && jobWorkflowOpen.has(jobKey)) {
      scrollExpandedCardIntoView(() => jobWorkflowOpen.has(jobKey) ? document.getElementById(`job-card-${jobKey}`) : null);
    }
    return;
  }
  if (action === 'open-wizard') return openWizard();
  if (action === 'open-job-log') {
    const job = jobsState.jobs.find(job => job.key === jobKey);
    if (job?.running && job.run_log_available !== false) return openLogPanel(jobKey);
    if (!job?.running && job?.last_log_file) window.BBUI?.components?.logViewer?.open?.(job.last_log_file);
    return;
  }
  if (action === 'open-log') return openLogPanel(jobKey);
  if (action === 'open-saved-log') {
    const logFile = jobsState.jobs.find(job => job.key === jobKey)?.last_log_file;
    if (logFile) window.BBUI?.components?.logViewer?.open?.(logFile);
    return;
  }
  if (action === 'start-job') return showStartModal(jobKey);
  if (action === 'cancel-job') return showCancelJobModal(jobKey);
  if (action === 'toggle-menu') return toggleJobMenu(event, jobKey);
  if (action === 'edit-job') {
    closeAllJobMenus();
    return openWizardForJob(jobKey, 'edit');
  }
  if (action === 'show-schedule') {
    closeAllJobMenus();
    return showScheduleModal(jobKey);
  }
  if (action === 'toggle-enabled') {
    closeAllJobMenus();
    return setJobEnabled(jobKey, btn.dataset.jobEnabled !== 'true');
  }
  if (action === 'delete-job') {
    closeAllJobMenus();
    return _showDeleteJobModalForKey(jobKey);
  }
}

async function setJobEnabled(jobKey, enabled) {
  try {
    const res = await fetch('/api/jobs/enabled', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_key: jobKey, enabled: !!enabled }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(apiErrorMessage(data, res.status));
    await refreshJobs();
    showMsg('jobs-message', 'success', jobsT('jobs.toggleSuccess', {
      state: jobsT(enabled ? 'jobs.enabledState' : 'jobs.disabledState'),
      key: jobKey,
    }));
  } catch (err) {
    showJobsError(jobsT('jobs.toggleFailed', { message: err.message }));
  }
}

/** Confirm a manual start with a fresh, server-local choice for today's schedule. */
async function showStartModal(jobKey) {
  const canStart = _isDataDirReady();
  if (!canStart) {
    showMsg('jobs-message', 'error', jobsT('jobs.dataDirRequired'));
    return;
  }
  const job = jobsState.jobs.find(j => j.key === jobKey);
  if (!job) return;
  if (job.enabled === false) {
    showMsg('jobs-message', 'warning', jobsT('jobs.disabledWithKey', { key: jobKey }));
    return;
  }

  jobsState.pendingJobKey = jobKey;
  jobsState.confirmAction = 'start';
  jobsState.earlyRun = null;

  const titleName = job.name || job.display_name || 'Backup';
  document.getElementById('modal-title').textContent = jobsT('jobs.startTitle', { name: titleName });
  document.getElementById('modal-description').textContent =
    jobsT('jobs.startDescription', { name: job.display_name || job.key });

  const infoEl = document.getElementById('modal-info');
  const items = [];

  const dockerWarning = jobRuntimeWarningText(job, 'docker');
  if (dockerWarning) {
    items.push(`<div class="modal-info-item warning">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16" color="var(--warning)">
        <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
        <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
      </svg>
      <span class="modal-info-text">${dockerWarning}</span>
    </div>`);
  }

  const vmWarning = jobRuntimeWarningText(job, 'vm');
  if (vmWarning) {
    items.push(`<div class="modal-info-item warning">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16" color="var(--warning)">
        <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
        <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
      </svg>
      <span class="modal-info-text">${vmWarning}</span>
    </div>`);
  }

  items.push(`<div class="modal-info-item info">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16" color="var(--accent)">
      <circle cx="12" cy="12" r="10"/>
      <line x1="12" y1="8" x2="12" y2="12"/>
      <line x1="12" y1="16" x2="12.01" y2="16"/>
    </svg>
    <span class="modal-info-text">${jobsT('jobs.liveLogInfo')}</span>
  </div>`);

  infoEl.innerHTML = items.join('');
  const pwWrap = document.getElementById('modal-passphrase-delete-wrap');
  const pwCb   = document.getElementById('modal-delete-passphrase');
  const pwPath = document.getElementById('modal-delete-passphrase-path');
  const confirmBtn = document.getElementById('modal-confirm-btn');
  if (confirmBtn) {
    confirmBtn.className = 'btn btn-primary';
    confirmBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16"><polygon points="5 3 19 12 5 21 5 3"/></svg> ${jobsT('jobs.startNow')}`;
    confirmBtn.disabled = true;
  }
  if (pwWrap) pwWrap.classList.add('hidden');
  if (pwCb) pwCb.checked = false;
  if (pwPath) pwPath.textContent = '';
  document.getElementById('confirm-modal').classList.remove('hidden');
  captureConfirmModalCloseSnapshot();

  const request = {};
  jobsState.startRequest = request;
  let offer = null;
  let unavailable = false;
  try {
    const response = await fetch('/api/schedules', {signal: window.AbortSignal?.timeout?.(5000)});
    if (!response.ok) throw new Error('schedule unavailable');
    offer = (await response.json())[jobKey]?.early_run;
  } catch {
    unavailable = true;
  }
  if (jobsState.startRequest !== request || jobsState.confirmAction !== 'start' || jobsState.pendingJobKey !== jobKey) return;
  if (offer) {
    jobsState.earlyRun = offer;
    const time = offer.at.slice(11, 16);
    items.push(`<label class="modal-info-item form-checkbox-row">
      <input type="checkbox" id="modal-cover-scheduled-run">
      <span class="modal-info-text"><strong>${escHtml(jobsT('jobs.earlyRun', { time }))}</strong><br>
      ${escHtml(jobsT('jobs.earlyRunHint'))}</span>
    </label>`);
  } else if (unavailable) {
    items.push(`<div class="modal-info-item warning">${escHtml(jobsT('jobs.scheduleUnavailable'))}</div>`);
  }
  infoEl.innerHTML = items.join('');
  captureConfirmModalCloseSnapshot();
  if (confirmBtn) confirmBtn.disabled = false;
}

function showCancelJobModal(jobKey) {
  const job = jobsState.jobs.find(j => j.key === jobKey);
  if (!job || !job.running || !job.run_id) return;
  jobsState.pendingJobKey = jobKey;
  jobsState.confirmAction = 'cancel';
  const name = job.name || job.display_name || job.key;
  document.getElementById('modal-title').textContent = jobsT('jobs.cancelTitle', { name });
  document.getElementById('modal-description').textContent = jobsT('jobs.cancelDescription');
  document.getElementById('modal-info').innerHTML = `<div class="modal-info-item warning"><span class="modal-info-text">${jobsT('jobs.cancelWarning')}</span></div>`;
  const confirmWrap = document.getElementById('modal-confirm-input-wrap');
  const confirmInput = document.getElementById('modal-confirm-input');
  const passphraseWrap = document.getElementById('modal-passphrase-delete-wrap');
  const passphraseCheckbox = document.getElementById('modal-delete-passphrase');
  if (confirmWrap) confirmWrap.classList.add('hidden');
  if (confirmInput) confirmInput.value = '';
  if (passphraseWrap) passphraseWrap.classList.add('hidden');
  if (passphraseCheckbox) passphraseCheckbox.checked = false;
  const confirmBtn = document.getElementById('modal-confirm-btn');
  confirmBtn.className = 'btn btn-danger';
  confirmBtn.textContent = jobsT('jobs.cancelNow');
  confirmBtn.disabled = false;
  document.getElementById('confirm-modal').classList.remove('hidden');
  captureConfirmModalCloseSnapshot();
}

function closeModal(options = {}) {
  if (!options?.force && scheduleModalHelpers().confirmDiscardIfDirty?.(
    confirmModalHasUnsavedInput(),
    () => closeModal({ force: true })
  ) === false) return false;
  document.getElementById('confirm-modal').classList.add('hidden');
  jobsState.startRequest = null;
  jobsState.earlyRun = null;
  jobsState.pendingJobKey = null;
  jobsState.pendingDeleteJobKey = null;
  jobsState.confirmAction = 'start';
  jobsState.confirmCloseSnapshot = '';
  const confirmBtn = document.getElementById('modal-confirm-btn');
  if (confirmBtn) {
    confirmBtn.className = 'btn btn-primary';
    confirmBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16"><polygon points="5 3 19 12 5 21 5 3"/></svg> ${jobsT('jobs.startNow')}`;
    confirmBtn.disabled = false;
  }
  const wrap = document.getElementById('modal-confirm-input-wrap');
  if (wrap) wrap.classList.add('hidden');
  const inp = document.getElementById('modal-confirm-input');
  if (inp) inp.value = '';
  const pwWrap = document.getElementById('modal-passphrase-delete-wrap');
  const pwCb   = document.getElementById('modal-delete-passphrase');
  const pwPath = document.getElementById('modal-delete-passphrase-path');
  if (pwWrap) pwWrap.classList.add('hidden');
  if (pwCb) pwCb.checked = false;
  if (pwPath) pwPath.textContent = '';
}

async function showDeleteJobModal(jobKey, displayName) {
  jobsState.pendingDeleteJobKey = jobKey;
  jobsState.confirmAction = 'delete';
  document.getElementById('modal-title').textContent = jobsT('jobs.deleteTitle');
  document.getElementById('modal-description').textContent =
    jobsT('jobs.deleteDescription', { name: displayName });
  document.getElementById('modal-info').innerHTML = `
    <div class="modal-info-item warning">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16" color="var(--warning)">
        <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
        <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
      </svg>
      <span class="modal-info-text">${jobsT('jobs.deleteKeepsRepository')}</span>
    </div>`;
  document.getElementById('modal-info').innerHTML += `
    <label class="form-checkbox-row" style="margin-top:10px">
      <input type="checkbox" id="modal-delete-artifacts">
      ${jobsT('jobs.deleteArtifacts')}
    </label>`;

  const pwWrap = document.getElementById('modal-passphrase-delete-wrap');
  const pwCb   = document.getElementById('modal-delete-passphrase');
  const pwPath = document.getElementById('modal-delete-passphrase-path');
  pwWrap.classList.add('hidden');
  pwCb.checked = false;
  if (jobKey) {
    try {
      const res  = await fetch(`/api/wizard/passphrase-check?job_key=${encodeURIComponent(jobKey)}`);
      const data = await res.json();
      if (data.exists) {
        pwPath.textContent = data.path;
        pwWrap.classList.remove('hidden');
      }
    } catch (_) {}
  }

  const wrap = document.getElementById('modal-confirm-input-wrap');
  const label = document.getElementById('modal-confirm-input-label');
  const inp   = document.getElementById('modal-confirm-input');
  label.textContent = jobsT('jobs.confirmDelete', { key: jobKey });
  inp.value = '';
  inp.dataset.expected = jobKey;
  wrap.classList.remove('hidden');
  setTimeout(() => inp.focus(), 50);

  const confirmBtn = document.getElementById('modal-confirm-btn');
  confirmBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="16" height="16">
    <polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/>
    <path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4h6v2"/>
  </svg> ${jobsT('jobs.delete')}`;
  confirmBtn.className = 'btn btn-danger';
  confirmBtn.disabled = true;
  document.getElementById('confirm-modal').classList.remove('hidden');
  captureConfirmModalCloseSnapshot();
}

function checkDeleteConfirmInput() {
  if (jobsState.confirmAction !== 'delete') return;
  const inp = document.getElementById('modal-confirm-input');
  const btn = document.getElementById('modal-confirm-btn');
  if (!inp || !btn) return;
  btn.disabled = inp.value.trim() !== inp.dataset.expected;
}

function confirmModalPrimaryAction() {
  if (jobsState.confirmAction === 'delete') return confirmJobDelete();
  if (jobsState.confirmAction === 'cancel') return confirmJobCancel();
  return confirmJobStart();
}

async function confirmJobCancel() {
  const jobKey = jobsState.pendingJobKey;
  const job = jobsState.jobs.find(j => j.key === jobKey);
  if (!job?.run_id) return;
  closeModal({ force: true });
  try {
    const res = await fetch('/api/jobs/cancel', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_key: jobKey, run_id: job.run_id }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(apiErrorMessage(data, res.status));
    showMsg('jobs-message', 'warning', jobsT(data.message_key || 'jobs.cancelRequested'));
    await _pollRunningStates();
  } catch (err) {
    showJobsError(jobsT('jobs.cancelFailed', { message: err.message }));
  }
}

async function confirmJobDelete() {
  const jobKey = jobsState.pendingDeleteJobKey;
  if (!jobKey) return;
  const deletePassphrase = document.getElementById('modal-delete-passphrase').checked;
  const deleteArtifacts = document.getElementById('modal-delete-artifacts')?.checked || false;
  closeModal({ force: true });
  try {
    const res = await fetch('/api/jobs', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_key: jobKey, delete_passphrase: deletePassphrase, delete_artifacts: deleteArtifacts }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(apiErrorMessage(data, res.status));
    jobsState.loaded = false;
    await refreshJobs();
    const extra = [
      data.deleted_status_files ? jobsT('jobs.statusFiles', { count: data.deleted_status_files }) : '',
      data.deleted_log_files    ? jobsT('jobs.logFiles', { count: data.deleted_log_files }) : '',
      data.deleted_passphrase   ? jobsT('jobs.passphraseFile') : '',
    ].filter(Boolean).join(', ');
    showMsg('jobs-message', 'success',
      jobsT('jobs.deleted', { filename: data.filename, extra: extra ? ` · ${extra}` : '' }));
  } catch (err) {
    showJobsError(jobsT('jobs.deleteFailed', { message: err.message }));
  }
}

async function confirmJobStart() {
  const jobKey = jobsState.pendingJobKey;
  if (!jobKey) return;
  const body = { job_key: jobKey };
  if (jobsState.earlyRun && document.getElementById('modal-cover-scheduled-run')?.checked) {
    body.early_run = jobsState.earlyRun;
  }

  closeModal({ force: true });

  const btn = document.getElementById('modal-confirm-btn');
  if (btn) btn.disabled = true;

  try {
    const res = await fetch('/api/jobs/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.code === 'early_run_changed' ? jobsT('jobs.earlyRunChanged') : apiErrorMessage(data, res.status));

    await refreshJobs();
  } catch (err) {
    showJobsError(jobsT('jobs.startFailed', { message: err.message }));
  } finally {
    if (btn) btn.disabled = false;
  }
}

// ── Log-Panel & SSE ───────────────────────────────────────────────────────────

/** Open the themed log; an optional run ID prevents reconnecting to a later run. */
function openLogPanel(jobKey, runId = '') {
  jobsState.activityLog?.close();
  jobsState.activityLog = null;
  const job = jobsState.jobs.find(j => j.key === jobKey);
  jobsState.logRunId = runId || job?.run_id || '';
  const title = jobsT('jobs.logTitle', { name: job ? (job.display_name || job.key) : jobKey });

  document.getElementById('log-panel-title-text').removeAttribute('data-i18n');
  document.getElementById('log-panel-title-text').textContent = title;
  document.getElementById('log-output').textContent = '';
  setLogStatus('running');

  const logPanel = document.getElementById('log-panel');
  if (job) {
    const slotId = `log-slot-${jobsLocationKey(job)}`;
    const slot = document.getElementById(slotId);
    if (slot) slot.appendChild(logPanel);
  }
  logPanel.classList.remove('hidden');

  if (jobsState.activeEventSource) {
    jobsState.activeEventSource.close();
    jobsState.activeEventSource = null;
  }
  if (jobsState.logTransportCheckTimer) {
    clearTimeout(jobsState.logTransportCheckTimer);
    jobsState.logTransportCheckTimer = null;
  }

  if (job?.run_file_activity) {
    jobsState.activityLog = window.BBUI.components.activityLog.create({
      job: jobKey,
      run: jobsState.logRunId,
      output: document.getElementById('log-output'),
      onFollow: follow => { jobsState.logAutoScroll = follow; },
      onStatus: data => {
        if (data.running) return setLogStatus('running');
        if (data.exit_code === null) {
          const badge = document.getElementById('log-status-badge');
          badge.className = 'badge';
          badge.textContent = jobsT('jobs.activityLogEnded');
          return;
        }
        const code = Number(data.exit_code);
        const status = code === 0 ? 'success'
          : (code === 1 && data.phase === 'completed' ? 'warning'
            : (code === 130 ? 'cancelled' : (data.phase === 'skipped' ? 'skipped' : 'error')));
        setLogStatus(status, code);
      },
    });
    return;
  }

  const es = new EventSource(`/api/jobs/log/stream?job=${encodeURIComponent(jobKey)}${jobsState.logRunId ? '&run=' + encodeURIComponent(jobsState.logRunId) : ''}`);
  jobsState.activeEventSource = es;
  jobsState.logAutoScroll = true;

  es.addEventListener('open', () => {
    if (jobsState.activeEventSource !== es) return;
    setLogStatus('running');
    if (jobsState.logTransportCheckTimer) {
      clearTimeout(jobsState.logTransportCheckTimer);
      jobsState.logTransportCheckTimer = null;
    }
  });

  es.onmessage = (e) => {
    if (jobsState.activeEventSource !== es) return;
    setLogStatus('running');
    appendLogLine(e.data);
  };

  es.addEventListener('done', (e) => {
    if (jobsState.activeEventSource !== es) return;
    const code = e.data;
    const numericCode = parseInt(code, 10);
    const state = numericCode === 0
      ? 'success'
      : (numericCode === 130 ? 'cancelled' : (isResourceLockSkipExit(code) ? 'skipped' : 'error'));
    setLogStatus(state, code);
    es.close();
    jobsState.activeEventSource = null;
    if (jobsState.logTransportCheckTimer) {
      clearTimeout(jobsState.logTransportCheckTimer);
      jobsState.logTransportCheckTimer = null;
    }
    setTimeout(refreshJobs, 1500);
  });

  es.addEventListener('error', (e) => {
    if (jobsState.activeEventSource !== es) return;
    if (typeof e.data === 'string' && e.data) {
      appendLogLine(jobsT('jobs.logError', { message: e.data }));
      setLogStatus('error', '?');
      es.close();
      jobsState.activeEventSource = null;
      return;
    }
    handleLogTransportError(es, jobKey);
  });
}

function handleLogTransportError(es, jobKey) {
  if (jobsState.activeEventSource !== es) return;
  if (jobsState.logTransportCheckTimer) {
    return;
  }
  setLogStatus('running');
  jobsState.logTransportCheckTimer = setTimeout(async () => {
    jobsState.logTransportCheckTimer = null;
    if (jobsState.activeEventSource !== es) return;
    try {
      const res = await fetch('/api/jobs/running');
      if (!res.ok) return;
      const running = await res.json();
      const state = running?.[jobKey] || {};
      if (state.running) {
        setLogStatus('running');
        return;
      }
      if (state.exit_code !== undefined && state.exit_code !== null) {
        const code = String(state.exit_code);
        const numericCode = parseInt(code, 10);
        const finalState = numericCode === 0
          ? 'success'
          : (numericCode === 130 ? 'cancelled' : (isResourceLockSkipExit(code) ? 'skipped' : 'error'));
        setLogStatus(finalState, code);
        es.close();
        jobsState.activeEventSource = null;
        setTimeout(refreshJobs, 500);
        return;
      }
      setTimeout(refreshJobs, 500);
    } catch (_) {
      // Keep the running state; a later browser reconnect or manual refresh can resolve it.
    }
  }, 1500);
}

function isResourceLockSkipExit(exitCode) {
  if (parseInt(exitCode, 10) !== 2) return false;
  const el = document.getElementById('log-output');
  const text = el ? String(el.textContent || '') : '';
  return /Job is being skipped: resource locked by/i.test(text);
}

function appendLogLine(line) {
  const el = document.getElementById('log-output');
  if (!el) return;
  el.append(document.createTextNode(`${line}\n`));
  if (jobsState.logAutoScroll) {
    el.scrollTop = el.scrollHeight;
  } else {
    checkScrollHint(el);
  }
}

function checkScrollHint(logEl) {
  if (jobsState.activityLog) return jobsState.activityLog.onScroll();
  const hint = document.getElementById('log-scroll-hint');
  if (!hint) return;
  const atBottom = logEl.scrollHeight - logEl.scrollTop <= logEl.clientHeight + 40;
  hint.classList.toggle('visible', !atBottom);
  jobsState.logAutoScroll = atBottom;
}

function scrollLogToBottom() {
  if (jobsState.activityLog) return jobsState.activityLog.tail();
  const el = document.getElementById('log-output');
  if (el) {
    el.scrollTop = el.scrollHeight;
    jobsState.logAutoScroll = true;
    const hint = document.getElementById('log-scroll-hint');
    if (hint) hint.classList.remove('visible');
  }
}

function setLogStatus(state, exitCode) {
  const badge = document.getElementById('log-status-badge');
  if (!badge) return;
  const exit = String(exitCode ?? '');
  if (state === 'running') {
    badge.className = 'badge';
    badge.textContent = '';
    const dot = document.createElement('span');
    dot.className = 'running-dot';
    dot.style.marginRight = '4px';
    badge.append(dot, document.createTextNode(jobsT('jobs.running')));
  } else if (state === 'success') {
    badge.className = 'badge success';
    badge.textContent = '';
    const dot = document.createElement('span');
    dot.className = 'badge-dot';
    badge.append(dot, document.createTextNode(jobsT('jobs.logDone', { code: exit })));
  } else if (state === 'warning') {
    badge.className = 'badge warning';
    badge.textContent = jobsT('jobs.logWarning', { code: exit });
  } else if (state === 'cancelled') {
    badge.className = 'badge warning';
    badge.textContent = jobsT('jobs.logCancelled', { code: exit });
  } else if (state === 'skipped') {
    badge.className = 'badge skipped';
    badge.textContent = jobsT('jobs.logSkipped', { code: exit });
  } else {
    badge.className = 'badge error';
    badge.textContent = '';
    const dot = document.createElement('span');
    dot.className = 'badge-dot';
    badge.append(dot, document.createTextNode(jobsT('jobs.logFailed', { code: exit })));
  }
}

function clearLog() {
  if (jobsState.activityLog) return jobsState.activityLog.clear();
  const el = document.getElementById('log-output');
  if (el) el.textContent = '';
}

function closeLogPanel() {
  jobsState.logRunId = '';
  jobsState.activityLog?.close();
  jobsState.activityLog = null;
  document.getElementById('log-panel').classList.add('hidden');
  if (jobsState.activeEventSource) {
    jobsState.activeEventSource.close();
    jobsState.activeEventSource = null;
  }
  if (jobsState.logTransportCheckTimer) {
    clearTimeout(jobsState.logTransportCheckTimer);
    jobsState.logTransportCheckTimer = null;
  }
}

// ── Schedule Modal ────────────────────────────────────────────────────────────

function _updateScheduleModalTitle(jobKey, displayName) {
  const titleEl = document.getElementById('schedule-modal-title');
  if (!titleEl) return;
  if (displayName) {
    titleEl.textContent = jobsT('schedule.titleFor', { name: displayName });
  } else {
    const job = jobsState.jobs.find(j => j.key === jobKey);
    if (job) {
      titleEl.textContent = jobsT('schedule.titleFor', {
        name: job.name || job.display_name,
      });
    } else {
      titleEl.textContent = jobsT('schedule.titleFor', { name: jobKey });
    }
  }
}

function showScheduleModal(jobKey, displayName) {
  scheduleModalState.jobKey = jobKey;
  _updateScheduleModalTitle(jobKey, displayName);

  const schedules = _coreSchedules();
  const existing = schedules[jobKey];
  if (existing) {
    document.getElementById('schedule-enabled').checked = existing.enabled !== false;
    const parsed = parseCronToFrequency(existing.cron);
    scheduleModalState.frequency = parsed.freq;
    scheduleModalState.dow = parsed.dow;
    document.getElementById('schedule-hour').value   = parsed.hour;
    document.getElementById('schedule-minute').value = parsed.minute;
    document.getElementById('schedule-dom').value    = parsed.dom;
    document.getElementById('schedule-cron-custom').value = existing.cron;
    document.getElementById('schedule-delete-btn').style.display = '';
  } else {
    document.getElementById('schedule-enabled').checked = true;
    scheduleModalState.frequency = 'daily';
    scheduleModalState.dow = 1;
    document.getElementById('schedule-hour').value   = 3;
    document.getElementById('schedule-minute').value = 0;
    document.getElementById('schedule-dom').value    = 1;
    document.getElementById('schedule-cron-custom').value = '0 3 * * *';
    document.getElementById('schedule-delete-btn').style.display = 'none';
  }

  _applyFrequencyUI(scheduleModalState.frequency);
  updateSchedulePreview();
  document.getElementById('schedule-modal').classList.remove('hidden');
  scheduleCaptureCloseSnapshot();
}

function closeScheduleModal(options = {}) {
  if (!options?.force && scheduleModalHelpers().confirmDiscardIfDirty?.(
    scheduleHasUnsavedChanges(),
    () => closeScheduleModal({ force: true })
  ) === false) return false;
  document.getElementById('schedule-modal').classList.add('hidden');
  scheduleModalState.jobKey = null;
  scheduleModalState.closeSnapshot = '';
  return true;
}

/** Select a frequency mode and immediately refresh its cron preview. */
function setFrequency(freq) {
  scheduleModalState.frequency = freq;
  _applyFrequencyUI(freq);
  updateSchedulePreview();
}

function _applyFrequencyUI(freq) {
  document.querySelectorAll('.freq-btn').forEach(b => {
    b.classList.toggle('active', b.dataset.freq === freq);
  });
  document.getElementById('schedule-time-row').classList.toggle('hidden', freq === 'custom');
  document.getElementById('schedule-dow-row').classList.toggle('hidden', freq !== 'weekly');
  document.getElementById('schedule-dom-row').classList.toggle('hidden', freq !== 'monthly');
  document.getElementById('schedule-custom-row').classList.toggle('hidden', freq !== 'custom');
}

function selectDow(dow) {
  scheduleModalState.dow = dow;
  document.querySelectorAll('.dow-btn').forEach(b => {
    b.classList.toggle('active', parseInt(b.dataset.dow) === dow);
  });
  updateSchedulePreview();
}

function buildCronExpression() {
  const freq   = scheduleModalState.frequency;
  const hour   = parseInt(document.getElementById('schedule-hour').value)   || 0;
  const minute = parseInt(document.getElementById('schedule-minute').value) || 0;
  const dom    = parseInt(document.getElementById('schedule-dom').value)    || 1;
  const dow    = scheduleModalState.dow;

  const h = Math.min(23, Math.max(0, hour));
  const m = Math.min(59, Math.max(0, minute));
  const d = Math.min(28, Math.max(1, dom));

  if (freq === 'daily')   return `${m} ${h} * * *`;
  if (freq === 'weekly')  return `${m} ${h} * * ${dow}`;
  if (freq === 'monthly') return `${m} ${h} ${d} * *`;
  return document.getElementById('schedule-cron-custom').value.trim();
}

function updateSchedulePreview() {
  const cron = buildCronExpression();
  const next = calcNextRun(cron);
  const el   = document.getElementById('schedule-next-run-text');
  if (!el) return;
  if (next) {
    el.textContent = jobsT('schedule.nextRun', { date: fmtDateShort(next) });
  } else {
    el.textContent = cron ? jobsT('schedule.invalid') : '—';
  }
}

async function saveScheduleAction() {
  const jobKey = scheduleModalState.jobKey;
  if (!jobKey) return;

  const cron    = buildCronExpression();
  const enabled = document.getElementById('schedule-enabled').checked;

  try {
    const res = await fetch('/api/schedules', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_key: jobKey, cron, enabled }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(apiErrorMessage(data, res.status));
    const schedules = _coreSchedules();
    const previous = schedules[jobKey];
    if (!previous || previous.cron !== cron || previous.enabled !== enabled) {
      schedules[jobKey] = { cron, enabled };
    }
    _coreSetSchedules(schedules);
    closeScheduleModal({ force: true });
    _onScheduleChanged(jobKey);
  } catch (err) {
    if (window.BBUI?.components?.toast?.error) {
      window.BBUI.components.toast.error('jobs-message', jobsT('schedule.saveError', { message: err.message }));
    } else {
      alert(jobsT('schedule.saveError', { message: err.message }));
    }
  }
}

async function deleteScheduleAction() {
  const jobKey = scheduleModalState.jobKey;
  if (!jobKey) return;

  try {
    const res = await fetch('/api/schedules', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ job_key: jobKey }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(apiErrorMessage(data, res.status));
    const schedules = _coreSchedules();
    delete schedules[jobKey];
    _coreSetSchedules(schedules);
    closeScheduleModal({ force: true });
    _onScheduleChanged(jobKey);
  } catch (err) {
    if (window.BBUI?.components?.toast?.error) {
      window.BBUI.components.toast.error('jobs-message', jobsT('schedule.deleteError', { message: err.message }));
    } else {
      alert(jobsT('schedule.deleteError', { message: err.message }));
    }
  }
}

function _onScheduleChanged(jobKey) {
  if (jobKey === 'restore_test') {
    _updateRTScheduleBtn();
  } else {
    renderJobsGrid(jobsState.jobs);
  }
}

// ── Cron utilities ────────────────────────────────────────────────────────────

/** Parse lossless daily/weekly/monthly presets; retain all other cron text as custom.
 * Returns editor fields without narrowing lists, ranges, steps or wildcards.
 */
function parseCronToFrequency(cron) {
  const parts = (cron || '').trim().split(/\s+/);
  const result = { freq: 'custom', hour: 3, minute: 0, dom: 1, dow: 1 };
  if (parts.length !== 5) return result;
  const [minF, hrF, domF, monF, dowF] = parts;
  const integer = (field, lo, hi) => /^(0|[1-9]\d*)$/.test(field) && Number(field) >= lo && Number(field) <= hi;
  if (!integer(minF, 0, 59) || !integer(hrF, 0, 23) || monF !== '*') return result;
  result.hour = Number(hrF);
  result.minute = Number(minF);
  if (domF === '*' && dowF === '*') {
    result.freq = 'daily';
  } else if (domF === '*' && integer(dowF, 0, 6)) {
    result.freq = 'weekly';
    result.dow = Number(dowF);
  } else if (dowF === '*' && integer(domF, 1, 28)) {
    result.freq = 'monthly';
    result.dom = Number(domF);
  }
  return result;
}

function calcNextRun(cron) {
  if (!cron) return null;
  const parts = cron.trim().split(/\s+/);
  if (parts.length !== 5) return null;

  function parseField(f, lo, hi) {
    if (f === '*') return Array.from({length: hi - lo + 1}, (_, i) => i + lo);
    const result = new Set();
    for (const part of f.split(',')) {
      if (part.includes('/')) {
        const [range, step] = part.split('/');
        const s = parseInt(step);
        const start = range === '*' ? lo : parseInt(range.split('-')[0]);
        for (let i = start; i <= hi; i += s) result.add(i);
      } else if (part.includes('-')) {
        const [a, b] = part.split('-').map(Number);
        for (let i = a; i <= b; i++) result.add(i);
      } else {
        const n = parseInt(part);
        if (!isNaN(n)) result.add(n);
      }
    }
    return [...result].sort((a, b) => a - b);
  }

  const [minF, hrF, domF, monF, dowF] = parts;
  const mins   = parseField(minF, 0, 59);
  const hours  = parseField(hrF,  0, 23);
  const months = parseField(monF, 1, 12);
  const doms   = parseField(domF, 1, 31);
  const dows   = new Set(parseField(dowF, 0, 6).map(d => d % 7));

  const t = new Date();
  t.setSeconds(0, 0);
  t.setMinutes(t.getMinutes() + 1);

  for (let i = 0; i < 527041; i++) {
    if (months.includes(t.getMonth() + 1) &&
        doms.includes(t.getDate()) &&
        dows.has(t.getDay()) &&
        hours.includes(t.getHours()) &&
        mins.includes(t.getMinutes())) {
      return new Date(t);
    }
    t.setMinutes(t.getMinutes() + 1);
  }
  return null;
}

function fmtDateShort(d) {
  if (!d) return '—';
  const language = window.BBUI?.components?.i18n?.getLanguage?.() || 'de';
  return new Intl.DateTimeFormat(language === 'en' ? 'en-GB' : 'de-DE', {
    weekday: 'short',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(d);
}

window.addEventListener?.('bbui:language-changed', () => {
  if (jobsState.loaded) renderJobsGrid(jobsState.jobs);
  if (scheduleModalState.jobKey) {
    _updateScheduleModalTitle(scheduleModalState.jobKey);
    updateSchedulePreview();
  }
});

// ── Jobs-Meldungen ────────────────────────────────────────────────────────────

function showJobsError(msg) {
  showMsg('jobs-message', 'error', msg);
}

function showJobsEmpty(html) {
  const el = document.getElementById('jobs-message');
  if (!el) return;
  el.className = 'status-message empty-state';
  el.innerHTML = html;
}

function hideJobsMessage() {
  hideEl('jobs-message');
}

/**
 * Render the full escaped saved outcome in Workflow, separate from a new active run.
 * @param {Object} job Job with an optional saved_status report.
 * @returns {string} Outcome markup, or an empty string without a relevant message.
 */
function renderJobSavedMessage(job) {
  if (!job.saved_status) return '';
  const message = dashboardRunMessage(job.saved_status);
  if (!message.cls || !message.text) return '';
  return `<div class="job-saved-message ${message.cls}"><strong>${escHtml(jobsT('management.lastResult'))}: ${escHtml(statusLabel(job.saved_status.status))}</strong><p>${escHtml(message.text)}</p></div>`;
}

/** Render saved facts inside Data & settings; missing reports are never inferred as success. */
function renderJobSavedStatus(job) {
  if (job.is_utility) return '';
  const facts = {...job, ...(job.saved_status || {})};
  return `${job.saved_status ? '' : `<p class="job-status-empty">${escHtml(jobsT('jobs.neverRun'))}</p>`}${renderDashboardJobDetails(facts)}`;
}

/**
 * Expose schedule lateness independently of the current or last run outcome.
 * @param {Object} job Job configuration with overdue metadata from /api/status.
 * @returns {string} Escaped warning badge, or empty markup when not overdue.
 */
function renderJobBackupOverdue(job) {
  const facts = {...job, ...(job.saved_status || {})};
  if (!facts.backup_overdue) return '';
  const detail = jobsT('dashboard.backupOverdueDetails', {
    date: dashboardAbsoluteTimestamp(facts.backup_overdue_after || facts.backup_overdue_expected_run),
  });
  return `<span class="badge warning job-backup-overdue" title="${escHtml(detail)}"><span class="job-status-icon">${jobStepIcon('warning')}</span>${escHtml(jobsT('dashboard.backupOverdue'))}</span>`;
}

/** Support standard keyboard navigation between the two job detail tabs. */
function onJobDetailsKeydown(event) {
  const tab = event.target.closest('[data-jobs-action="select-details"]');
  if (!tab || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
  event.preventDefault();
  const view = event.key === 'Home' ? 'workflow' : event.key === 'End' ? 'data'
    : tab.dataset.jobView === 'data' ? 'workflow' : 'data';
  const next = tab.parentElement.querySelector(`[data-job-view="${view}"]`);
  next?.click();
}
document.addEventListener('keydown', onJobDetailsKeydown);

/**
 * Navigate from Dashboard to Jobs without starting an action. Open saved facts by
 * default; rendering selects Workflow for a target with a saved outcome message.
 * Apply the requested location after switching workspaces: that switch renders
 * the cached job list, which may still be empty on the first Dashboard visit.
 */
async function openJobsStatus(key = '', location = 'all') {
  if (window.BBUI.jobGroups?.view) {
    await window.BBUI.jobGroups.view('jobs');
    if (window.BBUI.jobGroups.state.view !== 'jobs') return;
  }
  jobsState.selectedLocation = JOBS_LOCATION_ORDER.includes(location) ? location : 'all';
  if (key) { jobWorkflowOpen.add(key); jobDataView.add(key); jobStatusTarget = key; }
  window.BBUI.core.navigate('jobs');
}
