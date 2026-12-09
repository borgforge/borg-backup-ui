'use strict';

// ── Core State ────────────────────────────────────────────────────────────────

const state = {
  currentPage: 'dashboard',
  data: null,
  lastRefresh: null,
  refreshTimer: null,
  REFRESH_INTERVAL_MS: 60_000,
  currentRole: 'viewer',
};

let appCheckIntervalDays = 30;
let schedulesData = {}; // job_key → { cron, enabled }
let globalDataDirReady = true;
let setupRequired = false;
let setupStatusCache = { ts: 0, data: null };
let systemHealthCache = { ts: 0, data: null, promise: null };
let startupStateCache = { mode: 'normal', severity: 'ok', blocking: false, failed_migrations: [], failures: [] };
const coreActions = Object.create(null);
const MAINTENANCE_ALLOWED_PAGES = new Set(['settings', 'hilfe']);

function isStaleDate(dateStr) {
  if (!dateStr) return false;
  const d = new Date(dateStr.replace(' ', 'T'));
  if (isNaN(d)) return false;
  return (Date.now() - d.getTime()) > appCheckIntervalDays * 86400000;
}

// ── Mobile Navigation ────────────────────────────────────────────────────────

function toggleMobileNav() {
  document.querySelector('.sidebar').classList.toggle('mobile-open');
  document.getElementById('mobile-backdrop').classList.toggle('visible');
}

function closeMobileNav() {
  document.querySelector('.sidebar').classList.remove('mobile-open');
  document.getElementById('mobile-backdrop').classList.remove('visible');
}

/** Register or remove a page callback without depending on module load order. */
function setCoreAction(name, fn) {
  const key = String(name || '').trim();
  if (!key) return;
  if (typeof fn === 'function') {
    coreActions[key] = fn;
  } else {
    delete coreActions[key];
  }
}

/** Run a registered page action if its module has provided one. */
function runCoreAction(name) {
  const fn = coreActions[String(name || '').trim()];
  if (typeof fn !== 'function') return;
  fn();
}

function getCurrentPage() {
  return state.currentPage;
}

function isStartupMaintenanceMode() {
  return String(startupStateCache?.mode || '') === 'maintenance';
}

function getStartupState() {
  return { ...startupStateCache };
}

function isMaintenancePageAllowed(page) {
  return MAINTENANCE_ALLOWED_PAGES.has(String(page || ''));
}

/**
 * Load setup status with a ten-second client cache.
 * @param {boolean} [force] Bypass a current cached response.
 * @returns {Promise<object>} Parsed setup status.
 * @throws {Error} When the request fails or the setup flags are missing.
 */
async function fetchSetupStatus(force = false) {
  const now = Date.now();
  let data = setupStatusCache.data;
  if (!force && data && (now - setupStatusCache.ts) <= 10_000) return data;
  const res = await fetch('/api/setup-status', { credentials: 'include' });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  data = await res.json();
  if (typeof data?.global_data_dir_set !== 'boolean' || typeof data?.ready !== 'boolean') {
    throw new Error('Invalid setup status');
  }
  setupStatusCache = { ts: now, data };
  return data;
}

/** Return whether the signed-in role may browse archives and use Browse & Restore. */
function canBrowseArchives() {
  return state.currentRole === 'operator' || state.currentRole === 'admin';
}

function maintenanceFallbackPage() {
  return state.currentRole === 'admin' ? 'settings' : 'hilfe';
}

// ── Navigation ───────────────────────────────────────────────────────────────

/**
 * Activate a page and its refresh/polling actions, honoring role and setup gates.
 * @param {string} page Requested page identifier.
 */
function navigate(page) {
  if ((page === 'settings' && state.currentRole !== 'admin') || (page === 'restore' && !canBrowseArchives())) {
    page = 'dashboard';
  }
  if (isStartupMaintenanceMode() && !isMaintenancePageAllowed(page)) {
    page = maintenanceFallbackPage();
  }
  if (setupRequired && page !== 'settings') {
    page = 'settings';
  }

  window.BBUI?.utils?.dom?.clearPageFeedback?.();
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));

  const pageEl = document.getElementById(`page-${page}`);
  const navEl  = document.querySelector(`.nav-item[data-page="${page}"]`);
  if (pageEl) pageEl.classList.add('active');
  if (navEl)  navEl.classList.add('active');
  state.currentPage = page;
  if (page === 'dashboard') window.BBUI?.resourceMonitor?.start();
  else window.BBUI?.resourceMonitor?.stop();
  closeMobileNav();

  if (page === 'dashboard') runCoreAction('refreshStatus');
  if (page === 'jobs') {
    runCoreAction('refreshJobs');
    runCoreAction('startJobsPolling');
  } else {
    runCoreAction('stopJobsPolling');
  }
  if (page === 'restore') {
    runCoreAction('restoreInit');
  }
  if (page === 'restore-tests') {
    runCoreAction('refreshRestoreTests');
    runCoreAction('updateRTScheduleBtn');
  } else {
    runCoreAction('stopRTPolling');
  }
  if (page === 'storage')  runCoreAction('refreshStorage');
  if (page === 'berichte') runCoreAction('berichtInit');
  if (page === 'settings') runCoreAction('refreshSettings');
  else runCoreAction('stopSmbMountStatusWatch');
  if (page === 'history')  runCoreAction('refreshHistory');
  if (page === 'hilfe')    runCoreAction('helpInit');
  updateSidebarSystemHealth();
}

