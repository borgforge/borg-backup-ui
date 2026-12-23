'use strict';

(function initAppBindingsComponent() {
  window.BBUI = window.BBUI || {};
  window.BBUI.components = window.BBUI.components || {};
  const core = () => window.BBUI?.core;
  const theme = () => window.BBUI?.components?.theme;
  const logViewer = () => window.BBUI?.components?.logViewer;
  const t = (key) => window.BBUI?.components?.i18n?.t?.(key) || key;
  let roleUiObserver = null;

  function _updateCurrentUserLabel() {
    const el = document.getElementById('auth-current-user');
    if (!el) return;
    const username = String(el.dataset.username || '').trim();
    const role = String(el.dataset.role || '').trim();
    el.textContent = username
      ? `${t('settings.users.signedIn')} ${username}${role ? ` (${role})` : ''}`
      : '';
  }

  function _currentRole() {
    return String(core()?.getCurrentRole?.() || 'viewer').toLowerCase();
  }

  function _isViewer() {
    return _currentRole() === 'viewer';
  }

  function _isAdmin() {
    return _currentRole() === 'admin';
  }

  function _setHidden(selector, hidden) {
    document.querySelectorAll(selector).forEach((el) => {
      el.style.display = hidden ? 'none' : '';
    });
  }

  function _setDisabled(selector, disabled, title = '') {
    document.querySelectorAll(selector).forEach((el) => {
      el.disabled = !!disabled;
      if (disabled && title) el.title = title;
      if (!disabled && el.dataset?.roleGateTitle && el.title === el.dataset.roleGateTitle) {
        el.title = '';
      }
      if (disabled && title && el.dataset) el.dataset.roleGateTitle = title;
    });
  }

  /** Apply client-side role and maintenance affordances to the current DOM. */
  function applyRoleUiGates() {
    const role = _currentRole();
    const isViewer = role === 'viewer';
    const canSettings = _isAdmin();
    const maintenance = !!core()?.isStartupMaintenanceMode?.();
    const maintenanceTitle = t('maintenanceMode.settingsReadOnly');
    const settingsNav = document.querySelector('.nav-item[data-page="settings"]');
    if (settingsNav) settingsNav.style.display = canSettings ? '' : 'none';
    _setHidden('.nav-item[data-page="restore"]', !core()?.canBrowseArchives?.());
    _setHidden('#sidebar-system-health', !canSettings);
    const signedIn = !!document.getElementById('auth-current-user')?.dataset.username;
    document.getElementById('auth-own-actions')?.classList.toggle('hidden', !signedIn || maintenance);

    const viewerHint = t('permissions.viewerReadOnly');
    _setHidden('#jobs-new-btn, #jobs-empty-create-btn', isViewer);
    _setHidden('[data-jobs-action="start-job"]', isViewer);
    _setHidden('[data-jobs-action="toggle-menu"]', isViewer);
    _setHidden('[data-jobs-action="open-wizard"]', isViewer);

    _setHidden('[data-storage-action="repository-maintenance"]', isViewer);
    _setHidden('#storage-add-repository-btn', !canSettings);

    _setHidden('#rt-run-btn', isViewer);
    _setHidden('#restore-start-btn', isViewer);

    _setDisabled('#restore-confirm-check', isViewer, viewerHint);
    _setDisabled('#restore-target-path, #restore-conflict-mode, #restore-dry-run, #restore-preserve-owner', isViewer, viewerHint);
    _setDisabled(
      '#settings-save-btn',
      !_isAdmin() || maintenance,
      maintenance ? maintenanceTitle : t('permissions.adminSettingsOnly')
    );
    document.querySelectorAll('#page-settings [data-settings-action]').forEach((el) => {
      const allowed = String(el.dataset.settingsAction || '') === 'export-support-bundle';
      if (maintenance && !allowed) {
        el.disabled = true;
        el.title = maintenanceTitle;
        el.dataset.maintenanceGate = 'true';
      } else if (el.dataset.maintenanceGate === 'true') {
        el.disabled = false;
        el.title = '';
        delete el.dataset.maintenanceGate;
      }
    });
  }

  function _startRoleUiObserver() {
    if (roleUiObserver) return;
    const root = document.getElementById('app-layout') || document.body;
    if (!root) return;
    roleUiObserver = new MutationObserver(() => applyRoleUiGates());
    roleUiObserver.observe(root, { childList: true, subtree: true });
  }

  /** Register navigation handlers, including the unsaved-settings leave guard. */
  function bindCoreNavigation() {
    document.addEventListener('click', (event) => {
      const coreLink = event.target.closest('[data-core-action="goto-settings"]');
      if (coreLink) {
        event.preventDefault();
        core()?.navigate?.('settings');
      }
    });

    document.querySelectorAll('.nav-item[data-page]').forEach((el) => {
      el.addEventListener('click', async () => {
        if (el.classList.contains('maintenance-disabled')) return;
        const target = el.getAttribute('data-page');
        const current = core()?.getCurrentPage?.() || '';
        if (current === 'jobs' && target !== 'jobs' && (await window.BBUI?.jobGroups?.canLeave?.()) === false) return;
        if (current === 'settings' && target !== 'settings' && typeof window.canLeaveSettingsPage === 'function') {
          const ok = await window.canLeaveSettingsPage();
          if (!ok) return;
        }
        core()?.navigate?.(target);
      });
    });
  }

  /** Register delegated and direct handlers for the application's main views. */
  function bindMainActions() {
    document.getElementById('mobile-backdrop')?.addEventListener('click', () => core()?.closeMobileNav?.());
    document.getElementById('mobile-nav-toggle-btn')?.addEventListener('click', () => core()?.toggleMobileNav?.());
    document.getElementById('refresh-btn')?.addEventListener('click', refreshStatus);
    document.getElementById('dashboard-setup-actions')?.addEventListener('click', (event) => window.BBUI?.setupWizard?.handleAction?.(event));
    document.getElementById('jobs-refresh-btn')?.addEventListener('click', refreshJobs);
    document.getElementById('jobs-new-btn')?.addEventListener('click', openWizard);
    document.getElementById('jobs-grid')?.addEventListener('click', onJobsGridClick);
    document.getElementById('jobs-log-clear-btn')?.addEventListener('click', clearLog);
    document.getElementById('jobs-log-close-btn')?.addEventListener('click', closeLogPanel);
    document.getElementById('jobs-log-scroll-end-btn')?.addEventListener('click', scrollLogToBottom);
    document.getElementById('history-refresh-btn')?.addEventListener('click', refreshHistory);
    document.getElementById('history-content')?.addEventListener('click', onHistoryContentClick);
    document.getElementById('storage-refresh-btn')?.addEventListener('click', refreshStorage);
    document.getElementById('storage-add-repository-btn')?.addEventListener('click', openRepositoryManager);
    document.getElementById('storage-location-list')?.addEventListener('click', onStorageLocationClick);
    document.getElementById('storage-content')?.addEventListener('click', onStorageContentClick);
    document.getElementById('storage-content')?.addEventListener('change', onStorageContentChange);
    document.getElementById('storage-content')?.addEventListener('submit', onStorageArchivePathSubmit);
    document.getElementById('storage-maintenance-confirm-close-btn')?.addEventListener('click', () => closeStorageMaintenanceConfirm(false));
    document.getElementById('storage-maintenance-confirm-cancel-btn')?.addEventListener('click', () => closeStorageMaintenanceConfirm(false));
    document.getElementById('storage-maintenance-confirm-start-btn')?.addEventListener('click', () => closeStorageMaintenanceConfirm(true));
    document.getElementById('storage-maintenance-confirm-info')?.addEventListener('change', (event) => {
      if (event.target?.id === 'storage-maintenance-retention-job') updateStorageMaintenanceRetentionPreview();
    });
    document.getElementById('repository-archive-delete-close-btn')?.addEventListener('click', closeRepositoryArchiveDelete);
    document.getElementById('repository-archive-delete-cancel-btn')?.addEventListener('click', closeRepositoryArchiveDelete);
    document.getElementById('repository-archive-delete-confirm-btn')?.addEventListener('click', confirmRepositoryArchiveDelete);
    document.getElementById('repository-archive-delete-phrase-input')?.addEventListener('input', updateRepositoryArchiveDeleteConfirmation);
    document.getElementById('repository-lifecycle-close-btn')?.addEventListener('click', closeRepositoryLifecycle);
    document.getElementById('repository-lifecycle-cancel-btn')?.addEventListener('click', closeRepositoryLifecycle);
    document.getElementById('repository-lifecycle-confirm-btn')?.addEventListener('click', confirmRepositoryLifecycle);
    document.getElementById('repository-lifecycle-name-input')?.addEventListener('input', updateRepositoryLifecycleConfirmation);
    document.getElementById('repository-lifecycle-phrase-input')?.addEventListener('input', updateRepositoryLifecycleConfirmation);
    document.getElementById('history-filter-type')?.addEventListener('change', applyHistoryFilters);
    document.getElementById('history-filter-location')?.addEventListener('change', applyHistoryFilters);
    document.getElementById('history-filter-status')?.addEventListener('change', applyHistoryFilters);
    document.getElementById('bericht-job-sel')?.addEventListener('change', berichtLoad);
    document.getElementById('bericht-borginfo-btn')?.addEventListener('click', berichtLoadBorgInfo);
    document.getElementById('restore-job-sel')?.addEventListener('change', event => restoreSelectJob(event.target.value));
    document.getElementById('restore-archive-filter-mode')?.addEventListener('change', restoreChangeArchiveFilter);
    document.getElementById('restore-archive-filter-pattern')?.addEventListener('input', restoreEditArchiveFilter);
    document.getElementById('restore-archive-filter-apply')?.addEventListener('click', restoreApplyArchiveFilter);
    document.getElementById('restore-archive-filter-pattern')?.addEventListener('keydown', event => {
      if (event.key === 'Enter') { event.preventDefault(); restoreApplyArchiveFilter(); }
    });
    document.getElementById('restore-archive-sel')?.addEventListener('change', () => restoreBrowse(''));
    document.getElementById('restore-wizard')?.addEventListener('click', onRestoreRedesignClick);
    document.getElementById('restore-browser')?.addEventListener('click', onRestoreBrowserClick);
    document.getElementById('restore-selected-list')?.addEventListener('click', onRestoreBrowserClick);
    document.getElementById('restore-selection-filter')?.addEventListener('input', _restoreRenderSelectedBox);
    document.getElementById('restore-open-path')?.addEventListener('click', restoreOpenPath);
    document.getElementById('restore-archive-path')?.addEventListener('keydown', event => {
      if (event.key === 'Enter') { event.preventDefault(); restoreOpenPath(); }
    });
    document.getElementById('restore-folder-filter')?.addEventListener('input', restoreFilterFolder);
    document.getElementById('restore-start-btn')?.addEventListener('click', restoreStart);
    document.getElementById('restore-runs-refresh-btn')?.addEventListener('click', restoreLoadRuns);
    document.getElementById('restore-runs-content')?.addEventListener('click', onRestoreRunsClick);
    document.getElementById('restore-history-refresh-btn')?.addEventListener('click', restoreLoadHistory);
    document.getElementById('restore-history-content')?.addEventListener('click', onRestoreHistoryClick);
    document.getElementById('restore-view-wizard-btn')?.addEventListener('click', () => restoreSwitchView('wizard'));
    document.getElementById('restore-view-history-btn')?.addEventListener('click', () => restoreSwitchView('history'));
    document.getElementById('restore-step-next-btn')?.addEventListener('click', restoreStepNext);
    document.getElementById('restore-step-back-btn')?.addEventListener('click', restoreStepBack);
    document.getElementById('restore-clear-selection-btn')?.addEventListener('click', restoreClearSelection);
    document.getElementById('restore-confirm-check')?.addEventListener('change', restoreUpdateConfirmState);
    document.getElementById('restore-target-path')?.addEventListener('input', restoreTargetInputChanged);
    document.getElementById('restore-conflict-mode')?.addEventListener('change', restorePrecheckInputsChanged);
    document.getElementById('restore-dry-run')?.addEventListener('change', restorePrecheckInputsChanged);
    document.getElementById('restore-confirm-close-btn')?.addEventListener('click', () => closeRestoreConfirmModal(false));
    document.getElementById('restore-confirm-cancel-btn')?.addEventListener('click', () => closeRestoreConfirmModal(false));
    document.getElementById('restore-confirm-start-btn')?.addEventListener('click', () => closeRestoreConfirmModal(true));
    document.getElementById('restore-download-confirm-close-btn')?.addEventListener('click', () => closeRestoreDownloadConfirmModal(false));
    document.getElementById('restore-download-confirm-cancel-btn')?.addEventListener('click', () => closeRestoreDownloadConfirmModal(false));
    document.getElementById('restore-download-confirm-start-btn')?.addEventListener('click', () => closeRestoreDownloadConfirmModal(true));
    document.getElementById('restore-download-confirm-modal')?.addEventListener('click', (event) => {
      if (event.target === event.currentTarget) closeRestoreDownloadConfirmModal(false);
    });
    document.getElementById('restore-history-delete-confirm-close-btn')?.addEventListener('click', () => closeRestoreHistoryDeleteConfirmModal(false));
    document.getElementById('restore-history-delete-confirm-cancel-btn')?.addEventListener('click', () => closeRestoreHistoryDeleteConfirmModal(false));
    document.getElementById('restore-history-delete-confirm-delete-btn')?.addEventListener('click', () => closeRestoreHistoryDeleteConfirmModal(true));
    document.getElementById('restore-history-delete-confirm-modal')?.addEventListener('click', (event) => {
      if (event.target === event.currentTarget) closeRestoreHistoryDeleteConfirmModal(false);
    });
    document.getElementById('restore-tests-refresh-btn')?.addEventListener('click', refreshRestoreTests);
    document.getElementById('rt-run-btn')?.addEventListener('click', runRestoreTestNow);
    document.getElementById('rt-log-close-btn')?.addEventListener('click', closeRTLogPanel);
    document.getElementById('restore-tests-plan-content')?.addEventListener('click', onRestoreTestsContentClick);
    document.getElementById('restore-tests-plan-content')?.addEventListener('click', onRestoreTestsPlanClick);
    document.getElementById('restore-tests-plan-content')?.addEventListener('change', onRTJobReportChange);
    document.getElementById('settings-save-btn')?.addEventListener('click', saveSettings);
    document.getElementById('help-refresh-btn')?.addEventListener('click', helpInit);
    document.getElementById('help-search-input')?.addEventListener('input', (event) => helpFilter(event.target.value));
    document.getElementById('help-search-clear-btn')?.addEventListener('click', helpClearSearch);
    document.querySelectorAll('[data-help-view]').forEach((button) => {
      button.addEventListener('click', () => helpSetView(button.dataset.helpView));
    });
    document.getElementById('settings-content')?.addEventListener('click', onSettingsContentClick);
    document.getElementById('settings-content')?.addEventListener('change', (event) => {
      const sel = event.target.closest('#ui-theme-select');
      if (sel) theme()?.applyThemePreference?.(sel.value, true);
    });
    document.querySelectorAll('[data-theme-choice]').forEach((button) => {
      button.addEventListener('click', () => {
        const choice = String(button.dataset.themeChoice || '');
        if (choice === 'light' || choice === 'dark') theme()?.applyThemePreference?.(choice, true);
      });
    });
    document.getElementById('log-viewer-close-btn')?.addEventListener('click', () => logViewer()?.close?.());
    document.getElementById('repository-manager-close-btn')?.addEventListener('click', closeRepositoryManager);
    document.getElementById('repository-manager-cancel-btn')?.addEventListener('click', closeRepositoryManager);
    document.getElementById('repository-manager-back-btn')?.addEventListener('click', repositoryManagerBack);
    document.getElementById('repository-manager-next-btn')?.addEventListener('click', repositoryManagerNext);
    document.getElementById('repository-manager-save-btn')?.addEventListener('click', saveRepositoryManager);
    document.getElementById('repository-manager-action')?.addEventListener('change', repositoryManagerSyncFields);
    document.getElementById('repository-manager-storage')?.addEventListener('change', repositoryManagerSyncFields);
    document.getElementById('repository-manager-encryption')?.addEventListener('change', repositoryManagerSyncFields);
    document.getElementById('repository-manager-display-name')?.addEventListener('input', repositoryManagerUpdateSummary);
    document.getElementById('repository-manager-relative-path')?.addEventListener('input', repositoryManagerPathInputChanged);
    document.getElementById('repository-manager-relative-path')?.addEventListener('focus', repositoryManagerOpenBrowser);
    document.getElementById('repository-manager-browser-btn')?.addEventListener('click', () => repositoryManagerLoadBrowser(repositoryManagerBrowserStartPath()));
    document.getElementById('repository-manager-browser-up-btn')?.addEventListener('click', repositoryManagerBrowserUp);
    document.getElementById('repository-manager-browser-refresh-btn')?.addEventListener('click', () => repositoryManagerLoadBrowser(repositoryManagerState.browserPath || ''));
    document.getElementById('repository-manager-browser-list')?.addEventListener('click', repositoryManagerBrowserClick);
    document.getElementById('repository-manager-passphrase')?.addEventListener('input', repositoryManagerUpdateSummary);
    document.getElementById('setup-wizard-modal')?.addEventListener('click', (event) => {
      if (event.target === event.currentTarget) return;
      window.BBUI?.setupWizard?.handleAction?.(event);
    });
    document.getElementById('storage-deploy-close-btn')?.addEventListener('click', closeStorageDeployModal);
    document.getElementById('storage-deploy-ok-btn')?.addEventListener('click', closeStorageDeployModal);
    document.getElementById('storage-deploy-send-btn')?.addEventListener('click', storageDeploySendInput);
    document.getElementById('storage-deploy-cancel-btn')?.addEventListener('click', storageDeployCancel);
    document.getElementById('storage-deploy-input')?.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        storageDeploySendInput();
      }
    });
    document.getElementById('auth-password-btn')?.addEventListener('click', () => {
      core()?.closeMobileNav?.();
      changeOwnPasswordFromSettings('auth-feedback', document.getElementById('auth-current-user')?.dataset.username);
    });
    document.getElementById('auth-own-sessions-btn')?.addEventListener('click', () => {
      core()?.closeMobileNav?.();
      logoutOwnSessionsFromSettings('auth-feedback');
    });
    document.getElementById('auth-logout-btn')?.addEventListener('click', async () => {
      core()?.closeMobileNav?.();
      try {
        const response = await fetch('/api/auth/logout', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
        if (!response.ok || !(await response.json()).ok) {
          showMsg('auth-feedback', 'error', t('sidebar.logoutFailed'));
          return;
        }
      } catch (_) {
        showMsg('auth-feedback', 'error', t('sidebar.logoutFailed'));
        return;
      }
      window.BBUI?.resourceMonitor?.stop();
      window.location.href = '/login';
    });

    document.addEventListener('click', (event) => {
      if (!_isViewer()) return;
      const blocked = event.target.closest([
        '[data-jobs-action="start-job"]',
        '[data-jobs-action="open-wizard"]',
        '[data-jobs-action="toggle-menu"]',
        '[data-storage-action="repository-maintenance"]',
        '#rt-run-btn',
        '#restore-start-btn',
        '#settings-save-btn',
      ].join(','));
      if (!blocked) return;
      event.preventDefault();
      event.stopPropagation();
      if (typeof showMsg === 'function') {
        showMsg('jobs-message', 'warning', t('permissions.viewerActionDenied'));
      }
    }, true);
  }

  function bindWizardActions() {
    document.getElementById('wizard-close-btn')?.addEventListener('click', closeWizard);
    document.getElementById('wizard-back-btn')?.addEventListener('click', wizardBack);
    document.getElementById('wizard-cancel-btn')?.addEventListener('click', closeWizard);
    document.getElementById('wizard-next-btn')?.addEventListener('click', wizardNext);
    document.getElementById('wizard-save-btn')?.addEventListener('click', saveWizardJob);
    document.getElementById('wiz-job-name')?.addEventListener('input', () => wizardClearError(1));
    document.getElementById('wiz-archive-prefix')?.addEventListener('input', () => {
      wizardAutoFill();
      wizardRenderArchivePrefixSummary();
      wizardClearError(1);
    });
    document.getElementById('wiz-location')?.addEventListener('change', wizardAutoFill);
    document.getElementById('wiz-upload-enabled')?.addEventListener('change', wizardUpdateUploadLimit);
    document.getElementById('wiz-upload-value')?.addEventListener('input', wizardUpdateUploadLimit);
    document.getElementById('wiz-upload-unit')?.addEventListener('change', wizardUpdateUploadLimit);
    document.getElementById('wiz-storage-key')?.addEventListener('change', wizardStorageTargetChanged);
    document.getElementById('wiz-repository-key')?.addEventListener('change', wizardApplySelectedRepository);
    document.getElementById('wiz-icon')?.addEventListener('change', wizardUpdateIconPreview);
    document.getElementById('wiz-icon-color')?.addEventListener('change', wizardUpdateIconPreview);
    document.getElementById('wiz-source-paths')?.addEventListener('input', () => wizardClearError(2));
    document.getElementById('wiz-source-path-input')?.addEventListener('input', wizardSourcePathInputChanged);
    document.getElementById('wiz-source-path-input')?.addEventListener('keydown', wizardSourcePathKeydown);
    document.getElementById('wiz-source-path-list')?.addEventListener('click', wizardSourcePathsClick);
    document.getElementById('wiz-source-tabs')?.addEventListener('click', wizardSourceTabEvent);
    document.getElementById('wiz-source-tabs')?.addEventListener('keydown', wizardSourceTabEvent);
    document.getElementById('wiz-databases')?.addEventListener('change', wizardUpdateDatabaseCount);
    document.getElementById('wiz-source-path-suggest')?.addEventListener('click', wizardSourcePathsClick);
    document.getElementById('wiz-exclude-path-input')?.addEventListener('input', wizardExcludePathInputChanged);
    document.getElementById('wiz-exclude-path-input')?.addEventListener('keydown', wizardExcludePathKeydown);
    document.getElementById('wiz-exclude-path-list')?.addEventListener('click', wizardExcludePathsClick);
    document.getElementById('wiz-exclude-path-suggest')?.addEventListener('click', wizardExcludePathsClick);
    document.querySelectorAll('[name="wiz-retention-choice"]').forEach(radio => radio.addEventListener('change', () => wizardUpdateRetentionMode(radio.value)));
    document.getElementById('wiz-exclude-markers')?.addEventListener('input', wizardRenderExclusions);
    document.getElementById('wiz-exclude-file')?.addEventListener('change', wizardUploadExclusionFile);
    document.getElementById('wiz-exclude-file-download')?.addEventListener('click', wizardDownloadExclusionFile);
    document.getElementById('wiz-exclude-file-remove')?.addEventListener('click', wizardRemoveExclusionFile);
    bindWizardPolicyHelp();
    ['hourly', 'daily', 'weekly', 'monthly', 'yearly', 'last', 'within-count', 'within-unit'].forEach((period) => {
      document.getElementById(`wiz-keep-${period}`)?.addEventListener('input', () => wizardClearError(6));
    });
    document.getElementById('wiz-description-help-btn')?.addEventListener('click', openWizardDescriptionHelp);
    document.getElementById('wizard-help-close-btn')?.addEventListener('click', closeWizardDescriptionHelp);
    document.getElementById('wizard-help-ok-btn')?.addEventListener('click', closeWizardDescriptionHelp);
    document.getElementById('wiz-sched-enabled')?.addEventListener('change', wizardSchedulePreview);
    document.getElementById('wiz-sched-hour')?.addEventListener('input', wizardSchedulePreview);
    document.getElementById('wiz-sched-minute')?.addEventListener('input', wizardSchedulePreview);
    document.getElementById('wiz-sched-dom')?.addEventListener('input', wizardSchedulePreview);
    document.getElementById('wiz-sched-cron-custom')?.addEventListener('input', wizardSchedulePreview);
    document.querySelectorAll('[data-wiz-freq]')?.forEach((el) => {
      el.addEventListener('click', () => wizardScheduleFreq(el.dataset.wizFreq));
    });
    document.querySelectorAll('[data-wiz-dow]')?.forEach((el) => {
      el.addEventListener('click', () => wizardScheduleSelectDow(parseInt(el.dataset.wizDow, 10)));
    });
  }

  function registerCoreActions() {
    const c = core();
    if (!c?.setAction) return;
    c.setAction('refreshStatus', typeof refreshStatus === 'function' ? refreshStatus : null);
    c.setAction('refreshJobs', typeof refreshJobs === 'function' ? refreshJobs : null);
    c.setAction('startJobsPolling', typeof startJobsPolling === 'function' ? startJobsPolling : null);
    c.setAction('stopJobsPolling', typeof stopJobsPolling === 'function' ? stopJobsPolling : null);
    c.setAction('restoreInit', typeof restoreInit === 'function' ? restoreInit : null);
    c.setAction('refreshRestoreTests', typeof refreshRestoreTests === 'function' ? refreshRestoreTests : null);
    c.setAction('updateRTScheduleBtn', typeof _updateRTScheduleBtn === 'function' ? _updateRTScheduleBtn : null);
    c.setAction('stopRTPolling', typeof stopRTPolling === 'function' ? stopRTPolling : null);
    c.setAction('refreshStorage', typeof refreshStorage === 'function' ? refreshStorage : null);
    c.setAction('berichtInit', typeof berichtInit === 'function' ? berichtInit : null);
    c.setAction('stopSmbMountStatusWatch', typeof stopSmbMountStatusWatch === 'function' ? stopSmbMountStatusWatch : null);
    c.setAction('refreshSettings', typeof refreshSettings === 'function' ? refreshSettings : null);
    c.setAction('refreshHistory', typeof refreshHistory === 'function' ? refreshHistory : null);
    c.setAction('helpInit', typeof helpInit === 'function' ? helpInit : null);
  }

  function registerModalActions() {
    const m = window.BBUI?.components?.modal;
    if (!m?.setAction) return;
    m.setAction('closeConfirmModal', typeof closeModal === 'function' ? closeModal : null);
    m.setAction('confirmPrimaryAction', typeof confirmModalPrimaryAction === 'function' ? confirmModalPrimaryAction : null);
    m.setAction('confirmInputChanged', typeof checkDeleteConfirmInput === 'function' ? checkDeleteConfirmInput : null);
    m.setAction('closeScheduleModal', typeof closeScheduleModal === 'function' ? closeScheduleModal : null);
    m.setAction('closeWizardPolicyHelp', typeof closeWizardPolicyHelp === 'function' ? closeWizardPolicyHelp : null);
    m.setAction('closeWizardHelpModal', typeof closeWizardDescriptionHelp === 'function' ? closeWizardDescriptionHelp : null);
    m.setAction('closeRepositoryManager', typeof closeRepositoryManager === 'function' ? closeRepositoryManager : null);
    m.setAction('closeStorageDeployModal', typeof closeStorageDeployModal === 'function' ? closeStorageDeployModal : null);
    m.setAction('closeStorageMaintenanceConfirm', typeof closeStorageMaintenanceConfirm === 'function' ? closeStorageMaintenanceConfirm : null);
    m.setAction('closeRepositoryArchiveDelete', typeof closeRepositoryArchiveDelete === 'function' ? closeRepositoryArchiveDelete : null);
    m.setAction('closeRepositoryLifecycle', typeof closeRepositoryLifecycle === 'function' ? closeRepositoryLifecycle : null);
    m.setAction('closeWizard', typeof closeWizard === 'function' ? closeWizard : null);
    m.setAction('closeSetupWizard', window.BBUI?.setupWizard?.close || null);
  }

  /**
   * Resolve the account before enabling setup requests or choosing a maintenance page.
   * @returns {Promise<void>} Applies viewer controls if the account request fails.
   */
  async function loadCurrentUser() {
    const auth = await fetch('/api/auth/status').then(r => r.ok ? r.json() : null).catch(() => null);
    const role = String(auth?.current_role || 'viewer').trim().toLowerCase();
    core()?.setCurrentRole?.(role);
    const el = document.getElementById('auth-current-user');
    if (el) {
      el.dataset.username = String(auth?.current_user || '').trim();
      el.dataset.role = role;
      _updateCurrentUserLabel();
    }
    applyRoleUiGates();
  }

  function runStartup() {
    const versionRequest = fetch('/api/version').then(r => r.ok ? r.json() : null).catch(() => null);
    Promise.all([versionRequest, loadCurrentUser()]).then(async ([v]) => {
      if (v) {
        _applyVersionInfo(v.version, v.author, v.borg_version, v.contact_email, v.repository_url);
        core()?.renderStartupMaintenanceBanner?.(v.startup_state || {});
        applyRoleUiGates();
      }
      core()?.updateSidebarSystemHealth?.(true);
      if (core()?.isStartupMaintenanceMode?.()) {
        const target = _isAdmin() ? 'settings' : 'hilfe';
        if (core()?.getCurrentPage?.() !== target) core()?.navigate?.(target);
        return;
      }
      const setupStatus = await core()?.updateDataDirWarning?.({ deferMissingWarning: true });
      if (setupStatus && core()?.isSetupRequired?.()) {
        core()?.navigate?.('settings');
        if (setupStatus.global_data_dir_set === false) {
          window.BBUI?.setupWizard?.open?.(setupStatus);
        } else {
          showMsg(
            'settings-message',
            'warning',
            window.BBUI?.components?.i18n?.t?.('settings.setup.configIncomplete') || ''
          );
        }
        return;
      }
      refreshStatus();
      if (setupStatus) window.BBUI?.setupWizard?.maybeOpen?.(false);
      scheduleAutoRefresh();
    }).catch(() => {});
    updateClock();
    _startRoleUiObserver();
    applyRoleUiGates();
    setInterval(updateClock, 1000);
    setInterval(() => core()?.updateSidebarSystemHealth?.(), 60_000);

    const logEl = document.getElementById('log-output');
    if (logEl) logEl.addEventListener('scroll', () => checkScrollHint(logEl));

    window.BBUI?.components?.modal?.init?.();
    window.BBUI?.components?.scheduleModal?.init?.();
  }

  function init() {
    theme()?.initThemePreference?.();
    registerCoreActions();
    registerModalActions();
    bindCoreNavigation();
    bindMainActions();
    bindWizardActions();
    window.addEventListener('bbui:language-changed', () => {
      _updateCurrentUserLabel();
      applyRoleUiGates();
    });
    runStartup();
  }

  window.BBUI.components.appBindings = { init };
})();
