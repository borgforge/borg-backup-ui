// JOB WIZARD
// ══════════════════════════════════════════════════════════════════════════════

window.BBUI = window.BBUI || {};
window.BBUI.wizardState = window.BBUI.wizardState || {
  step: 1,
  mode: 'create',
  existingJobKey: '',
  jobId: '',
  jobIdRequest: 0,
  original: null,
  storages: [],
  selectedStorageKey: '',
  repositories: [],
  selectedRepositoryKey: '',
  loadingPromise: null,
  closeSnapshot: '',
  closeSnapshotTouched: false,
  sourcePaths: [],
  sourceSuggest: [],
  sourceSuggestIndex: -1,
  sourceSuggestTimer: null,
  sourceSuggestController: null,
  sourceSuggestRequest: 0,
  excludePaths: [],
  excludeSuggest: [],
  excludeSuggestIndex: -1,
  excludeSuggestTimer: null,
  excludeSuggestController: null,
  excludeSuggestRequest: 0,
  remoteRepoStatus: null,
  dockerContainers: [],
  vms: [],
  selectedDockerContainers: [],
  dockerOrder: [],
  selectedVms: [],
  unlockedStep: 1,
  originalSchedule: null,
  archivePrefixes: [],
};
const wizardState = window.BBUI.wizardState;

function wizardT(key, params = {}) {
  return window.BBUI?.components?.i18n?.t?.(key, params) || key;
}

/**
 * Resolve wizard-specific validation codes before the generic API message.
 * @param {object|null} payload Error response body.
 * @param {number} [status] HTTP status for the fallback message.
 * @returns {string} User-visible localized or server-provided error.
 */
function wizardApiErrorMessage(payload, status = 0) {
  const data = payload && typeof payload === 'object' ? payload : {};
  if (data.code === 'job_exclusions_invalid') return wizardT('wizard.exclusionInvalid');
  if (data.code === 'job_settings_invalid') return apiErrorMessage(data, status);
  if (data.code === 'job_name_too_long') return wizardT('wizard.validationJobNameLength');
  if (data.code === 'job_id_exists') return wizardT('wizard.jobIdExists');
  if (data.code === 'retention_invalid') return wizardT('wizard.validationRetentionInvalid');
  if (data.code === 'retention_all_zero') return wizardT('wizard.validationRetentionRequired');
  if (data.code === 'retention_within_only') return wizardT('wizard.validationRetentionWithinOnly');
  for (const key of ['details', 'message', 'error']) {
    const value = String(data[key] || '').trim();
    if (value && value !== String(data.code || '').trim()) return value;
  }
  return apiErrorMessage(payload, status);
}

function _wizardModalHelpers() {
  return window.BBUI?.components?.modal || {};
}

/** Capture form and dynamic selections as a comparable JSON string. */
function _wizardCloseSnapshotPayload() {
  const modal = document.getElementById('wizard-modal');
  return JSON.stringify({
    form: _wizardModalHelpers().formSnapshot?.(modal) || '',
    sourcePaths: wizardState.sourcePaths || [],
    excludePaths: wizardState.excludePaths || [],
    excludeFile: wizardState.excludeFile || null,
    dockerSelected: wizardState.selectedDockerContainers || [],
    dockerOrder: wizardState.dockerOrder || [],
    vmSelected: wizardState.selectedVms || [],
    scheduleFrequency: wizardSchedState?.frequency || '',
    scheduleDow: wizardSchedState?.dow ?? '',
  });
}

function _wizardCaptureCloseSnapshot() {
  wizardState.closeSnapshot = _wizardCloseSnapshotPayload();
  wizardState.closeSnapshotTouched = false;
}

function _wizardHasUnsavedChanges() {
  const modal = document.getElementById('wizard-modal');
  if (!modal || modal.classList.contains('hidden')) return false;
  return !!wizardState.closeSnapshot && _wizardCloseSnapshotPayload() !== wizardState.closeSnapshot;
}

function _wizardConfirmDiscard() {
  return _wizardModalHelpers().confirmDiscardIfDirty?.(
    _wizardHasUnsavedChanges(),
    () => closeWizard({ force: true })
  ) !== false;
}

function wizardMarkCloseSnapshotTouched() {
  const modal = document.getElementById('wizard-modal');
  if (modal && !modal.classList.contains('hidden')) wizardState.closeSnapshotTouched = true;
}

function wizardBindCloseDirtyTracking() {
  const modal = document.getElementById('wizard-modal');
  if (!modal || modal.dataset.closeDirtyBound === 'true') return;
  modal.dataset.closeDirtyBound = 'true';
  modal.addEventListener('input', wizardMarkCloseSnapshotTouched);
  modal.addEventListener('change', wizardMarkCloseSnapshotTouched);
}

function _wizardUniqueList(values) {
  const out = [];
  const seen = new Set();
  (Array.isArray(values) ? values : []).forEach((raw) => {
    const val = String(raw || '').trim();
    if (!val || seen.has(val)) return;
    seen.add(val);
    out.push(val);
  });
  return out;
}

function _wizardArchivePrefix(prefix) {
  const clean = String(prefix || '').trim();
  return /^[A-Za-z0-9_.-]+$/.test(clean) ? clean : '';
}

/**
 * Build unique current/historical prefix rows for the archive filter UI.
 * @returns {Array<{prefix: string, filter: string, current: boolean}>}
 */
function wizardArchivePrefixRows() {
  const currentPrefix = _wizardArchivePrefix(document.getElementById('wiz-archive-prefix')?.value || '');
  const prefixes = _wizardUniqueList([
    currentPrefix,
    ...(Array.isArray(wizardState.archivePrefixes) ? wizardState.archivePrefixes : []),
  ]);
  return prefixes
    .filter(Boolean)
    .map((prefix) => ({
      prefix,
      filter: `${prefix}-*`,
      current: !!currentPrefix && prefix === currentPrefix,
    }));
}

function wizardRenderArchivePrefixSummary() {
  const el = document.getElementById('wiz-archive-prefix-summary');
  if (!el) return;
  const rows = wizardArchivePrefixRows();
  if (!rows.length) {
    el.hidden = true;
    el.innerHTML = '';
    return;
  }
  el.hidden = false;
  const current = rows.find((row) => row.current) || rows[0];
  el.innerHTML = `<span>${escHtml(wizardT('wizard.archivePatternCurrentLabel'))}</span><code class="wizard-archive-prefix-chip is-current">${escHtml(current.filter)}</code>${wizardArchivePrefixPopover(rows)}`;
}

function wizardArchivePrefixPopover(rows) {
  const cleanRows = (Array.isArray(rows) ? rows : []).filter((row) => String(row?.filter || '').trim());
  if (cleanRows.length <= 1) return '';
  const groups = [true, false].map((current) => {
    const group = cleanRows.filter((row) => !!row.current === current);
    if (!group.length) return '';
    return `<span><em>${escHtml(wizardT(current ? 'wizard.archiveFilterCurrentBadge' : 'wizard.archiveFilterPreviousBadge'))}</em>${group.map((row) => `<code>${escHtml(row.filter)}</code>`).join('')}</span>`;
  }).join('');
  return `<span class="archive-pattern-popover">
    <button type="button" class="archive-pattern-popover-button" aria-haspopup="true" aria-label="${escHtml(wizardT('wizard.archivePatternHistoryButton'))}">i</button>
    <span class="archive-pattern-popover-panel" role="tooltip">
      <strong>${escHtml(wizardT('wizard.archivePatternHistoryTitle'))}</strong>
      ${groups}
    </span>
  </span>`;
}

async function wizardLoadRuntimeInventory() {
  try {
    const res = await fetch('/api/wizard/runtime-inventory');
    if (!res.ok) return;
    const data = await res.json();
    wizardState.dockerContainers = Array.isArray(data?.docker_containers) ? data.docker_containers : [];
    wizardState.vms = Array.isArray(data?.vms) ? data.vms : [];
  } catch (_) {
    wizardState.dockerContainers = [];
    wizardState.vms = [];
  } finally {
    wizardRenderRuntimeControls();
  }
}

function _wizardRuntimeMode(kind) {
  const enabled = document.getElementById(kind === 'docker' ? 'wiz-use-docker' : 'wiz-use-vm')?.checked;
  if (!enabled) return 'none';
  return document.getElementById(kind === 'docker' ? 'wiz-docker-mode' : 'wiz-vm-mode')?.value || 'all';
}

function _wizardSetRuntimeControl(kind, control = {}) {
  const enabledEl = document.getElementById(kind === 'docker' ? 'wiz-use-docker' : 'wiz-use-vm');
  const modeEl = document.getElementById(kind === 'docker' ? 'wiz-docker-mode' : 'wiz-vm-mode');
  const allowedModes = kind === 'docker' ? ['all', 'selected', 'except_selected', 'none'] : ['all', 'selected', 'none'];
  const mode = allowedModes.includes(String(control?.mode || '').toLowerCase())
    ? String(control.mode).toLowerCase()
    : 'none';
  if (enabledEl) enabledEl.checked = mode !== 'none';
  if (modeEl) modeEl.value = mode !== 'none' ? mode : 'all';
  if (kind === 'docker') {
    wizardState.selectedDockerContainers = _wizardUniqueList(control?.selected || []);
    wizardState.dockerOrder = mode !== 'none' ? _wizardUniqueList(control?.order || []) : [];
    const ack = document.getElementById('wiz-ack-appdata-risk');
    if (ack) ack.checked = !!control?.ack_appdata_risk;
  } else {
    wizardState.selectedVms = _wizardUniqueList(control?.selected || []);
    const ack = document.getElementById('wiz-ack-domains-risk');
    if (ack) ack.checked = !!control?.ack_domains_risk;
    const force = document.getElementById('wiz-vm-force-stop');
    if (force) force.checked = control?.force_stop === true;
  }
  wizardRenderRuntimeControls();
}

function wizardRenderRuntimeControls() {
  const dockerEnabled = !!document.getElementById('wiz-use-docker')?.checked;
  const vmEnabled = !!document.getElementById('wiz-use-vm')?.checked;
  _wizardPruneMissingDockerSelections();
  document.getElementById('wstep-dot-4')?.classList.toggle('wizard-step-skipped', !dockerEnabled);
  document.getElementById('wstep-dot-5')?.classList.toggle('wizard-step-skipped', !vmEnabled);
  _wizardRenderRuntimeSelection('docker');
  _wizardRenderRuntimeSelection('vm');
  _wizardUpdateRuntimeCount('docker');
  _wizardUpdateRuntimeCount('vm');
  _wizardRenderDockerOrder();
  wizardUpdateRuntimeRiskWarnings();
}

/**
 * Return the containers of the Docker scope in their start order.
 * A saved order comes first and further scope containers follow in the default
 * order: backup.start.priority label (1-3), then name. Without a container
 * inventory, "all" and "except selected" keep the saved order.
 * @returns {string[]} Container names, first started first.
 */
function _wizardDockerOrderNames() {
  const mode = _wizardRuntimeMode('docker');
  const rows = Array.isArray(wizardState.dockerContainers) ? wizardState.dockerContainers : [];
  const priority = new Map(rows.map(row => [String(row?.name || '').trim(), Number(row?.priority) || 3]));
  const inventory = [...priority.keys()].filter(Boolean)
    .sort((a, b) => priority.get(a) - priority.get(b) || a.localeCompare(b));
  const excluded = new Set(wizardState.selectedDockerContainers || []);
  let scope = mode === 'selected'
    ? _wizardUniqueList(wizardState.selectedDockerContainers)
      .sort((a, b) => (priority.get(a) || 3) - (priority.get(b) || 3) || a.localeCompare(b))
    : inventory.filter(name => mode !== 'except_selected' || !excluded.has(name));
  if (mode !== 'selected' && !inventory.length) scope = _wizardUniqueList(wizardState.dockerOrder);
  const inScope = new Set(scope);
  return _wizardUniqueList([...(wizardState.dockerOrder || []).filter(name => inScope.has(name)), ...scope]);
}