function _systemHealthAttentionCount(data) {
  const checks = data?.checks || {};
  const systemFailed = [
    checks.data_root_ok,
    checks.jobs_path_ok,
    checks.secrets_path_ok,
    checks.mount_bin_ok,
    checks.cifs_supported,
    checks.secrets_permissions_ok,
  ].filter((ok) => !ok).length;
  const migrationStatus = String(data?.migration_summary?.status || '').trim();
  const migrationState = String(data?.migration_summary?.state || '').trim();
  const migrationFailed = (migrationStatus === 'failed' || ['Fehlgeschlagen', 'Failed'].includes(migrationState)) ? 1 : 0;
  const registrySummary = data?.migration_registry?.summary && typeof data.migration_registry.summary === 'object'
    ? data.migration_registry.summary
    : {};
  const registryAttention = Number(registrySummary.pending || 0)
    + Number(registrySummary.failed || 0)
    + Number(registrySummary.blocked || 0);
  const jobSummary = data?.job_health?.summary && typeof data.job_health.summary === 'object'
    ? data.job_health.summary
    : {};
  const jobFailed = Number(jobSummary.failed || 0);
  const runtimeRecovery = data?.runtime_recovery && typeof data.runtime_recovery === 'object'
    ? data.runtime_recovery
    : {};
  const runtimeAttention = Number(runtimeRecovery.attention_count || 0);
  const startupAttention = String(data?.startup_state?.mode || '') === 'maintenance' ? 1 : 0;
  return systemFailed + migrationFailed + registryAttention + jobFailed + runtimeAttention + startupAttention;
}

function renderStartupMaintenanceBanner(startupState = {}) {
  const banner = document.getElementById('startup-maintenance-banner');
  if (!banner) return;
  startupStateCache = startupState && typeof startupState === 'object'
    ? startupState
    : { mode: 'normal', severity: 'ok', blocking: false, failed_migrations: [], failures: [] };
  const active = String(startupStateCache.mode || '') === 'maintenance';
  banner.classList.toggle('hidden', !active);
  applyStartupMaintenanceNavigation();
  if (!active) return;
  const failures = Array.isArray(startupStateCache.failed_migrations)
    ? startupStateCache.failed_migrations.filter(Boolean).join(', ')
    : '';
  const failureRows = Array.isArray(startupStateCache.failures) ? startupStateCache.failures : [];
  const primaryFailure = failureRows.find((row) => row && typeof row === 'object') || {};
  const cause = String(primaryFailure.error || '').trim();
  const phase = String(primaryFailure.phase || '').trim();
  const target = document.getElementById('startup-maintenance-failures');
  if (target) {
    const migrationLine = failures
      ? _sidebarTranslation('maintenanceMode.failed', { migrations: failures })
      : _sidebarTranslation('maintenanceMode.action');
    const causeLine = _sidebarTranslation('maintenanceMode.cause', {
      phase: phase || _sidebarTranslation('maintenanceMode.unknownPhase'),
      message: cause || _sidebarTranslation('maintenanceMode.unknownCause'),
    });
    target.textContent = `${migrationLine}\n${causeLine}`;
  }
  if (!isMaintenancePageAllowed(state.currentPage)) {
    navigate(maintenanceFallbackPage());
  }
}

function applyStartupMaintenanceNavigation() {
  const active = isStartupMaintenanceMode();
  document.querySelectorAll('.nav-item[data-page]').forEach((el) => {
    const page = el.getAttribute('data-page');
    const locked = active && !isMaintenancePageAllowed(page);
    el.classList.toggle('maintenance-disabled', locked);
    el.setAttribute('aria-disabled', locked ? 'true' : 'false');
    if (locked) {
      el.title = _sidebarTranslation('maintenanceMode.navigationBlocked');
    } else if (el.title === _sidebarTranslation('maintenanceMode.navigationBlocked')) {
      el.title = '';
    }
  });
}