function _wizardRenderDockerOrder() {
  const list = document.getElementById('wiz-docker-order-list');
  if (!list) return;
  const custom = (wizardState.dockerOrder || []).length > 0;
  const state = document.getElementById('wiz-docker-order-state');
  if (state) state.textContent = wizardT(custom ? 'wizard.dockerOrderCustom' : 'wizard.dockerOrderDefault');
  document.getElementById('wiz-docker-order-reset')?.classList.toggle('hidden', !custom);
  const names = _wizardDockerOrderNames();
  if (!names.length) {
    list.innerHTML = `<div class="wizard-runtime-empty">${escHtml(wizardT('wizard.dockerOrderEmpty'))}</div>`;
    return;
  }
  list.innerHTML = names.map((name, index) => `<div class="wizard-order-row" role="listitem" draggable="true" data-docker-order-index="${index}">
      <span class="wizard-order-handle" aria-hidden="true">⠿</span>
      <span class="wizard-order-position">${index + 1}</span>
      <span class="wizard-runtime-name">${escHtml(name)}</span>
      <span class="wizard-order-actions">
        <button type="button" class="btn btn-secondary btn-sm" data-docker-order-move="-1" data-docker-order-index="${index}" aria-label="${escHtml(wizardT('wizard.dockerOrderUp', {name}))}"${index === 0 ? ' disabled' : ''}>↑</button>
        <button type="button" class="btn btn-secondary btn-sm" data-docker-order-move="1" data-docker-order-index="${index}" aria-label="${escHtml(wizardT('wizard.dockerOrderDown', {name}))}"${index === names.length - 1 ? ' disabled' : ''}>↓</button>
      </span>
    </div>`).join('');
}

/**
 * Move one container in the start order and keep keyboard focus on it.
 * @param {number} from Current position.
 * @param {number} to Target position.
 */
function wizardMoveDockerOrder(from, to) {
  const names = _wizardDockerOrderNames();
  if (from === to || from < 0 || to < 0 || from >= names.length || to >= names.length) return;
  const [name] = names.splice(from, 1);
  names.splice(to, 0, name);
  wizardState.dockerOrder = names;
  _wizardRenderDockerOrder();
  wizardMarkCloseSnapshotTouched();
  const list = document.getElementById('wiz-docker-order-list');
  const direction = to < from ? -1 : 1;
  const button = list?.querySelector(`[data-docker-order-index="${to}"][data-docker-order-move="${direction}"]`);
  (button && !button.disabled ? button : list?.querySelector(`[data-docker-order-index="${to}"][data-docker-order-move="${-direction}"]`))?.focus();
}

function _wizardBindDockerOrder() {
  const list = document.getElementById('wiz-docker-order-list');
  if (!list || list.dataset.orderBound === '1') return;
  list.dataset.orderBound = '1';
  document.getElementById('wiz-docker-order-reset')?.addEventListener('click', () => {
    wizardState.dockerOrder = [];
    _wizardRenderDockerOrder();
    wizardMarkCloseSnapshotTouched();
    list.querySelector('button:not([disabled])')?.focus();
  });
  let dragged = null;
  list.addEventListener('click', (event) => {
    const button = event.target.closest('[data-docker-order-move]');
    if (!button) return;
    const index = Number(button.dataset.dockerOrderIndex);
    wizardMoveDockerOrder(index, index + Number(button.dataset.dockerOrderMove));
  });
  list.addEventListener('dragstart', (event) => {
    const row = event.target.closest('.wizard-order-row');
    if (!row) return;
    dragged = Number(row.dataset.dockerOrderIndex);
    row.classList.add('is-dragging');
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', String(dragged));
  });
  list.addEventListener('dragover', (event) => {
    if (dragged !== null && event.target.closest('.wizard-order-row')) event.preventDefault();
  });
  list.addEventListener('drop', (event) => {
    const row = event.target.closest('.wizard-order-row');
    if (!row || dragged === null) return;
    event.preventDefault();
    const from = dragged;
    dragged = null;
    wizardMoveDockerOrder(from, Number(row.dataset.dockerOrderIndex));
  });
  list.addEventListener('dragend', () => {
    dragged = null;
    list.querySelectorAll('.wizard-order-row.is-dragging').forEach(row => row.classList.remove('is-dragging'));
  });
}

function _wizardPruneMissingDockerSelections() {
  const rows = Array.isArray(wizardState.dockerContainers) ? wizardState.dockerContainers : [];
  if (!rows.length) return;
  const available = new Set(rows.map(row => String(row?.name || '').trim()).filter(Boolean));
  wizardState.selectedDockerContainers = _wizardUniqueList(wizardState.selectedDockerContainers)
    .filter(name => available.has(name));
}

function _wizardRenderRuntimeSelection(kind) {
  const mode = _wizardRuntimeMode(kind);
  const target = document.getElementById(kind === 'docker' ? 'wiz-docker-selection' : 'wiz-vm-selection');
  if (!target) return;
  const selectable = mode === 'selected' || mode === 'except_selected';
  target.classList.toggle('hidden', !selectable);
  if (!selectable) return;
  const rows = kind === 'docker' ? wizardState.dockerContainers : wizardState.vms;
  const selected = new Set(kind === 'docker' ? wizardState.selectedDockerContainers : wizardState.selectedVms);
  const emptyText = wizardT(kind === 'docker' ? 'wizard.noDockerContainers' : 'wizard.noVms');
  if (!Array.isArray(rows) || rows.length === 0) {
    target.innerHTML = `<div class="wizard-runtime-empty">${escHtml(emptyText)}</div>`;
    return;
  }
  target.innerHTML = rows.map((row) => {
    const name = String(row?.name || '').trim();
    if (!name) return '';
    const state = String(row?.state || row?.status || '').trim();
    const stateClass = _wizardRuntimeStateClass(state);
    const checked = selected.has(name) ? ' checked' : '';
    const selectedClass = selected.has(name) ? ' is-selected' : '';
    return `<label class="wizard-runtime-row${selectedClass}">
      <input type="checkbox" data-runtime-kind="${kind}" value="${escHtml(name)}"${checked}>
      <span class="wizard-runtime-name">${escHtml(name)}</span>
      <span class="wizard-runtime-state ${stateClass}">${escHtml(state || '—')}</span>
    </label>`;
  }).join('');
  target.querySelectorAll('input[type="checkbox"]').forEach((input) => {
    input.addEventListener('change', () => {
      const list = kind === 'docker' ? wizardState.selectedDockerContainers : wizardState.selectedVms;
      const next = new Set(list);
      const name = String(input.value || '').trim();
      if (input.checked) next.add(name);
      else next.delete(name);
      if (kind === 'docker') wizardState.selectedDockerContainers = Array.from(next);
      else wizardState.selectedVms = Array.from(next);
      input.closest('.wizard-runtime-row')?.classList.toggle('is-selected', input.checked);
      _wizardUpdateRuntimeCount(kind);
      if (kind === 'docker') _wizardRenderDockerOrder();
    });
  });
}

function _wizardUpdateRuntimeCount(kind) {
  const target = document.getElementById(kind === 'docker' ? 'wiz-docker-count' : 'wiz-vm-count');
  if (!target) return;
  const mode = _wizardRuntimeMode(kind);
  const rows = kind === 'docker' ? wizardState.dockerContainers : wizardState.vms;
  const selected = kind === 'docker' ? wizardState.selectedDockerContainers : wizardState.selectedVms;
  const total = Array.isArray(rows) ? rows.length : 0;
  if (mode === 'selected') {
    target.textContent = wizardT('wizard.runtimeSelectionCount', { selected: selected.length, total });
  } else if (mode === 'except_selected') {
    target.textContent = wizardT('wizard.runtimeExclusionCount', { selected: selected.length, total });
  } else if (mode === 'all') {
    target.textContent = wizardT('wizard.runtimeAllCount', { total });
  } else {
    target.textContent = '';
  }
}

function _wizardRuntimeStateClass(state) {
  const normalized = String(state || '').trim().toLowerCase();
  if (['running', 'active'].includes(normalized)) return 'is-running';
  if (['paused', 'pmsuspended', 'blocked'].includes(normalized)) return 'is-warning';
  if (['exited', 'created', 'shut off', 'shutoff', 'inactive'].includes(normalized)) return 'is-stopped';
  return 'is-unknown';
}

function _wizardHasSourcePathComponent(name) {
  const wanted = String(name || '').trim().toLowerCase();
  if (!wanted) return false;
  return (wizardState.sourcePaths || []).some((raw) => String(raw || '')
    .split('/')
    .map((part) => part.trim().toLowerCase())
    .includes(wanted));
}

function _wizardAppdataRiskRequired() {
  return _wizardHasSourcePathComponent('appdata') && _wizardRuntimeMode('docker') !== 'all';
}

function _wizardDomainsRiskRequired() {
  return _wizardHasSourcePathComponent('domains') && _wizardRuntimeMode('vm') !== 'all';
}

function _wizardRiskAcknowledged(kind) {
  const ids = kind === 'docker'
    ? ['wiz-ack-appdata-risk', 'wiz-final-ack-appdata-risk']
    : ['wiz-ack-domains-risk', 'wiz-final-ack-domains-risk'];
  return ids.some((id) => !!document.getElementById(id)?.checked);
}

function _wizardSyncRiskAcknowledgement(kind, checked) {
  const ids = kind === 'docker'
    ? ['wiz-ack-appdata-risk', 'wiz-final-ack-appdata-risk']
    : ['wiz-ack-domains-risk', 'wiz-final-ack-domains-risk'];
  ids.forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.checked = !!checked;
  });
}

function wizardUpdateFinalRiskAcknowledgements() {
  const appdataRisk = _wizardAppdataRiskRequired() && !_wizardRiskAcknowledged('docker');
  const domainsRisk = _wizardDomainsRiskRequired() && !_wizardRiskAcknowledged('vm');
  const pending = appdataRisk || domainsRisk;
  document.getElementById('wiz-final-appdata-risk')?.classList.toggle('hidden', !appdataRisk);
  document.getElementById('wiz-final-domains-risk')?.classList.toggle('hidden', !domainsRisk);
  document.getElementById('wiz-final-risk-list')?.classList.toggle('hidden', !pending);
  const saveBtn = document.getElementById('wizard-save-btn');
  if (saveBtn && Number(wizardState.step || 0) === 10) saveBtn.disabled = pending;
}

function wizardUpdateRuntimeRiskWarnings() {
  const appdataRisk = _wizardAppdataRiskRequired();
  const domainsRisk = _wizardDomainsRiskRequired();
  document.getElementById('wiz-appdata-risk')?.classList.toggle('hidden', !appdataRisk);
  document.getElementById('wiz-domains-risk')?.classList.toggle('hidden', !domainsRisk);
  if (!appdataRisk) document.getElementById('wiz-appdata-risk')?.classList.remove('wizard-runtime-attention');
  if (!domainsRisk) document.getElementById('wiz-domains-risk')?.classList.remove('wizard-runtime-attention');
  wizardUpdateFinalRiskAcknowledgements();
}

function wizardBindRuntimeControls() {
  [
    'wiz-use-docker',
    'wiz-use-vm',
    'wiz-docker-mode',
    'wiz-vm-mode',
    'wiz-vm-force-stop',
    'wiz-ack-appdata-risk',
    'wiz-ack-domains-risk',
    'wiz-final-ack-appdata-risk',
    'wiz-final-ack-domains-risk',
  ].forEach((id) => {
    const el = document.getElementById(id);
    if (!el || el.dataset.runtimeBound === '1') return;
    el.dataset.runtimeBound = '1';
    el.addEventListener('change', () => {
      el.closest('.status-message')?.classList.remove('wizard-runtime-attention');
      if (id === 'wiz-ack-appdata-risk' || id === 'wiz-final-ack-appdata-risk') {
        _wizardSyncRiskAcknowledgement('docker', el.checked);
      } else if (id === 'wiz-ack-domains-risk' || id === 'wiz-final-ack-domains-risk') {
        _wizardSyncRiskAcknowledgement('vm', el.checked);
      }
      wizardRenderRuntimeControls();
    });
  });
  _wizardBindDockerOrder();
}

async function wizardLoadRepositories() {
  try {
    const res = await fetch('/api/repositories');
    if (!res.ok) return;
    const data = await res.json();
    wizardState.repositories = Array.isArray(data?.repositories) ? data.repositories : [];
  } catch (_) {
    wizardState.repositories = [];
  }
  wizardSetRepositoryOptions();
}

async function wizardLoadStorageTargets() {
  try {
    const res = await fetch('/api/storage');
    if (!res.ok) return;
    const data = await res.json();
    wizardState.storages = Array.isArray(data?.storages) ? data.storages : [];
  } catch (_) {
    wizardState.storages = [];
  }
  wizardSetStorageOptions();
}

function wizardStorageLabel(storage) {
  const name = String(storage?.display_name || storage?.storage_key || '').trim();
  const path = String(storage?.base_path || storage?.mount_path || storage?.endpoint || '').trim();
  return [name, path].filter(Boolean).join(' — ');
}