function _setSidebarSystemHealth(tone, text, title = '') {
  const el = document.getElementById('sidebar-system-health');
  if (!el) return;
  const label = el.querySelector('.sidebar-health-detail');
  el.className = `sidebar-health-indicator ${tone}`;
  el.title = title || text;
  if (label) label.textContent = text;
}

async function fetchSystemHealthData(force = false) {
  const now = Date.now();
  if (!force && systemHealthCache.data && (now - systemHealthCache.ts) <= 5_000) {
    return systemHealthCache.data;
  }
  if (systemHealthCache.promise) return systemHealthCache.promise;
  const request = fetch('/api/system-health', { credentials: 'include' })
    .then(async (res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      renderStartupMaintenanceBanner(data?.startup_state || {});
      systemHealthCache = { ts: Date.now(), data, promise: null };
      return data;
    })
    .catch((error) => {
      systemHealthCache.promise = null;
      throw error;
    });
  systemHealthCache.promise = request;
  return request;
}

function _sidebarTranslation(key, params = {}) {
  return window.BBUI?.components?.i18n?.t?.(key, params) || key;
}

async function updateSidebarSystemHealth(force = false) {
  const el = document.getElementById('sidebar-system-health');
  if (!el || state.currentRole !== 'admin') return;
  try {
    const data = await fetchSystemHealthData(force);
    const count = _systemHealthAttentionCount(data);
    if (count > 0) {
      _setSidebarSystemHealth(
        isStartupMaintenanceMode() ? 'bad' : 'warn',
        _sidebarTranslation('sidebar.healthOpen', { count }),
        _sidebarTranslation('sidebar.healthAttention'),
      );
    } else {
      _setSidebarSystemHealth(
        'ok',
        _sidebarTranslation('sidebar.healthOk'),
        _sidebarTranslation('sidebar.healthOkTitle'),
      );
    }
  } catch {
    _setSidebarSystemHealth(
      'unknown',
      _sidebarTranslation('sidebar.unknown'),
      _sidebarTranslation('sidebar.healthUnavailable'),
    );
  }
}

/**
 * Update administrator setup warnings and navigation gates.
 * @param {object} options Defer the missing-directory warning during first-run setup.
 * @returns {Promise<object|null>} Confirmed status or null if unavailable or not applicable.
 */
async function updateDataDirWarning(options = {}) {
  if (state.currentRole !== 'admin') return null;
  const dashEl = document.getElementById('dashboard-data-dir-warning');
  const dashSetupEl = document.getElementById('dashboard-system-warning');
  const jobsEl = document.getElementById('jobs-data-dir-warning');
  const settingsEl = document.getElementById('settings-setup-warning');
  if (!dashEl && !jobsEl && !dashSetupEl && !settingsEl) return null;
  try {
    const data = await fetchSetupStatus();
    const missing = !Boolean(data?.global_data_dir_set);
    const ready = Boolean(data?.ready);
    const hideMissingDataDirWarnings = Boolean(options?.deferMissingWarning && missing);
    const firstError = data?.validation?.errors?.[0] || null;
    const firstErr = firstError ? apiMessage(firstError, '') : '';
    const firstErrSafe = escHtml(firstErr);
    setupRequired = !ready;
    globalDataDirReady = ready;
    const i18n = window.BBUI?.components?.i18n;
    const html = !ready
      ? (i18n
        ? `${i18n.t(missing ? 'settings.setup.dataDirMissing' : 'settings.setup.configIncomplete')} ${i18n.t('settings.setup.checkPrefix')} <a href="#" data-core-action="goto-settings">${i18n.t('nav.settings')}</a> ${i18n.t('settings.setup.checkSuffix')}${firstErrSafe ? ` ${i18n.t('settings.setup.detail', { message: firstErrSafe })}` : ''}`
        : '')
      : '';
    const dashboardHtml = !ready && i18n
      ? `${i18n.t(missing ? 'dashboard.dataDirMissing' : 'dashboard.configIncomplete')} ${i18n.t('dashboard.checkSettingsPrefix')} <a href="#" data-core-action="goto-settings">${i18n.t('nav.settings')}</a> ${i18n.t('dashboard.checkSettingsSuffix')}${firstErrSafe ? ` ${i18n.t('dashboard.detailHint', { message: firstErrSafe })}` : ''}`
      : html;
    for (const el of [dashEl, jobsEl]) {
      if (!el) continue;
      if (!ready && !hideMissingDataDirWarnings) {
        el.innerHTML = el === dashEl ? dashboardHtml : html;
        el.className = 'status-message warning-state';
      } else {
        el.className = 'status-message hidden';
      }
    }
    applySetupNavLock();
    if (dashSetupEl) {
      if (!ready && !hideMissingDataDirWarnings) {
        dashSetupEl.className = 'status-message warning-state';
        dashSetupEl.textContent = i18n
          ? (missing
            ? i18n.t('dashboard.firstConfigRequired')
            : i18n.t('dashboard.configCheckFailed', {
              message: firstErr || i18n.t('dashboard.checkSettingsFallback'),
            }))
          : '';
      } else {
        dashSetupEl.className = 'status-message hidden';
      }
    }
    if (settingsEl) {
      if (!ready && !hideMissingDataDirWarnings) {
        settingsEl.className = 'status-message warning-state';
        settingsEl.textContent = i18n
          ? (missing
            ? i18n.t('settings.setup.dataDirSetFirst')
            : i18n.t('settings.setup.configError', {
              message: firstErr || i18n.t('settings.setup.checkFallback'),
            }))
          : '';
      } else {
        settingsEl.className = 'status-message hidden';
      }
    }
    applyDataDirActionGates();
    return data;
  } catch {
    // ignore
    return null;
  }
}