function wizardSetStorageOptions() {
  const sel = document.getElementById('wiz-storage-key');
  if (!sel) return;
  const location = String(document.getElementById('wiz-location')?.value || 'local').trim().toLowerCase();
  const rows = (Array.isArray(wizardState.storages) ? wizardState.storages : [])
    .filter((storage) => String(storage?.location || storage?.storage_type || '').trim().toLowerCase() === location);
  sel.innerHTML = rows.length
    ? rows.map((storage) => `<option value="${escHtml(storage.storage_key || '')}">${escHtml(wizardStorageLabel(storage))}</option>`).join('')
    : `<option value="">${wizardT('wizard.noStorageTargetsForLocation')}</option>`;
  const wanted = wizardState.selectedStorageKey || '';
  const found = rows.find((storage) => String(storage.storage_key || '') === wanted);
  sel.value = found ? wanted : (rows[0]?.storage_key || '');
  wizardState.selectedStorageKey = sel.value;
  wizardSetRepositoryOptions();
}

function wizardSelectedStorage() {
  const key = String(document.getElementById('wiz-storage-key')?.value || wizardState.selectedStorageKey || '').trim();
  wizardState.selectedStorageKey = key;
  return (Array.isArray(wizardState.storages) ? wizardState.storages : [])
    .find((storage) => String(storage.storage_key || '') === key) || null;
}

function wizardUpdateStorageTargetHint(storage = null) {
  const hint = document.getElementById('wiz-storage-target-hint');
  if (!hint) return;
  hint.textContent = storage ? '' : wizardT('wizard.noStorageTargetSelectedHint');
  hint.hidden = !!storage;
  hint.classList.toggle('warning-state', !storage);
}

function wizardStorageTargetChanged() {
  wizardState.selectedStorageKey = String(document.getElementById('wiz-storage-key')?.value || '').trim();
  wizardState.selectedRepositoryKey = '';
  const storage = wizardSelectedStorage();
  wizardUpdateStorageTargetHint(storage);
  wizardSetRepositoryOptions();
  wizardClearError(2);
}

function wizardRepositoryPath(repo) {
  return String(repo?.path_raw || '').trim();
}

function wizardRepositoryLabel(repo) {
  const name = String(repo?.display_name || repo?.repository_name || repo?.repository_key || '').trim();
  const path = wizardRepositoryPath(repo);
  return path ? `${name} (${path})` : name;
}

function wizardRepositoryMatchesSelection(repo, location) {
  if (String(repo?.location || '').trim().toLowerCase() !== location) return false;
  const storageKey = String(document.getElementById('wiz-storage-key')?.value || wizardState.selectedStorageKey || '').trim();
  return !!storageKey && String(repo?.storage_key || '').trim() === storageKey;
}

function wizardSetRepositoryOptions() {
  const sel = document.getElementById('wiz-repository-key');
  if (!sel) return;
  const location = String(document.getElementById('wiz-location')?.value || 'local').trim().toLowerCase();
  const rows = (Array.isArray(wizardState.repositories) ? wizardState.repositories : [])
    .filter((repo) => wizardRepositoryMatchesSelection(repo, location));
  sel.innerHTML = rows.length
    ? rows.map((repo) => `<option value="${escHtml(repo.repository_key || '')}">${escHtml(wizardRepositoryLabel(repo))}</option>`).join('')
    : `<option value="">${wizardT('wizard.noRepositoriesForLocation')}</option>`;
  const wanted = wizardState.selectedRepositoryKey || '';
  const found = rows.find((repo) => String(repo.repository_key || '') === wanted);
  sel.value = found ? wanted : (rows[0]?.repository_key || '');
  wizardState.selectedRepositoryKey = sel.value;
  wizardApplySelectedRepository();
}

function wizardSelectedRepository() {
  const key = String(document.getElementById('wiz-repository-key')?.value || wizardState.selectedRepositoryKey || '').trim();
  wizardState.selectedRepositoryKey = key;
  return (Array.isArray(wizardState.repositories) ? wizardState.repositories : [])
    .find((repo) => String(repo.repository_key || '') === key) || null;
}

function wizardApplySelectedRepository() {
  const repo = wizardSelectedRepository();
  const hintEl = document.getElementById('wiz-repository-hint');
  if (hintEl) {
    if (repo) {
      hintEl.textContent = '';
      hintEl.hidden = true;
      hintEl.classList.remove('status-message', 'warning-state');
      hintEl.classList.add('form-hint');
    } else {
      hintEl.hidden = false;
      hintEl.textContent = wizardT('wizard.noRepositorySelectedHint');
      hintEl.classList.remove('form-hint');
      hintEl.classList.add('status-message', 'warning-state');
    }
  }
}

function _setWizardFormDisabled(disabled) {
  const modal = document.getElementById('wizard-modal');
  if (!modal) return;
  modal.querySelectorAll('input, textarea, select, button').forEach((el) => {
    const id = el.id || '';
    // keep close button usable while loading fails/finishes
    if (id === 'wizard-close-btn') return;
    el.disabled = !!disabled;
  });
}

async function wizardLoadNewJobId(request) {
  try {
    const res = await fetch('/api/wizard/new-job-id', {cache: 'no-store'});
    const data = await res.json();
    if (request !== wizardState.jobIdRequest) return;
    if (!res.ok) throw new Error(wizardApiErrorMessage(data, res.status));
    if (typeof data?.job_id !== 'string' || !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(data.job_id)) {
      throw new Error(wizardT('wizard.jobIdInvalid'));
    }
    wizardState.jobId = data.job_id;
    document.getElementById('wiz-job-id').value = data.job_id;
  } catch (err) {
    if (request !== wizardState.jobIdRequest) return;
    _wizardShowError(1, wizardT('wizard.jobIdLoadFailed', {message: err.message}));
  } finally {
    if (request === wizardState.jobIdRequest) {
      _wizardUpdateStepNavigation();
      if (!wizardState.closeSnapshotTouched) _wizardCaptureCloseSnapshot();
    }
  }
}

function openWizard(existingJobKey = '') {
  // The New Job button also calls this function directly as an event handler.
  existingJobKey = typeof existingJobKey === 'string' ? existingJobKey : '';
  wizardBindCloseDirtyTracking();
  wizardBindRuntimeControls();
  _setWizardFormDisabled(false);
  wizardState.mode = 'create';
  wizardState.existingJobKey = existingJobKey;
  wizardState.jobId = existingJobKey;
  const request = ++wizardState.jobIdRequest;
  document.getElementById('wiz-job-id-group').hidden = false;
  document.getElementById('wiz-job-id-group').classList.remove('hidden');
  document.getElementById('wiz-job-id').value = existingJobKey;
  wizardState.original = null;
  wizardState.step = 1;
  wizardState.unlockedStep = 1;
  wizardState.originalSchedule = null;
  wizardState.archivePrefixes = [];
  const title = document.getElementById('wizard-modal-title');
  if (title) title.textContent = wizardT('wizard.newTitle');
  document.getElementById('wiz-job-name').value = '';
  wizardState.hooksLoaded = false;
  wizardState.databasesLoaded = false;
  document.getElementById('wiz-pre-script').value = '';
  document.getElementById('wiz-post-script').value = '';
  document.getElementById('wiz-post-when').value = 'success';
  document.getElementById('wiz-archive-prefix').value = '';
  document.getElementById('wiz-icon').value = '';
  document.getElementById('wiz-icon-color').value = '';
  document.getElementById('wiz-description').value = '';
  document.getElementById('wiz-location').value = 'local';
  wizardState.selectedStorageKey = '';
  wizardState.selectedRepositoryKey = '';
  wizardState.remoteRepoStatus = null;
  wizardState.selectedDockerContainers = [];
  wizardState.dockerOrder = [];
  wizardState.selectedVms = [];
  document.getElementById('wiz-use-docker').checked = false;
  document.getElementById('wiz-use-vm').checked = false;
  document.getElementById('wiz-docker-mode').value = 'all';
  document.getElementById('wiz-vm-mode').value = 'all';
  document.getElementById('wiz-vm-force-stop').checked = false;
  _wizardSyncRiskAcknowledgement('docker', false);
  _wizardSyncRiskAcknowledgement('vm', false);
  // Ensure feature toggles are visible even if stale DOM/CSS state hid them before.
  const dockerGroup = document.getElementById('wiz-use-docker')?.closest('.form-group');
  const vmGroup = document.getElementById('wiz-use-vm')?.closest('.form-group');
  if (dockerGroup) dockerGroup.style.display = '';
  if (vmGroup) vmGroup.style.display = '';
  document.getElementById('wiz-source-paths').value = '';
  document.getElementById('wiz-source-path-input').value = '';
  wizardCancelSourceSuggestRequest();
  wizardState.sourcePaths = [];
  wizardShowSourceTab('folders');
  wizardState.sourceSuggest = [];
  wizardState.sourceSuggestIndex = -1;
  wizardRenderSourcePaths();
  document.getElementById('wiz-exclude-paths').value = '';
  document.getElementById('wiz-exclude-path-input').value = '';
  wizardCancelExcludeSuggestRequest();
  wizardState.excludePaths = [];
  wizardState.excludeSuggest = [];
  wizardState.excludeSuggestIndex = -1;
  wizardRenderExcludePaths();
  document.getElementById('wiz-compression').value = 'lz4';
  wizardSetUploadLimit(null);
  document.getElementById('wiz-file-activity').checked = false;
  wizardState.excludeFile = null;
  wizardState.excludeFileError = false;
  document.getElementById('wiz-exclude-markers').value = '';
  document.getElementById('wiz-exclude-file').value = '';
  wizardRenderExclusions();
  document.getElementById('wiz-keep-hourly').value = '0';
  document.getElementById('wiz-keep-last').value = '3';
  document.getElementById('wiz-keep-within-count').value = '0';
  document.getElementById('wiz-keep-within-unit').value = 'd';
  wizardUpdateRetentionMode('tiered');
  document.getElementById('wiz-keep-daily').value = '7';
  document.getElementById('wiz-keep-weekly').value = '4';
  document.getElementById('wiz-keep-monthly').value = '6';
  document.getElementById('wiz-keep-yearly').value = '3';
  wizardUpdateRetentionManualLink();
  document.getElementById('wizard-preview-wrap').classList.add('hidden');
  document.getElementById('wizard-preview-loading').classList.add('hidden');
  // Reset schedule step
  document.getElementById('wiz-sched-enabled').checked = false;
  document.getElementById('wiz-sched-hour').value = 3;
  document.getElementById('wiz-sched-minute').value = 0;
  document.getElementById('wiz-sched-dom').value = 1;
  document.getElementById('wiz-sched-cron-custom').value = '0 3 * * *';
  wizardSchedState.frequency = 'daily';
  wizardSchedState.dow = 1;
  _wizardScheduleApplyUI('daily');
  wizardSchedulePreview();
  wizardUpdateIconPreview();
  wizardRenderArchivePrefixSummary();
  wizardState.loadingPromise = Promise.all([
    existingJobKey ? Promise.resolve() : wizardLoadNewJobId(request),
    wizardLoadStorageTargets(),
    wizardLoadRepositories(),
    wizardLoadRuntimeInventory(),
    wizardLoadScripts(request),
    wizardLoadDatabases(request),
  ]).finally(() => {
    if (request !== wizardState.jobIdRequest) return;
    wizardAutoFill();
    if (!wizardState.closeSnapshotTouched) _wizardCaptureCloseSnapshot();
  });
  [1,2,3,4,5,6,7,8,9,10].forEach(n => wizardClearError(n));
  wizardRenderRuntimeControls();
  _renderWizardStep(1);
  document.getElementById('wizard-modal').classList.remove('hidden');
  document.body.classList.add('wizard-modal-open');
  _wizardCaptureCloseSnapshot();
}

function _wizardFillFromJob(job) {
  wizardState.remoteRepoStatus = null;
  wizardState.archivePrefixes = _wizardUniqueList(Array.isArray(job.archive_prefixes) ? job.archive_prefixes : []);
  document.getElementById('wiz-job-name').value = job.job_name || '';
  document.getElementById('wiz-archive-prefix').value = job.archive_prefix || '';
  document.getElementById('wiz-job-id-group').hidden = false;
  document.getElementById('wiz-job-id-group').classList.remove('hidden');
  wizardState.jobId = job.job_id || '';
  document.getElementById('wiz-job-id').value = wizardState.jobId;
  document.getElementById('wiz-icon').value = (job.icon || '').toLowerCase();
  const colorSelect = document.getElementById('wiz-icon-color');
  colorSelect.querySelectorAll('option[data-saved-theme]').forEach((option) => option.remove());
  const savedColor = (job.icon_color || '').toLowerCase();
  if (['theme-blue', 'theme-orange', 'theme-purple', 'theme-green'].includes(savedColor)) {
    const option = document.createElement('option');
    option.value = savedColor;
    option.textContent = wizardT('wizard.savedThemeColor');
    option.dataset.savedTheme = 'true';
    colorSelect.appendChild(option);
  }
  colorSelect.value = savedColor;
  document.getElementById('wiz-description').value = job.description || '';
  document.getElementById('wiz-location').value = job.location || 'local';
  _wizardSetRuntimeControl('docker', job.docker_control || { mode: job.use_docker ? 'all' : 'none' });
  _wizardSetRuntimeControl('vm', job.vm_control || { mode: job.use_vm ? 'all' : 'none' });
  const parsedPaths = Array.isArray(job.source_paths)
    ? job.source_paths.map((path) => String(path || '').trim()).filter(Boolean)
    : [];
  document.getElementById('wiz-source-paths').value = parsedPaths.join('\n');
  wizardState.sourcePaths = parsedPaths;
  wizardRenderSourcePaths();
  wizardState.excludePaths = _wizardUniqueList(job.exclude_paths || []);
  wizardRenderExcludePaths();
  wizardState.selectedRepositoryKey = String(job.repository_key || '').trim();
  const selectedRepo = (wizardState.repositories || []).find((repo) => String(repo.repository_key || '') === wizardState.selectedRepositoryKey);
  wizardState.selectedStorageKey = String(selectedRepo?.storage_key || job.storage_key || '').trim();
  wizardApplyHooks(job.hooks || {});
  wizardApplyDatabases(job.database_profile_ids || []);
  document.getElementById('wiz-compression').value = job.compression || 'lz4';
  wizardSetUploadLimit(job.upload_limit);
  document.getElementById('wiz-file-activity').checked = !!job.file_activity;
  wizardState.excludeFile = job.exclude_from || null;
  wizardState.excludeFileError = !!job.exclude_from_error;
  document.getElementById('wiz-exclude-markers').value = (job.exclude_if_present || []).join('\n');
  wizardRenderExclusions();
  if (wizardState.excludeFileError) _wizardShowError(3, wizardT('wizard.exclusionInvalid'));
  document.getElementById('wiz-keep-hourly').value = job.keep_hourly || '0';
  document.getElementById('wiz-keep-last').value = Number(job.keep_last) > 0 ? job.keep_last : '3';
  const within = String(job.keep_within || '').match(/^([1-9][0-9]*)([Hdwmy])$/);
  document.getElementById('wiz-keep-within-count').value = within?.[1] || '0';
  document.getElementById('wiz-keep-within-unit').value = within?.[2] || 'd';
  wizardUpdateRetentionMode(job.retention_mode || 'tiered');
  document.getElementById('wiz-keep-daily').value = job.keep_daily ?? '7';
  document.getElementById('wiz-keep-weekly').value = job.keep_weekly ?? '4';
  document.getElementById('wiz-keep-monthly').value = job.keep_monthly ?? '6';
  document.getElementById('wiz-keep-yearly').value = job.keep_yearly ?? '3';
  _wizardApplySchedule(job.schedule);
  wizardUpdateIconPreview();
  wizardRenderArchivePrefixSummary();
  wizardAutoFill();
  if (job.repository_assignment_error) {
    _wizardShowError(2, wizardT('wizard.repositoryAssignmentRepair', {
      job: job.job_name || job.job_key || '',
      message: job.repository_assignment_error,
    }));
  }
}

async function openWizardForJob(jobKey, mode = 'edit') {
  openWizard(jobKey);
  const request = wizardState.jobIdRequest;
  wizardState.mode = mode;
  wizardState.existingJobKey = jobKey;
  const title = document.getElementById('wizard-modal-title');
  if (title) title.textContent = wizardT('wizard.editTitle');
  _setWizardFormDisabled(true);
  try {
    await wizardState.loadingPromise;
    if (request !== wizardState.jobIdRequest) return;
    const res = await fetch(`/api/wizard/job?job_key=${encodeURIComponent(jobKey)}`);
    const data = await res.json();
    if (request !== wizardState.jobIdRequest) return;
    if (!res.ok) throw new Error(wizardApiErrorMessage(data, res.status));
    const job = data.job || {};
    _wizardFillFromJob(job);
    wizardState.original = {
      archive_prefix: job.archive_prefix || '',
      location: job.location || 'local',
      repository_key: String(job.repository_key || '').trim(),
      use_docker: !!job.use_docker,
      use_vm: !!job.use_vm,
      docker_control: job.docker_control || { mode: job.use_docker ? 'all' : 'none', selected: [] },
      vm_control: job.vm_control || { mode: job.use_vm ? 'all' : 'none', selected: [] },
    };
    wizardState.originalSchedule = job.schedule && typeof job.schedule === 'object'
      ? { cron: String(job.schedule.cron || '').trim(), enabled: !!job.schedule.enabled }
      : null;
    wizardState.unlockedStep = 10;
    _renderWizardStep(wizardState.step);
    _wizardCaptureCloseSnapshot();
  } catch (err) {
    if (request !== wizardState.jobIdRequest) return;
    closeWizard({ force: true });
    showMsg('jobs-message', 'error', wizardT('wizard.loadFailed', { message: err.message }));
  } finally {
    if (request === wizardState.jobIdRequest) {
      _setWizardFormDisabled(false);
      _wizardUpdateStepNavigation();
    }
  }
}

function wizardNeedsScriptRegeneration(params) {
  if ((wizardState.mode || 'create') === 'create') return true;
  const orig = wizardState.original;
  if (!orig) return true;
  if (params.archive_prefix !== orig.archive_prefix) return true;
  if (params.location !== orig.location) return true;
  if (params.repository_key !== orig.repository_key) return true;
  if (!!params.use_docker !== !!orig.use_docker) return true;
  if (!!params.use_vm !== !!orig.use_vm) return true;
  if (JSON.stringify(params.docker_control || {}) !== JSON.stringify(orig.docker_control || {})) return true;
  if (JSON.stringify(params.vm_control || {}) !== JSON.stringify(orig.vm_control || {})) return true;
  return false;
}

function closeWizard(options = {}) {
  if (!options?.force && !_wizardConfirmDiscard()) return false;
  closeWizardPolicyHelp();
  document.getElementById('wizard-modal').classList.add('hidden');
  document.body.classList.remove('wizard-modal-open');
  wizardState.jobIdRequest++;
  wizardState.jobId = '';
  wizardState.closeSnapshot = '';
  wizardState.closeSnapshotTouched = false;
  return true;
}

function _renderWizardStep(n) {
  [1,2,3,4,5,6,7,8,9,10].forEach(i => {
    document.getElementById(`wizard-step-${i}`)?.classList.toggle('hidden', i !== n);
    const dot = document.getElementById(`wstep-dot-${i}`);
    if (dot) {
      dot.classList.toggle('active', i <= n);
      dot.classList.toggle('wizard-step-current', i === n);
      if (i === n) dot.setAttribute('aria-current', 'step');
      else dot.removeAttribute('aria-current');
    }
  });
  const backBtn = document.getElementById('wizard-back-btn');
  const nextBtn = document.getElementById('wizard-next-btn');
  const saveBtn = document.getElementById('wizard-save-btn');
  backBtn.style.display = n > 1 ? '' : 'none';
  nextBtn.classList.toggle('hidden', n === 10);
  saveBtn.classList.toggle('hidden', n !== 10);
  wizardState.step = n;
  if (n !== 10) saveBtn.disabled = false;
  wizardUpdateFinalRiskAcknowledgements();
  _wizardUpdateStepNavigation();
}

function _wizardUpdateStepNavigation() {
  document.getElementById('wizard-next-btn').disabled = !wizardState.jobId;
  [1,2,3,4,5,6,7,8,9,10].forEach((step) => {
    const dot = document.getElementById(`wstep-dot-${step}`);
    if (!dot) return;
    const skipped = !_wizardStepEnabled(step);
    const locked = !wizardState.jobId || step > Number(wizardState.unlockedStep || 1);
    dot.disabled = skipped || locked;
    dot.setAttribute('aria-disabled', String(skipped || locked));
    dot.classList.toggle('wizard-step-skipped', skipped);
  });
}

function _wizardStepEnabled(step) {
  if (step === 4) return _wizardRuntimeMode('docker') !== 'none';
  if (step === 5) return _wizardRuntimeMode('vm') !== 'none';
  return true;
}

function _wizardNextStepFrom(step) {
  for (let next = step + 1; next <= 10; next += 1) {
    if (_wizardStepEnabled(next)) return next;
  }
  return 10;
}

function _wizardPreviousStepFrom(step) {
  for (let prev = step - 1; prev >= 1; prev -= 1) {
    if (_wizardStepEnabled(prev)) return prev;
  }
  return 1;
}

/** Load a saved SSH rate or reset the optional control for a new job. */
function wizardSetUploadLimit(limit) {
  const enabled = document.getElementById('wiz-upload-enabled');
  if (!enabled) return;
  enabled.checked = !!limit;
  document.getElementById('wiz-upload-value').value = limit?.value ?? '';
  document.getElementById('wiz-upload-unit').value = limit?.unit || 'Mbit/s';
  wizardUpdateUploadLimit();
}

/** Return the entered rate with a decimal point, or null for unlimited and non-SSH jobs. */
function wizardUploadLimit() {
  if (document.getElementById('wiz-location')?.value !== 'storagebox' ||
      !document.getElementById('wiz-upload-enabled')?.checked) return null;
  return {
    value: document.getElementById('wiz-upload-value').value.trim().replace(',', '.'),
    unit: document.getElementById('wiz-upload-unit').value,
  };
}

/** Mirror upload_limit_kib for immediate feedback. Invalid rates return zero and block navigation. */
function wizardUploadKiB({value, unit}) {
  if (!/^[0-9]{1,10}(?:\.[0-9]{1,3})?$/.test(value)) return 0;
  if (unit === 'KiB/s') return Number.isInteger(Number(value)) ? Number(value) : 0;
  if (unit !== 'Mbit/s' && unit !== 'MB/s') return 0;
  const milli = Math.round(Number(value) * 1000);
  return Math.floor(milli * (unit === 'Mbit/s' ? 125 : 1000) / 1024);
}

/** Show the SSH-only controls and the effective per-job rate in Borg units. */
function wizardUpdateUploadLimit() {
  const group = document.getElementById('wiz-upload-setting');
  if (!group) return;
  group.classList.toggle('hidden', document.getElementById('wiz-location').value !== 'storagebox');
  const limit = wizardUploadLimit();
  document.getElementById('wiz-upload-fields').classList.toggle('hidden', !limit);
  const rate = limit && wizardUploadKiB(limit);
  const equivalent = rate && limit.unit === 'Mbit/s'
    ? `${Number(limit.value) / 8} MB/s · ` : '';
  document.getElementById('wiz-upload-hint').textContent = !limit ? wizardT('wizard.uploadDefault')
    : rate ? equivalent + wizardT('wizard.uploadEffective', {rate}) : wizardT('wizard.uploadInvalid');
  document.getElementById('wiz-upload-value').setAttribute('aria-invalid', String(!!limit && !rate));
}

function wizardAutoFill() {
  wizardUpdateUploadLimit();
  const iconEl = document.getElementById('wiz-icon');
  wizardSetStorageOptions();
  const storage = wizardSelectedStorage();
  wizardUpdateStorageTargetHint(storage);
  if (iconEl && iconEl.value === '') iconEl.value = '';
  wizardUpdateIconPreview();
}

function wizardIconMarkup(kind) {
  const t = String(kind || '').toLowerCase();
  return typeIcon(t || 'sonstiges');
}

function wizardEffectiveIcon() {
  const chosen = (document.getElementById('wiz-icon')?.value || '').trim().toLowerCase();
  if (chosen) return chosen;
  return 'archive';
}

function wizardUpdateIconPreview() {
  const box = document.getElementById('wiz-icon-preview-box');
  const label = document.getElementById('wiz-icon-preview-label');
  if (!box || !label) return;
  const iconKey = wizardEffectiveIcon();
  const colorKey = (document.getElementById('wiz-icon-color')?.value || '').trim().toLowerCase();
  box.innerHTML = wizardIconMarkup(iconKey);
  const knownColor = new Set([
    'blue', 'indigo', 'purple', 'pink',
    'green', 'lime', 'violet',
    'amber', 'orange',
    'red', 'rose',
    'teal', 'cyan', 'gray', 'theme-blue', 'theme-orange', 'theme-purple', 'theme-green',
  ]);
  box.className = `type-icon${knownColor.has(colorKey) ? ` type-icon-color-${colorKey}` : ''}`;
  label.textContent = iconKey || wizardT('wizard.automatic');
}