function applySetupNavLock() {
  document.querySelectorAll('.nav-item').forEach((el) => {
    const page = el.getAttribute('data-page');
    const locked = setupRequired && page !== 'settings';
    el.classList.toggle('disabled', locked);
  });
  applyStartupMaintenanceNavigation();
}

function applyDataDirActionGates() {
  const disabled = !globalDataDirReady;
  const hint = disabled
    ? (window.BBUI?.components?.i18n?.t?.('settings.setup.actionHint') || '')
    : '';
  for (const id of ['rt-run-btn']) {
    const el = document.getElementById(id);
    if (!el) continue;
    el.disabled = disabled;
    el.title = hint;
  }
  document.querySelectorAll('[data-storage-action="repository-maintenance"]').forEach((el) => {
    el.disabled = disabled;
    el.title = hint;
  });
}

function invalidateSetupStatusCache() {
  setupStatusCache = { ts: 0, data: null };
}

// ── D2: Namespace Registrierung (kompatibel) ───────────────────────────────

window.BBUI = window.BBUI || {};
window.BBUI.core = window.BBUI.core || {};

window.BBUI.core.state = state;
window.BBUI.core.setCurrentRole = (role) => { state.currentRole = String(role || 'viewer').toLowerCase(); };
window.BBUI.core.getCurrentRole = () => state.currentRole;
window.BBUI.core.getAppCheckIntervalDays = () => appCheckIntervalDays;
window.BBUI.core.setAppCheckIntervalDays = (days) => { appCheckIntervalDays = days; };
window.BBUI.core.getSchedulesData = () => schedulesData;
window.BBUI.core.setSchedulesData = (next) => { schedulesData = next; };
window.BBUI.core.isGlobalDataDirReady = () => globalDataDirReady;
window.BBUI.core.isSetupRequired = () => setupRequired;
window.BBUI.core.fetchSetupStatus = fetchSetupStatus;

window.BBUI.core.isStaleDate = isStaleDate;
window.BBUI.core.toggleMobileNav = toggleMobileNav;
window.BBUI.core.closeMobileNav = closeMobileNav;
window.BBUI.core.setAction = setCoreAction;
window.BBUI.core.runAction = runCoreAction;
window.BBUI.core.canBrowseArchives = canBrowseArchives;
window.BBUI.core.navigate = navigate;
window.BBUI.core.getCurrentPage = getCurrentPage;
window.BBUI.core.isStartupMaintenanceMode = isStartupMaintenanceMode;
window.BBUI.core.getStartupState = getStartupState;
window.BBUI.core.isMaintenancePageAllowed = isMaintenancePageAllowed;
window.BBUI.core.updateDataDirWarning = updateDataDirWarning;
window.BBUI.core.applySetupNavLock = applySetupNavLock;
window.BBUI.core.applyDataDirActionGates = applyDataDirActionGates;
window.BBUI.core.invalidateSetupStatusCache = invalidateSetupStatusCache;
window.BBUI.core.fetchSystemHealth = fetchSystemHealthData;
window.BBUI.core.updateSidebarSystemHealth = updateSidebarSystemHealth;
window.BBUI.core.renderStartupMaintenanceBanner = renderStartupMaintenanceBanner;

window.addEventListener('bbui:language-changed', () => {
  renderStartupMaintenanceBanner(startupStateCache);
  updateSidebarSystemHealth(true);
  updateDataDirWarning();
});