function wizardClearError(step) {
  const el = document.getElementById(`wizard-error-${step}`);
  if (el) el.classList.add('hidden');
}

function _wizardShowError(step, msg) {
  const el = document.getElementById(`wizard-error-${step}`);
  if (!el) return;
  el.textContent = msg;
  el.classList.remove('hidden');
}

function wizardUpdateRetentionManualLink() {
  const link = document.getElementById('wiz-retention-manual-link');
  if (!link) return;
  const language = window.BBUI?.components?.i18n?.getLanguage?.() === 'en' ? 'en' : 'de';
  const topic = language === 'en'
    ? 'retention-compression-and-description'
    : 'retention-kompression-und-beschreibung';
  link.href = `https://github.com/borgforge/borg-backup-ui/blob/main/docs/user-manual/${language}/user-manual.md#${topic}`;
}

function _wizardRetentionValidationKey(params) {
  const mode = params.retention_mode || 'tiered';
  const valid = value => /^[0-9]{1,7}$/.test(String(value)) && Number(value) <= 1000000;
  if (mode === 'all') return '';
  if (mode === 'last') return valid(params.keep_last) && Number(params.keep_last) > 0 ? '' : 'wizard.validationRetentionInvalid';
  if (mode !== 'tiered') return 'wizard.validationRetentionInvalid';
  const defaults = {hourly: '0', daily: '7', weekly: '4', monthly: '6', yearly: '3'};
  const values = Object.keys(defaults).map(period => params[`keep_${period}`] ?? defaults[period]);
  if (values.some(value => !valid(value))) return 'wizard.validationRetentionInvalid';
  const within = String(params.keep_within || '');
  if (within && !/^[1-9][0-9]{0,5}[Hdwmy]$/.test(within)) return 'wizard.validationRetentionInvalid';
  if (values.some(value => Number(value) > 0)) return '';
  return within ? 'wizard.validationRetentionWithinOnly' : 'wizard.validationRetentionRequired';
}

function _wizardFocusRuntimeRisk(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.add('wizard-runtime-attention');
  el.scrollIntoView({ block: 'center', behavior: 'smooth' });
}

function _wizardCollectParams() {
  const rawPaths = (wizardState.sourcePaths || []).map((s) => String(s || '').trim()).filter(Boolean);
  const storage = wizardSelectedStorage();
  const repository = wizardSelectedRepository();
  const dockerMode = _wizardRuntimeMode('docker');
  const vmMode = _wizardRuntimeMode('vm');
  return {
    hooks: {
      pre: document.getElementById('wiz-pre-script')?.value || '',
      post: document.getElementById('wiz-post-script')?.value || '',
      post_when: document.getElementById('wiz-post-when')?.value || 'success',
    },
    job_id: wizardState.jobId || '',
    archive_prefix: (document.getElementById('wiz-archive-prefix').value || '').trim(),
    icon:         (document.getElementById('wiz-icon').value || '').trim().toLowerCase(),
    icon_color:   (document.getElementById('wiz-icon-color').value || '').trim().toLowerCase(),
    job_name:     (document.getElementById('wiz-job-name').value || '').trim(),
    description:  (document.getElementById('wiz-description').value || '').trim(),
    location:     document.getElementById('wiz-location').value,
    storage_key: String(storage?.storage_key || '').trim(),
    use_docker:   dockerMode !== 'none',
    use_vm:       vmMode !== 'none',
    docker_control: {
      mode: dockerMode,
      selected: ['selected', 'except_selected'].includes(dockerMode) ? _wizardUniqueList(wizardState.selectedDockerContainers) : [],
      ack_appdata_risk: _wizardRiskAcknowledged('docker'),
      // An untouched list keeps the label-based default and stores no order.
      order: dockerMode !== 'none' && (wizardState.dockerOrder || []).length ? _wizardDockerOrderNames() : [],
    },
    vm_control: {
      mode: vmMode,
      selected: vmMode === 'selected' ? _wizardUniqueList(wizardState.selectedVms) : [],
      ack_domains_risk: _wizardRiskAcknowledged('vm'),
      force_stop: vmMode !== 'none' && document.getElementById('wiz-vm-force-stop')?.checked === true,
    },
    source_paths: rawPaths,
    database_profile_ids: [...document.querySelectorAll('#wiz-databases input:checked')].map(el => el.value),
    exclude_paths: _wizardUniqueList(wizardState.excludePaths || []),
    exclude_if_present: wizardMarkerNames(),
    exclude_from: wizardFilePayload(),
    repository_key: (document.getElementById('wiz-repository-key')?.value || wizardState.selectedRepositoryKey || '').trim(),
    compression:  document.getElementById('wiz-compression').value,
    upload_limit: wizardUploadLimit(),
    file_activity: !!document.getElementById('wiz-file-activity').checked,
    encryption: String(repository?.encryption || '').trim(),
    passphrase: '',
    ...wizardRetentionParams(),
    _wizard_mode: wizardState.mode || 'create',
    existing_job_key: wizardState.existingJobKey || '',
  };
}

function wizardSyncSourcePathsTextarea() {
  const ta = document.getElementById('wiz-source-paths');
  if (!ta) return;
  ta.value = (wizardState.sourcePaths || []).join('\n');
}

function wizardRenderSourcePaths() {
  wizardSyncSourcePathsTextarea();
  wizardUpdateRuntimeRiskWarnings();
  const list = document.getElementById('wiz-source-path-list');
  if (!list) return;
  const items = wizardState.sourcePaths || [];
  const count = document.getElementById('wiz-source-folder-count');
  if (count) count.textContent = String(items.length);
  if (!items.length) {
    list.innerHTML = `<div class="form-hint">${wizardT('wizard.noSourcePaths')}</div>`;
    return;
  }
  list.innerHTML = items.map((p, idx) => `
    <div class="wizard-path-chip">
      <span class="wizard-path-chip-text">${escHtml(p)}</span>
      <button type="button" class="wizard-path-chip-del" data-wiz-src-del="${idx}" title="${wizardT('wizard.removeSource')}" aria-label="${wizardT('wizard.removeSource')}">×</button>
    </div>
  `).join('');
}

/** Switch source panels without changing selected paths/profiles or the target configuration. */
function wizardShowSourceTab(view) {
  if (!['folders','databases'].includes(view)) return;
  document.querySelectorAll('[data-source-tab]').forEach(button => {
    const selected = button.dataset.sourceTab === view;
    button.setAttribute('aria-selected', String(selected));
    button.tabIndex = selected ? 0 : -1;
    document.getElementById(button.getAttribute('aria-controls'))?.classList.toggle('hidden', !selected);
  });
  if (view !== 'folders') wizardHideSourceSuggest();
}

/** Handle native tab clicks and arrow/Home/End navigation within the source tab list. */
function wizardSourceTabEvent(event) {
  const button = event.target.closest('[data-source-tab]');
  if (!button) return;
  const tabs = [...document.querySelectorAll('[data-source-tab]')];
  let target = button;
  if (event.type === 'keydown') {
    const index = tabs.indexOf(button);
    const next = {ArrowRight:(index + 1) % tabs.length, ArrowLeft:(index + tabs.length - 1) % tabs.length, Home:0, End:tabs.length - 1}[event.key];
    if (next === undefined) return;
    event.preventDefault(); target = tabs[next];
  }
  wizardShowSourceTab(target.dataset.sourceTab);
  target.focus();
}

function wizardRenderExcludePaths() {
  const hidden = document.getElementById('wiz-exclude-paths');
  if (hidden) hidden.value = (wizardState.excludePaths || []).join('\n');
  const list = document.getElementById('wiz-exclude-path-list');
  if (!list) return;
  const items = wizardState.excludePaths || [];
  list.innerHTML = items.length ? items.map((path, index) => `
    <div class="wizard-path-chip">
      <span class="wizard-path-chip-text">${escHtml(path)}</span>
      <button type="button" class="wizard-path-chip-del" data-wiz-exclude-del="${index}" title="${wizardT('wizard.removeExclude')}" aria-label="${wizardT('wizard.removeExclude')}">×</button>
    </div>`).join('') : `<div class="form-hint">${wizardT('wizard.noExcludePaths')}</div>`;
}

function wizardCancelExcludeSuggestRequest() {
  if (wizardState.excludeSuggestTimer) clearTimeout(wizardState.excludeSuggestTimer);
  wizardState.excludeSuggestTimer = null;
  if (wizardState.excludeSuggestController) wizardState.excludeSuggestController.abort();
  wizardState.excludeSuggestController = null;
  wizardState.excludeSuggestRequest += 1;
}

function wizardHideExcludeSuggest() {
  const box = document.getElementById('wiz-exclude-path-suggest');
  if (box) {
    box.classList.add('hidden');
    box.innerHTML = '';
  }
  wizardState.excludeSuggest = [];
  wizardState.excludeSuggestIndex = -1;
}

function wizardRenderExcludeSuggest() {
  const box = document.getElementById('wiz-exclude-path-suggest');
  const rows = wizardState.excludeSuggest || [];
  if (!box || !rows.length) return wizardHideExcludeSuggest();
  box.innerHTML = rows.map((row, index) => `<button type="button" class="wizard-suggest-item ${index === wizardState.excludeSuggestIndex ? 'active' : ''}" data-wiz-exclude-sel="${index}">${escHtml(row.path || '')}</button>`).join('');
  box.classList.remove('hidden');
}

function wizardExcludePathInputChanged() {
  const input = document.getElementById('wiz-exclude-path-input');
  const prefix = String(input?.value || '').trim();
  wizardCancelExcludeSuggestRequest();
  if (!prefix.startsWith('/mnt')) return wizardHideExcludeSuggest();
  const requestId = wizardState.excludeSuggestRequest;
  wizardState.excludeSuggestTimer = setTimeout(async () => {
    const controller = new AbortController();
    wizardState.excludeSuggestController = controller;
    try {
      const res = await fetch(`/api/wizard/source-dirs?prefix=${encodeURIComponent(prefix)}&limit=100`, { signal: controller.signal });
      const data = await res.json();
      if (!res.ok) throw new Error(wizardApiErrorMessage(data, res.status));
      if (requestId !== wizardState.excludeSuggestRequest) return;
      wizardState.excludeSuggest = Array.isArray(data?.dirs) ? data.dirs : [];
      wizardState.excludeSuggestIndex = wizardState.excludeSuggest.length ? 0 : -1;
      wizardRenderExcludeSuggest();
    } catch (error) {
      if (error?.name !== 'AbortError') wizardHideExcludeSuggest();
    }
  }, 180);
}

function wizardExcludeBelowSource(path) {
  const candidate = String(path || '').replace(/\/+$/, '');
  return (wizardState.sourcePaths || []).some((source) => candidate.startsWith(String(source || '').replace(/\/+$/, '') + '/'));
}

function wizardAddExcludePath(value) {
  const path = String(value || '').trim().replace(/\/+$/, '');
  if (!path || !wizardIsAllowedSourcePath(path)) {
    _wizardShowError(3, wizardT('wizard.validationExcludeAbsolute'));
    return false;
  }
  if (!wizardExcludeBelowSource(path)) {
    _wizardShowError(3, wizardT('wizard.validationExcludeBelowSource'));
    return false;
  }
  wizardClearError(3);
  if (!(wizardState.excludePaths || []).includes(path)) wizardState.excludePaths.push(path);
  document.getElementById('wiz-exclude-path-input').value = '';
  wizardCancelExcludeSuggestRequest();
  wizardHideExcludeSuggest();
  wizardRenderExcludePaths();
  return true;
}

function wizardExcludePathKeydown(event) {
  const rows = wizardState.excludeSuggest || [];
  if (event.key === 'ArrowDown' && rows.length) {
    event.preventDefault();
    wizardState.excludeSuggestIndex = (wizardState.excludeSuggestIndex + 1) % rows.length;
    return wizardRenderExcludeSuggest();
  }
  if (event.key === 'ArrowUp' && rows.length) {
    event.preventDefault();
    wizardState.excludeSuggestIndex = (wizardState.excludeSuggestIndex - 1 + rows.length) % rows.length;
    return wizardRenderExcludeSuggest();
  }
  if (event.key === 'ArrowRight' && rows.length) {
    const selected = rows[wizardState.excludeSuggestIndex]?.path;
    if (selected) {
      event.preventDefault();
      document.getElementById('wiz-exclude-path-input').value = selected;
      wizardHideExcludeSuggest();
      wizardExcludePathInputChanged();
    }
    return;
  }
  if (event.key === 'Enter') {
    event.preventDefault();
    wizardAddExcludePath(rows[wizardState.excludeSuggestIndex]?.path || event.target.value);
  }
}

function wizardExcludePathsClick(event) {
  const remove = event.target.closest('[data-wiz-exclude-del]');
  if (remove) {
    const index = Number(remove.dataset.wizExcludeDel);
    if (index >= 0) wizardState.excludePaths.splice(index, 1);
    return wizardRenderExcludePaths();
  }
  const select = event.target.closest('[data-wiz-exclude-sel]');
  if (select) wizardAddExcludePath(wizardState.excludeSuggest[Number(select.dataset.wizExcludeSel)]?.path);
}

function wizardHideSourceSuggest() {
  const box = document.getElementById('wiz-source-path-suggest');
  if (!box) return;
  box.classList.add('hidden');
  box.innerHTML = '';
  wizardState.sourceSuggest = [];
  wizardState.sourceSuggestIndex = -1;
}

function wizardCancelSourceSuggestRequest() {
  if (wizardState.sourceSuggestTimer) {
    clearTimeout(wizardState.sourceSuggestTimer);
    wizardState.sourceSuggestTimer = null;
  }
  if (wizardState.sourceSuggestController) {
    wizardState.sourceSuggestController.abort();
    wizardState.sourceSuggestController = null;
  }
  wizardState.sourceSuggestRequest += 1;
}

function wizardRenderSourceSuggest() {
  const box = document.getElementById('wiz-source-path-suggest');
  const rows = wizardState.sourceSuggest || [];
  if (!box) return;
  if (!rows.length) {
    wizardHideSourceSuggest();
    return;
  }
  box.innerHTML = rows.map((r, idx) => `
    <button type="button" class="wizard-suggest-item ${idx === wizardState.sourceSuggestIndex ? 'active' : ''}" data-wiz-src-sel="${idx}">
      ${escHtml(r.path || '')}
    </button>
  `).join('');
  box.classList.remove('hidden');
  const activeEl = box.querySelector('.wizard-suggest-item.active');
  if (activeEl) activeEl.scrollIntoView({ block: 'nearest' });
}

function wizardIsAllowedSourcePath(path) {
  const v = String(path || '').trim().replace(/\/+$/, '');
  return v.startsWith('/mnt') || v.startsWith('/boot') || v === '/etc/libvirt' || v.startsWith('/etc/libvirt/');
}

function wizardSourcePathInputChanged() {
  const input = document.getElementById('wiz-source-path-input');
  if (!input) return;
  const prefix = String(input.value || '').trim();
  wizardCancelSourceSuggestRequest();
  if (prefix.startsWith('/boot') || prefix.startsWith('/etc/libvirt')) {
    // /boot and /etc/libvirt are allowed as free text source paths, but autocomplete remains /mnt-based.
    wizardHideSourceSuggest();
    return;
  }
  if (!prefix.startsWith('/mnt')) {
    wizardHideSourceSuggest();
    return;
  }
  const requestId = wizardState.sourceSuggestRequest;
  wizardState.sourceSuggestTimer = setTimeout(async () => {
    wizardState.sourceSuggestTimer = null;
    const controller = new AbortController();
    wizardState.sourceSuggestController = controller;
    try {
      const res = await fetch(`/api/wizard/source-dirs?prefix=${encodeURIComponent(prefix)}&limit=100`, {
        signal: controller.signal,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(wizardApiErrorMessage(data, res.status));
      if (requestId !== wizardState.sourceSuggestRequest) return;
      wizardState.sourceSuggest = Array.isArray(data?.dirs) ? data.dirs : [];
      wizardState.sourceSuggestIndex = wizardState.sourceSuggest.length ? 0 : -1;
      wizardRenderSourceSuggest();
    } catch (error) {
      if (error?.name !== 'AbortError' && requestId === wizardState.sourceSuggestRequest) {
        wizardHideSourceSuggest();
      }
    } finally {
      if (requestId === wizardState.sourceSuggestRequest) {
        wizardState.sourceSuggestController = null;
      }
    }
  }, 180);
}

function wizardAddSourcePath(value) {
  const v = String(value || '').trim();
  if (!v) return false;
  if (!wizardIsAllowedSourcePath(v)) return false;
  if ((wizardState.sourcePaths || []).includes(v)) return false;
  wizardCancelSourceSuggestRequest();
  wizardState.sourcePaths.push(v);
  wizardRenderSourcePaths();
  const input = document.getElementById('wiz-source-path-input');
  if (input) input.value = '';
  wizardHideSourceSuggest();
  return true;
}

function wizardSourcePathKeydown(event) {
  const rows = wizardState.sourceSuggest || [];
  if (event.key === 'ArrowDown' && rows.length) {
    event.preventDefault();
    wizardState.sourceSuggestIndex = (wizardState.sourceSuggestIndex + 1) % rows.length;
    wizardRenderSourceSuggest();
    return;
  }
  if (event.key === 'ArrowUp' && rows.length) {
    event.preventDefault();
    wizardState.sourceSuggestIndex = (wizardState.sourceSuggestIndex - 1 + rows.length) % rows.length;
    wizardRenderSourceSuggest();
    return;
  }
  if (event.key === 'ArrowRight' && rows.length) {
    const input = document.getElementById('wiz-source-path-input');
    const selected = rows[wizardState.sourceSuggestIndex]?.path;
    if (!input || !selected) return;
    event.preventDefault();
    input.value = selected;
    wizardHideSourceSuggest();
    wizardSourcePathInputChanged();
    return;
  }
  if (event.key === 'Enter') {
    event.preventDefault();
    const input = document.getElementById('wiz-source-path-input');
    if (!input) return;
    wizardAddSourcePath(input.value);
  }
}

function wizardSourcePathsClick(event) {
  const delBtn = event.target.closest('[data-wiz-src-del]');
  if (delBtn) {
    const idx = parseInt(delBtn.dataset.wizSrcDel || '-1', 10);
    if (idx >= 0 && idx < (wizardState.sourcePaths || []).length) {
      wizardState.sourcePaths.splice(idx, 1);
      wizardRenderSourcePaths();
    }
    return;
  }
  const selBtn = event.target.closest('[data-wiz-src-sel]');
  if (selBtn) {
    const idx = parseInt(selBtn.dataset.wizSrcSel || '-1', 10);
    const row = wizardState.sourceSuggest[idx];
    if (row?.path) wizardAddSourcePath(row.path);
  }
}

function _wizardValidate(step) {
  wizardClearError(step);
  const p = _wizardCollectParams();
  if (!p.job_id) { _wizardShowError(step, wizardT('wizard.jobIdNotReady')); return false; }
  if (step === 1) {
    if (!p.job_name) { _wizardShowError(1, wizardT('wizard.validationJobName')); return false; }
    if ([...p.job_name].length > 100) { _wizardShowError(1, wizardT('wizard.validationJobNameLength')); return false; }
    if (!p.archive_prefix)  { _wizardShowError(1, wizardT('wizard.validationTypeId')); return false; }
    if (!/^[A-Za-z0-9_.-]+$/.test(p.archive_prefix)) {
      _wizardShowError(1, wizardT('wizard.validationTypeFormat'));
      return false;
    }
  }
  if (step === 2) {
    if ((!Array.isArray(p.source_paths) || !p.source_paths.length) && !p.database_profile_ids.length) { _wizardShowError(2, wizardT('wizard.validationSource')); return false; }
    if (!p.storage_key) { _wizardShowError(2, wizardT('wizard.validationStorageTarget')); return false; }
    if (!p.repository_key) { _wizardShowError(2, wizardT('wizard.validationRepositorySelect')); return false; }
    if (p.upload_limit && !wizardUploadKiB(p.upload_limit)) {
      _wizardShowError(2, wizardT('wizard.uploadInvalid'));
      return false;
    }
  }
  if (step === 3 && wizardState.excludeFileError) {
    _wizardShowError(3, wizardT('wizard.exclusionInvalid'));
    return false;
  }
  if (step === 4) {
    if (['selected', 'except_selected'].includes(p.docker_control.mode) && !p.docker_control.selected.length) {
      _wizardShowError(4, wizardT('wizard.validationDockerSelection'));
      return false;
    }
  }
  if (step === 5) {
    if (p.vm_control.mode === 'selected' && !p.vm_control.selected.length) {
      _wizardShowError(5, wizardT('wizard.validationVmSelection'));
      return false;
    }
  }
  if (step === 6) {
    const retentionError = _wizardRetentionValidationKey(p);
    if (retentionError) {
      _wizardShowError(6, wizardT(retentionError));
      return false;
    }
  }
  if ((step === 2 || step === 10) && wizardState.databasesLoaded === false) { _wizardShowError(step, dbT('loadError')); return false; }
  if ((step === 9 || step === 10) && wizardState.hooksLoaded === false) {
    _wizardShowError(step, wizardT('wizard.scriptsLoadError'));
    return false;
  }
  if (step === 10) {
    if (_wizardAppdataRiskRequired() && !p.docker_control.ack_appdata_risk) {
      _wizardFocusRuntimeRisk('wiz-final-appdata-risk');
      return false;
    }
    if (_wizardDomainsRiskRequired() && !p.vm_control.ack_domains_risk) {
      _wizardFocusRuntimeRisk('wiz-final-domains-risk');
      return false;
    }
  }
  return true;
}

async function wizardNext() {
  const cur = wizardState.step;
  if (!_wizardValidate(cur)) return;
  if (cur < 9) {
    const next = _wizardNextStepFrom(cur);
    wizardState.unlockedStep = Math.max(Number(wizardState.unlockedStep || 1), next);
    _renderWizardStep(next);
    return;
  }
  // Step 9 -> 10: load preview
  wizardState.unlockedStep = 10;
  _renderWizardStep(10);
  await _wizardPreview();
}

function wizardBack() {
  const cur = wizardState.step;
  if (cur <= 1) return;
  _renderWizardStep(_wizardPreviousStepFrom(cur));
}

async function wizardGoToStep(target) {
  const next = Number(target || 0);
  const current = Number(wizardState.step || 1);
  if (!next || next === current || !_wizardStepEnabled(next)) return;
  if (next > Number(wizardState.unlockedStep || 1)) return;
  if (next > current) {
    let cursor = current;
    while (cursor < next) {
      if (!_wizardValidate(cursor)) {
        _renderWizardStep(cursor);
        return;
      }
      const following = _wizardNextStepFrom(cursor);
      if (following <= cursor) return;
      cursor = following;
    }
  }
  _renderWizardStep(next);
  if (next === 10) await _wizardPreview();
}

async function _wizardPreview() {
  const loading = document.getElementById('wizard-preview-loading');
  const wrap    = document.getElementById('wizard-preview-wrap');
  const errEl   = document.getElementById('wizard-error-10');
  const repoStatusEl = document.getElementById('wizard-remote-repo-status');
  loading.classList.remove('hidden');
  wrap.classList.add('hidden');
  errEl.classList.add('hidden');
  if (repoStatusEl) {
    repoStatusEl.className = 'status-message hidden';
    repoStatusEl.textContent = '';
  }
  wizardUpdateFinalRiskAcknowledgements();

  const params = _wizardCollectParams();
  const modeInfoEl = document.getElementById('wizard-preview-mode-info');
  if (modeInfoEl) {
    modeInfoEl.textContent = wizardT('wizard.scriptlessInfo');
  }

  try {
    const res  = await fetch('/api/wizard/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(wizardApiErrorMessage(data, res.status));

    const flow = data.flow || {};
    const fallbackSteps = Array.isArray(flow.steps) ? flow.steps : [];
    const stepCodes = Array.isArray(flow.step_codes) ? flow.step_codes : [];
    const steps = stepCodes.length
      ? stepCodes.map((step, index) => {
        const code = String(step?.code || '').trim();
        if (!code) return fallbackSteps[index] || '-';
        const key = `wizard.flowSteps.${code}`;
        const translated = wizardT(key, step?.params || {});
        return translated === key ? (fallbackSteps[index] || code) : translated;
      })
      : fallbackSteps;
    const summary = flow.summary || {};
    const remoteRepo = flow.remote_repo && typeof flow.remote_repo === 'object' ? flow.remote_repo : null;
    wizardState.remoteRepoStatus = remoteRepo;
    const lines = [];
    lines.push(wizardT('wizard.previewJob', { value: flow.job_key || '-' }));
    lines.push(wizardT('wizard.previewLocation', { value: summary.location || '-' }));
    lines.push(wizardT('wizard.previewRepository', { value: summary.repo || '-' }));
    if (summary.location === 'storagebox' && remoteRepo) {
      const repoState = remoteRepo.exists
        ? wizardT('wizard.repoExists')
        : (remoteRepo.checked ? wizardT('wizard.repoUnavailable') : wizardT('wizard.repoUnchecked'));
      const repoDetail = _wizardDistinctApiMessage(remoteRepo, repoState);
      lines.push(wizardT('wizard.previewRepositoryStatus', {
        value: repoDetail ? `${repoState} (${repoDetail})` : repoState,
      }));
    }
    lines.push(wizardT('wizard.previewEncryption', { value: summary.encryption || '-' }));
    if (summary.location === 'storagebox') {
      const rate = summary.upload_limit_kib ? `${summary.upload_limit_kib} KiB/s` : wizardT('wizard.uploadUnlimited');
      lines.push(`${wizardT('wizard.uploadLimit')}: ${rate}`);
    }
    for (const profile of summary.database_profiles || []) lines.push(`${dbT('title')}: ${profile.name} (${profile.databases.join(', ')})`);
    lines.push(wizardT('wizard.previewSources', { value: summary.sources_count ?? '-' }));
    lines.push(wizardT('wizard.previewExclusions', {
      value: Array.isArray(summary.exclude_paths) && summary.exclude_paths.length ? summary.exclude_paths.join(', ') : wizardT('wizard.none'),
    }));
    const retention = summary.retention && typeof summary.retention === 'object' ? summary.retention : {};
    lines.push(wizardT('wizard.previewMarkers', {value: (summary.exclude_if_present || []).join(', ') || wizardT('wizard.none')}));
    lines.push(wizardT('wizard.previewExcludeFile', {value: summary.exclude_from?.original_name || wizardT('wizard.none')}));
    lines.push(wizardT('wizard.previewRetentionPolicy', {value: wizardRetentionSummary(retention)}));
    lines.push(wizardT('wizard.previewFileActivity', {
      value: wizardT(summary.file_activity ? 'wizard.yes' : 'wizard.no'),
    }));
    lines.push(wizardT('wizard.previewFeatures', {
      docker: wizardT(summary.docker ? 'wizard.yes' : 'wizard.no'),
      vm: wizardT(summary.vm ? 'wizard.yes' : 'wizard.no'),
    }));
    lines.push(wizardT('wizard.previewDockerControl', { value: _wizardRuntimePreviewText('docker', summary) }));
    if (summary.docker && Array.isArray(summary.docker_order) && summary.docker_order.length) {
      lines.push(wizardT('wizard.previewDockerOrder', { value: summary.docker_order.join(' -> ') }));
    }
    lines.push(wizardT('wizard.previewVmControl', { value: _wizardRuntimePreviewText('vm', summary) }));
    lines.push('');
    lines.push(wizardT('wizard.previewFlow'));
    steps.forEach((s, i) => lines.push(`${i + 1}. ${s}`));

    document.getElementById('wizard-preview-filename').textContent = flow.runner || 'scriptless-wizard-runner';
    document.getElementById('wizard-preview-code').textContent = lines.join('\n');
    if (repoStatusEl && summary.location === 'storagebox' && remoteRepo) {
      const repoState = remoteRepo.exists
        ? wizardT('wizard.remoteRepoExists')
        : (remoteRepo.checked ? wizardT('wizard.remoteRepoUnavailable') : wizardT('wizard.remoteRepoUnchecked'));
      const repoDetail = _wizardDistinctApiMessage(remoteRepo, repoState);
      repoStatusEl.className = `status-message ${remoteRepo.exists ? 'success-state' : 'warning-state'}`;
      repoStatusEl.textContent = repoDetail ? `${repoState} ${repoDetail}` : repoState;
    } else if (repoStatusEl) {
      repoStatusEl.className = 'status-message hidden';
      repoStatusEl.textContent = '';
    }
    wrap.classList.remove('hidden');
  } catch (err) {
    wizardState.remoteRepoStatus = null;
    errEl.textContent = wizardT('wizard.previewError', { message: err.message });
    errEl.classList.remove('hidden');
  } finally {
    loading.classList.add('hidden');
  }
}

function _wizardDistinctApiMessage(payload, fallback) {
  const message = String(apiMessage(payload, fallback) || '').trim();
  const base = String(fallback || '').trim();
  const normalize = (value) => value
    .replace(/\s+/g, ' ')
    .replace(/[.!?]+$/g, '')
    .trim()
    .toLowerCase();
  if (!message || normalize(message) === normalize(base)) return '';
  return message;
}

function _wizardRuntimePreviewText(kind, summary) {
  const mode = String(summary?.[`${kind}_mode`] || 'none');
  const forceNote = kind === 'vm' && mode !== 'none'
    ? ` (${wizardT(summary?.vm_force_stop ? 'wizard.vmForceEnabled' : 'wizard.vmForceDisabled')})` : '';
  if (mode === 'all') {
    return wizardT(kind === 'docker' ? 'wizard.runtimeAllDocker' : 'wizard.runtimeAllVms') + forceNote;
  }
  if (mode === 'selected') {
    const selected = Array.isArray(summary?.[`${kind}_selected`]) ? summary[`${kind}_selected`] : [];
    const label = wizardT(kind === 'docker' ? 'wizard.runtimeSelectedDocker' : 'wizard.runtimeSelectedVms');
    return `${label}: ${selected.length ? selected.join(', ') : '-'}${forceNote}`;
  }
  if (kind === 'docker' && mode === 'except_selected') {
    const selected = Array.isArray(summary?.docker_selected) ? summary.docker_selected : [];
    return `${wizardT('wizard.runtimeExceptSelectedDocker')}: ${selected.length ? selected.join(', ') : '-'}`;
  }
  return wizardT('wizard.runtimeNone');
}

async function saveWizardJob() {
  const btn   = document.getElementById('wizard-save-btn');
  const errEl = document.getElementById('wizard-error-10');
  if (!_wizardValidate(10)) return;
  btn.classList.add('loading');
  errEl.classList.add('hidden');

  try {
    const params = _wizardCollectParams();
    const res  = await fetch('/api/wizard/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(wizardApiErrorMessage(data, res.status));

    // Retrying a failed schedule write edits the job that was already saved.
    wizardState.existingJobKey = data.job_id;
    wizardState.jobId = data.job_id;
    document.getElementById('wiz-job-id').value = data.job_id;
    wizardState.mode = 'edit';

    // Save schedule changes and surface crontab/application failures.
    const schedEnabled = document.getElementById('wiz-sched-enabled').checked;
    if (schedEnabled || wizardState.originalSchedule) {
      const jobKey = data.job_id;
      const cron   = _wizardBuildCron();
      const sRes = await fetch('/api/schedules', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ job_key: jobKey, cron, enabled: schedEnabled }),
      });
      const sData = await sRes.json().catch(() => ({}));
      if (!sRes.ok) {
        throw new Error(wizardT('wizard.scheduleSaveError', {
          message: wizardApiErrorMessage(sData, sRes.status),
        }));
      }
      const schedules = window.BBUI.core.getSchedulesData();
      schedules[jobKey] = { cron, enabled: schedEnabled };
      window.BBUI.core.setSchedulesData(schedules);
    }

    closeWizard({ force: true });
    jobsState.loaded = false;
    await refreshJobs();
    showMsg('jobs-message', 'success', wizardT('wizard.saved', { key: params.job_name }));
    await window.BBUI?.setupWizard?.resumeAfterExternalSave?.('job');
  } catch (err) {
    errEl.textContent = wizardT('wizard.saveError', { message: err.message });
    errEl.classList.remove('hidden');
  } finally {
    btn.classList.remove('loading');
  }
}

// ── Wizard Schedule Step ──────────────────────────────────────────────────────

window.BBUI.wizardSchedState = window.BBUI.wizardSchedState || { frequency: 'daily', dow: 1 };
const wizardSchedState = window.BBUI.wizardSchedState;

function _wizardApplySchedule(schedule) {
  const data = schedule && typeof schedule === 'object' ? schedule : null;
  const cron = String(data?.cron || '0 3 * * *').trim();
  document.getElementById('wiz-sched-enabled').checked = !!data?.enabled;
  document.getElementById('wiz-sched-cron-custom').value = cron;
  const parts = cron.split(/\s+/);
  let frequency = 'custom';
  if (parts.length === 5 && /^\d+$/.test(parts[0]) && /^\d+$/.test(parts[1])) {
    document.getElementById('wiz-sched-minute').value = Number(parts[0]);
    document.getElementById('wiz-sched-hour').value = Number(parts[1]);
    if (parts[2] === '*' && parts[3] === '*' && parts[4] === '*') frequency = 'daily';
    else if (parts[2] === '*' && parts[3] === '*' && /^[0-6]$/.test(parts[4])) {
      frequency = 'weekly';
      wizardSchedState.dow = Number(parts[4]);
    } else if (/^(?:[1-9]|1\d|2[0-8])$/.test(parts[2]) && parts[3] === '*' && parts[4] === '*') {
      frequency = 'monthly';
      document.getElementById('wiz-sched-dom').value = Number(parts[2]);
    }
  }
  wizardSchedState.frequency = frequency;
  _wizardScheduleApplyUI(frequency);
  document.querySelectorAll('[data-wiz-dow]').forEach((button) => {
    button.classList.toggle('active', Number(button.dataset.wizDow) === wizardSchedState.dow);
  });
  wizardSchedulePreview();
}

function _wizardScheduleApplyUI(freq) {
  document.querySelectorAll('[data-wiz-freq]').forEach(b =>
    b.classList.toggle('active', b.dataset.wizFreq === freq));
  document.getElementById('wiz-sched-time-row').classList.toggle('hidden', freq === 'custom');
  document.getElementById('wiz-sched-dow-row').classList.toggle('hidden', freq !== 'weekly');
  document.getElementById('wiz-sched-dom-row').classList.toggle('hidden', freq !== 'monthly');
  document.getElementById('wiz-sched-custom-row').classList.toggle('hidden', freq !== 'custom');
}

function wizardScheduleFreq(freq) {
  wizardSchedState.frequency = freq;
  _wizardScheduleApplyUI(freq);
  if (freq !== 'custom') wizardSchedulePreview();
}

function wizardScheduleSelectDow(dow) {
  wizardSchedState.dow = dow;
  document.querySelectorAll('[data-wiz-dow]').forEach(b =>
    b.classList.toggle('active', parseInt(b.dataset.wizDow, 10) === dow));
  wizardSchedulePreview();
}

function _wizardBuildCron() {
  const freq   = wizardSchedState.frequency;
  const hour   = parseInt(document.getElementById('wiz-sched-hour').value, 10)   || 0;
  const minute = parseInt(document.getElementById('wiz-sched-minute').value, 10) || 0;
  const dom    = parseInt(document.getElementById('wiz-sched-dom').value, 10)    || 1;
  const dow    = wizardSchedState.dow;
  const h = Math.min(23, Math.max(0, hour));
  const m = Math.min(59, Math.max(0, minute));
  const d = Math.min(28, Math.max(1, dom));
  if (freq === 'daily')   return `${m} ${h} * * *`;
  if (freq === 'weekly')  return `${m} ${h} * * ${dow}`;
  if (freq === 'monthly') return `${m} ${h} ${d} * *`;
  return document.getElementById('wiz-sched-cron-custom').value.trim();
}

/**
 * Sync schedule visibility and preview with the enable toggle.
 * Retains input values while disabled and calculates a next run only when enabled.
 */
function wizardSchedulePreview() {
  const enabled = document.getElementById('wiz-sched-enabled').checked;
  document.getElementById('wiz-sched-fields').classList.toggle('hidden', !enabled);
  document.getElementById('wiz-sched-disabled-hint').classList.toggle('hidden', enabled);
  if (!enabled) {
    document.getElementById('wiz-sched-next-run-text').textContent = '';
    return;
  }
  const cron = _wizardBuildCron();
  const next = calcNextRun(cron);
  const el   = document.getElementById('wiz-sched-next-run-text');
  if (!el) return;
  el.textContent = next
    ? wizardT('schedule.nextRun', { date: fmtDateShort(next) })
    : (cron ? wizardT('schedule.invalid') : '—');
}

window.addEventListener?.('bbui:language-changed', () => {
  const title = document.getElementById('wizard-modal-title');
  if (title) {
    const titleKey = wizardState.mode === 'edit' ? 'wizard.editTitle' : 'wizard.newTitle';
    title.textContent = wizardT(titleKey);
  }
  wizardSetStorageOptions();
  wizardRenderSourcePaths();
  wizardRenderExcludePaths();
  wizardUpdateIconPreview();
  wizardRenderArchivePrefixSummary();
  wizardAutoFill();
  wizardRenderRuntimeControls();
  wizardUpdateRetentionManualLink();
  wizardSchedulePreview();
});

function openWizardDescriptionHelp() {
  document.getElementById('wizard-help-modal')?.classList.remove('hidden');
}

function closeWizardDescriptionHelp() {
  document.getElementById('wizard-help-modal')?.classList.add('hidden');
}

// Contextual explanations stay outside the wizard so its height and input state do not change.
function wizardRetentionParams() {
  const read = id => document.getElementById(id)?.value ?? '';
  const withinCount = read('wiz-keep-within-count');
  const params = {retention_mode: read('wiz-retention-mode') || 'tiered',
    keep_within: withinCount && Number(withinCount) !== 0 ? withinCount + read('wiz-keep-within-unit') : ''};
  for (const period of ['hourly', 'daily', 'weekly', 'monthly', 'yearly', 'last']) {
    params[`keep_${period}`] = read(`wiz-keep-${period}`);
  }
  return params;
}

/**
 * Build localized help for a wizard topic without changing its form values.
 * @param {string} topic Docker order, exclusions or a retention help topic.
 * @returns {object|null} Dialog title, sections and retention-link visibility;
 *   null for an unknown topic.
 */
function wizardPolicyHelpContent(topic) {
  if (topic === 'docker-order') {
    return {title: wizardT('wizard.dockerOrderHelp'), retention: false,
      sections: [
        {text: wizardT('wizard.dockerOrderNote')},
      ]};
  }
  const params = wizardRetentionParams();
  const selected = ['tiered', 'last', 'all'].includes(params.retention_mode) ? params.retention_mode : 'tiered';
  const key = topic === 'retention' ? selected : topic;
  if (!['tiered', 'last', 'all', 'within', 'markers', 'file'].includes(key)) return null;
  const tr = name => wizardT(`wizard.policyHelp.${name}`);
  const sections = [];
  if (['tiered', 'last', 'all', 'within'].includes(key)) {
    const error = _wizardRetentionValidationKey(params);
    const policy = {mode: selected};
    for (const period of ['hourly', 'daily', 'weekly', 'monthly', 'yearly', 'last', 'within']) policy[period] = params[`keep_${period}`];
    sections.push({title: tr('current'), text: error ? wizardT(error) : wizardRetentionSummary(policy),
      rows: error ? null : wizardRetentionHelpRows(policy), warning: !!error});
  }
  for (const [title, suffix] of [['meaning', 'Meaning'], ['example', 'Example'], ['deletion', 'Deletion']]) {
    sections.push({title: tr(title), text: tr(key + suffix)});
  }
  if (['tiered', 'last', 'within'].includes(key)) sections.push({text: tr('safetyText'), compact: true});
  if (['tiered', 'last', 'all', 'within'].includes(key)) sections.push({text: tr('scope'), compact: true});
  return {title: tr(key + 'Title'), sections, retention: !['markers', 'file'].includes(key)};
}

function wizardRetentionHelpRows(policy) {
  const tr = name => wizardT(`wizard.policyHelp.${name}`);
  if (policy.mode === 'all') return [{label: wizardT('wizard.retentionModeAll'), value: '—', meaning: tr('allRule')}];
  if (policy.mode === 'last') return [{label: wizardT('wizard.retentionModeLast'), value: policy.last, meaning: tr('lastRule')}];
  const rows = ['hourly', 'daily', 'weekly', 'monthly', 'yearly']
    .filter(period => Number(policy[period]) > 0)
    .map(period => ({label: wizardT(`wizard.retention${period[0].toUpperCase()}${period.slice(1)}`),
      value: policy[period], meaning: tr(`${period}Rule`)}));
  if (policy.within) rows.unshift({label: tr('withinRuleLabel'), value: wizardRetentionInterval(policy.within), meaning: tr('withinRule')});
  return rows;
}

function wizardRetentionHelpTable(rows) {
  const tr = name => escHtml(wizardT(`wizard.policyHelp.${name}`));
  return `<div class="wizard-policy-rules"><table><thead><tr><th scope="col">${tr('rule')}</th><th scope="col">${tr('value')}</th><th scope="col">${tr('meaning')}</th></tr></thead><tbody>${rows.map(row =>
    `<tr><th scope="row">${escHtml(row.label)}</th><td>${escHtml(row.value)}</td><td>${escHtml(row.meaning)}</td></tr>`
  ).join('')}</tbody></table></div>`;
}

let wizardPolicyHelpTrigger = null;
function openWizardPolicyHelp(topic, trigger) {
  const modal = document.getElementById('wizard-policy-help-modal');
  const content = wizardPolicyHelpContent(topic);
  if (!modal || !content) return;
  wizardPolicyHelpTrigger = trigger || document.activeElement;
  document.getElementById('wizard-policy-help-title').textContent = content.title;
  document.getElementById('wizard-policy-help-content').innerHTML = content.sections.map(section =>
    `<section class="wizard-policy-help-section${section.warning ? ' status-message warning' : ''}${section.compact ? ' wizard-policy-help-note' : ''}">${section.title ? `<h4>${escHtml(section.title)}</h4>` : ''}${section.rows ? wizardRetentionHelpTable(section.rows) : `<p>${escHtml(section.text)}</p>`}</section>`
  ).join('');
  document.getElementById('wiz-retention-manual-link')?.classList.toggle('hidden', !content.retention);
  wizardUpdateRetentionManualLink();
  modal.classList.remove('hidden');
  document.getElementById('wizard-modal').inert = true;
  modal.querySelector('.modal-body').scrollTop = 0;
  document.getElementById('wizard-policy-help-close-btn').focus({preventScroll: true});
}

function closeWizardPolicyHelp() {
  const modal = document.getElementById('wizard-policy-help-modal');
  if (!modal || modal.classList.contains('hidden')) return;
  modal.classList.add('hidden');
  document.getElementById('wizard-modal').inert = false;
  wizardPolicyHelpTrigger?.focus?.({preventScroll: true});
  wizardPolicyHelpTrigger = null;
}

function bindWizardPolicyHelp() {
  document.querySelectorAll('[data-wiz-policy-help]').forEach(button => {
    button.addEventListener('click', () => openWizardPolicyHelp(button.dataset.wizPolicyHelp, button));
  });
  for (const id of ['wizard-policy-help-close-btn', 'wizard-policy-help-ok-btn']) {
    document.getElementById(id)?.addEventListener('click', closeWizardPolicyHelp);
  }
  const modal = document.getElementById('wizard-policy-help-modal');
  modal?.addEventListener('click', event => { if (event.target === modal) closeWizardPolicyHelp(); });
  modal?.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      closeWizardPolicyHelp();
    } else if (event.key === 'Tab') {
      const controls = [...modal.querySelectorAll('button, a[href]')].filter(el => !el.classList.contains('hidden'));
      const first = controls[0], last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
  });
}

function wizardUpdateRetentionMode(mode) {
  const input = document.getElementById('wiz-retention-mode');
  if (mode) input.value = mode;
  const selected = input?.value || 'tiered';
  for (const value of ['tiered', 'last', 'all']) {
    const radio = document.getElementById(`wiz-retention-${value}`);
    if (radio) radio.checked = value === selected;
    const panel = document.getElementById(`wiz-retention-${value}-fields`);
    panel?.classList.toggle('hidden', value !== selected);
    panel?.querySelectorAll('input, select').forEach(el => { el.disabled = value !== selected; });
  }
  wizardClearError(6);
}

function wizardRetentionInterval(value) {
  const match = String(value).match(/^([0-9]+)([Hdwmy])$/);
  const units = {H: 'unitHours', d: 'unitDays', w: 'unitWeeks', m: 'unitMonths', y: 'unitYears'};
  return match ? `${match[1]} ${wizardT(`wizard.${units[match[2]]}`)}` : value;
}

function wizardRetentionSummary(policy = {}) {
  if (policy.mode === 'all') return wizardT('wizard.retentionAllSummary');
  if (policy.mode === 'last') return wizardT('wizard.retentionLastSummary', {count: policy.last});
  const parts = ['hourly', 'daily', 'weekly', 'monthly', 'yearly']
    .filter(period => Number(policy[period]) > 0)
    .map(period => `${wizardT(`wizard.retention${period[0].toUpperCase()}${period.slice(1)}`)}: ${policy[period]}`);
  if (policy.within) {
    parts.push(wizardT('wizard.retentionWithinSummary', {count: wizardRetentionInterval(policy.within)}));
  }
  return parts.join(' · ');
}

function wizardMarkerNames() {
  return [...new Set((document.getElementById('wiz-exclude-markers')?.value || '').split(/\r?\n/).map(v => v.trim()).filter(Boolean))];
}

function wizardFilePayload() {
  if (!wizardState.excludeFile) return null;
  const {pending, ...file} = wizardState.excludeFile;
  if (!pending) delete file.content_b64;
  return file;
}

function wizardRenderExclusions() {
  const file = wizardState.excludeFile;
  const count = wizardMarkerNames().length;
  const summary = document.getElementById('wiz-exclusions-summary');
  if (summary) summary.textContent = file || count ? wizardT('wizard.exclusionSummary', {markers: count, files: file ? 1 : 0}) : wizardT('wizard.exclusionNone');
  const info = document.getElementById('wiz-exclude-file-info');
  if (info) info.innerHTML = file ? `<strong>${escHtml(file.original_name)}</strong><br>${escHtml(`${file.size || 0} Bytes`)} · ${escHtml(file.pending ? wizardT('wizard.exclusionFilePending') : wizardT('wizard.exclusionFileSaved', {date: file.imported_at ? new Date(file.imported_at).toLocaleString() : '—'}))}${file.sha256 ? `<br><code>SHA-256: ${escHtml(file.sha256)}</code>` : ''}` : '';
  document.getElementById('wiz-exclude-file-download')?.classList.toggle('hidden', !file?.content_b64);
  document.getElementById('wiz-exclude-file-remove')?.classList.toggle('hidden', !file);
}

async function wizardUploadExclusionFile(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  try {
    if (!file.size || file.size > 65536) throw new Error('size');
    const bytes = new Uint8Array(await file.arrayBuffer());
    const text = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes);
    if (text.startsWith('\ufeff') || text.includes('\0') || text.split(/\r?\n/).some(line => new TextEncoder().encode(line).length > 4096)) throw new Error('encoding');
    let binary = '';
    for (const byte of bytes) binary += String.fromCharCode(byte);
    wizardState.excludeFile = {original_name: file.name, size: bytes.length, content_b64: btoa(binary), pending: true};
    wizardState.excludeFileError = false;
    wizardRenderExclusions();
    wizardClearError(3);
  } catch (_) {
    _wizardShowError(3, wizardT('wizard.exclusionInvalid'));
  } finally { event.target.value = ''; }
}

function wizardDownloadExclusionFile() {
  const file = wizardState.excludeFile;
  if (!file?.content_b64) return;
  const bytes = Uint8Array.from(atob(file.content_b64), c => c.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([bytes], {type: 'text/plain;charset=utf-8'}));
  const link = document.createElement('a'); link.href = url; link.download = file.original_name;
  link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function wizardRemoveExclusionFile() {
  if (!wizardState.excludeFile || !window.confirm(wizardT('wizard.confirmRemoveExclusionFile'))) return;
  wizardState.excludeFile = null;
  wizardState.excludeFileError = false;
  wizardRenderExclusions();
  wizardClearError(3);
}

/** Load admin-managed script choices before editing a job; failures block saving. */
async function wizardLoadScripts(request = wizardState.jobIdRequest) {
  try {
    const response = await fetch('/api/settings/scripts');
    if (!response.ok) throw new Error(String(response.status));
    const data = await response.json();
    if (request !== wizardState.jobIdRequest) return;
    wizardState.scripts = data.scripts || [];
    wizardState.hooksLoaded = true;
    wizardApplyHooks({});
  } catch (_) {
    if (request !== wizardState.jobIdRequest) return;
    wizardState.hooksLoaded = false;
    _wizardShowError(9, wizardT('wizard.scriptsLoadError'));
  }
}

/** Populate script references, retaining missing selections so saving cannot silently clear them. */
function wizardApplyHooks(hooks) {
  for (const phase of ['pre', 'post']) {
    const select = document.getElementById(`wiz-${phase}-script`);
    if (!select) continue;
    const selected = hooks[phase] || '';
    const rows = [...(wizardState.scripts || [])];
    if (selected && !rows.some(row => row.id === selected)) rows.push({id: selected, name: wizardT('wizard.scriptMissing')});
    select.innerHTML = `<option value="">${escHtml(wizardT('wizard.none'))}</option>` + rows.map(row =>
      `<option value="${escHtml(row.id)}">${escHtml(row.name)}</option>`).join('');
    select.value = selected;
  }
  const condition = document.getElementById('wiz-post-when');
  if (condition) condition.value = hooks.post_when || 'success';
}
