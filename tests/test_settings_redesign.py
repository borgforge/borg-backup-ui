from pathlib import Path
import json
import re

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_settings_redesign_styles_load_after_shared_surfaces() -> None:
    html = _read("ui/index.html")
    assert html.index("/ui/remaining-ui-redesign.css") < html.index(
        "/ui/settings-redesign.css"
    )


def test_settings_keeps_all_areas_in_grouped_side_menu() -> None:
    script = _read("ui/js/pages/settings.js")
    for key in (
        "general",
        "users",
        "about",
        "notifications",
        "backup",
        "restore",
        "usb",
        "smb",
        "storagebox",
        "repository",
        "transfer",
        "advanced",
        "factory-reset",
    ):
        assert f"key: '{key}'" in script
    for group in ("system", "operations", "storage", "maintenance"):
        assert f"group: '{group}'" in script
    assert "function renderSettingsMenu(tabs)" in script
    assert 'class="settings-redesign-layout"' in script


def test_repository_refresh_controls_are_a_dedicated_settings_area() -> None:
    script = _read("ui/js/pages/settings.js")
    example = _read("runtime/config/backup.conf.example")

    for contract in (
        "key: 'repository'",
        "key: 'repository', label: settingsT('tabs.repository'), group: 'operations'",
        'data-settings-panel="repository"',
        "renderSettingsRepositoryInfoRefresh(data.repository_info_refresh || {})",
        'data-key="REPOSITORY_INFO_REFRESH_ENABLED"',
        'data-key="REPOSITORY_INFO_REFRESH_INTERVAL_HOURS"',
        'data-key="REPOSITORY_INFO_REFRESH_RETRY_HOURS"',
        "class=\"repository-refresh-toggle-row\"",
        "class=\"toggle-switch\"",
        "onRepositoryRefreshEnabledToggle(event)",
        "scheduleRepositoryRefreshStatusReload",
        "settingsState.activeTab !== 'repository'",
        "repositoryRefreshWorker",
        "repositoryRefreshNextRun",
        "enabled ? 'success' : 'info'",
        "const workerState = enabled ? _repositoryRefreshStateLabel(refresh?.worker_state) : settingsT('forms.repositoryRefreshWorkerDisabled')",
        "const runtimeItems = enabled",
        "_renderRepositoryRefreshDetailGroups(details)",
    ):
        assert contract in script
    assert '<label class="form-checkbox-row" style="grid-column:1/-1">\\n          <input type="checkbox" data-key="REPOSITORY_INFO_REFRESH_ENABLED"' not in script
    for key in (
        "REPOSITORY_INFO_REFRESH_ENABLED",
        "REPOSITORY_INFO_REFRESH_INTERVAL_HOURS",
        "REPOSITORY_INFO_REFRESH_RETRY_HOURS",
    ):
        assert f"{key}=" in example


def test_repository_page_shows_disabled_auto_refresh_hint() -> None:
    script = _read("ui/js/pages/storage.js")
    css = _read("ui/remaining-ui-redesign.css")
    de = json.loads(_read("ui/i18n/de.json"))
    en = json.loads(_read("ui/i18n/en.json"))

    assert "repository_info_refresh?.enabled === false" in script
    assert "repositoryInfoAutoRefreshDisabled" in script
    assert "storage-repository-info-disabled" in script
    assert "openRepositoryRefreshSettings" in script
    assert "activateSettingsTab('repository')" in script
    assert "data-storage-action=\"open-repository-refresh-settings\"" in script
    assert ".storage-repository-workspace-status .storage-repository-info-disabled" in css
    assert de["storage"]["repositoryInfoAutoRefreshDisabled"] == "Automatische Aktualisierung aus"
    assert en["storage"]["repositoryInfoAutoRefreshDisabled"] == "Automatic refresh off"


def test_repository_settings_stay_in_single_operations_menu_group() -> None:
    script = _read("ui/js/pages/settings.js")

    restore_index = script.index("key: 'restore'")
    repository_index = script.index("key: 'repository'")
    local_index = script.index("key: 'local'")

    assert restore_index < repository_index < local_index


def test_system_health_uses_minimal_status_icons() -> None:
    script = _read("ui/js/pages/settings.js")
    redesign_css = _read("ui/settings-redesign.css")
    base_css = _read("ui/style.css")

    assert "function settingsStatusIcon(status)" in script
    assert 'neutral: \'<circle cx="12" cy="12" r="8.5"/><path d="M8 12h8"/>\'' in script
    assert 'success: \'<circle cx="12" cy="12" r="8.5"/><path d="m8.5 12.5 2.2 2.2 4.8-5.4"/>\'' in script
    assert 'warning: \'<path d="M10.3 4.4a2 2 0 0 1 3.4 0l7.4 12.8a2 2 0 0 1-1.7 3H4.6a2 2 0 0 1-1.7-3z"/>' in script
    assert 'error: \'<circle cx="12" cy="12" r="8.5"/><path d="m9 9 6 6"/><path d="m15 9-6 6"/>\'' in script
    assert 'class="system-health-overview ${overallOk ? \'ok\' : \'bad\'} status-${overviewStatus}"' in script
    assert '<span class="system-health-overview-mark">${settingsStatusIcon(overviewStatus)}</span>' in script
    assert '<span class="system-health-state">${settingsStatusIcon(ok ? \'success\' : \'error\')}</span>' in script
    assert '<span class="system-health-state">${settingsStatusIcon(\'neutral\')}</span>' in script
    assert "overallOk ? '\\u2713' : '!'" not in script
    assert "const icon = (ok) => ok ? '\\u2713' : '\\u2717'" not in script
    assert ".system-health-overview.status-warning .system-health-overview-mark" in redesign_css
    assert ".system-health-overview.status-error .system-health-overview-mark" in redesign_css
    assert ".system-health-overview-mark svg" in redesign_css
    assert "background: var(--ui-state-success-fg);" not in redesign_css
    assert ".system-health-state svg" in base_css


def test_notifications_are_a_dedicated_settings_area_with_apprise_profiles() -> None:
    script = _read("ui/js/pages/settings.js")
    css = _read("ui/settings-redesign.css")
    for contract in (
        "key: 'notifications'",
        'data-settings-panel="notifications"',
        "renderSettingsNotifications(data)",
        "renderSettingsAppriseProfiles()",
        "/api/notification-profiles",
        "/api/notification-profiles/providers",
        "/api/notification-profiles/validate",
        "/api/notification-profiles/test",
        "apprise-profile-duplicate",
        "apprise-provider-select",
        "onAppriseProviderSelect",
        "_renderAppriseProviderOptions",
        "_renderAppriseProviderAdvanced",
        "_appriseProviderTemplates",
        "_renderAppriseUrlHelp",
        "_renderAppriseProfileSummary",
        "_appriseProviderSchema",
        'data-apprise-field="apprise_url"',
        'data-apprise-field="provider"',
        "settingsState.appriseDraftProfile",
    ):
        assert contract in script
    assert 'data-apprise-field="id"' not in script
    assert ".apprise-provider-picker" in css
    assert ".apprise-provider-advanced" in css
    assert ".apprise-profile-manager" in css
    assert ".apprise-profile-summary" in css
    assert ".apprise-profile-summary-main" in css
    assert ".apprise-provider-name" in css
    assert ".apprise-url-help" in css


def test_apprise_profiles_are_compact_until_edit_and_explain_urls_from_provider_metadata() -> None:
    script = _read("ui/js/pages/settings.js")
    german = _read("ui/i18n/de.json")
    english = _read("ui/i18n/en.json")

    assert "${editing ? `<div class=\"settings-body two-col\">" in script
    assert ": _renderAppriseProfileSummary(current, events)" in script
    assert "service.toLowerCase() === provider ? service" in script
    assert "apprise-profile-summary-main" in script
    assert "<dl>" in script
    assert "templates.map((item)" in script
    assert "_renderAppriseTokenSummary(tokens, (item) => item.required" in script
    assert "_renderAppriseTokenSummary(tokens, (item) => item.private" in script
    assert "_renderAppriseUrlBuilder(provider, current)" in script
    assert "data-apprise-url-token" in script
    assert "function _appriseTokenFieldExamples(provider, key)" in script
    assert "settingsT('apprise.fieldExamples'" in script
    assert "data-apprise-field=\"url_template\"" in script
    assert "function _appriseTemplateSignature(template)" in script
    assert "_appriseTemplateSignature(item) === signature" in script
    assert "onAppriseTemplateSelect" in script
    assert "payload.url_template" in script
    assert "payload.url_fields = Object.fromEntries" in script
    assert "const payload = _collectAppriseProfilePayload({ forDelivery: true });" in script
    assert ".filter(Boolean);\n}" in script
    assert "templates.slice(0, 5).map((template)" in script
    assert "_appriseUrlPlaceholder(provider, current.url_set)" in script
    assert "apprise-ntfy-builder" not in script
    assert "_buildAppriseNtfyUrl" not in script
    assert "einfaches Formular" not in german
    assert "simple form" not in english
    assert "dynamicUrlHint" in german
    assert "dynamicUrlHint" in english
    assert "urlFieldsHint" in german
    assert "urlFieldsHint" in english
    assert "fieldExamples" in german
    assert "fieldExamples" in english


def test_factory_reset_is_the_last_maintenance_area() -> None:
    script = _read("ui/js/pages/settings.js")
    transfer = "{ key: 'transfer'"
    advanced = "{ key: 'advanced'"
    factory_reset = "{ key: 'factory-reset'"

    assert script.index(transfer) < script.index(advanced) < script.index(factory_reset)
    assert 'data-settings-panel="factory-reset"' in script
    transfer_panel = script.split('data-settings-panel="transfer"', 1)[1].split(
        'data-settings-panel="advanced"', 1
    )[0]
    assert "renderSettingsFactoryReset()" not in transfer_panel
    assert "const hideGlobalSave = profileTab || ['about', 'factory-reset', 'integrations', 'scripts', 'databases'].includes(settingsState.activeTab);" in script


def test_profile_pages_use_master_detail_and_explicit_edit_mode() -> None:
    script = _read("ui/js/pages/settings.js")
    css = _read("ui/settings-redesign.css")
    for contract in (
        "SETTINGS_PROFILE_CONFIG",
        "initializeSettingsProfileManagers",
        "syncSettingsProfileManager",
        "decorateSettingsProfileFields",
        "settingsState.profileEditing",
        "data-profile-edit",
        "data-profile-cancel",
        "data-profile-save",
    ):
        assert contract in script
    assert "control.disabled = !editing || !selected" in script
    assert "row.dataset.profileUiKey" in script
    assert ".settings-profile-manager" in css
    assert ".settings-profile-editor.readonly input:disabled" in css
    assert ".settings-profile-list-item.active" in css


def test_profile_pages_hide_global_save_and_keep_local_actions() -> None:
    script = _read("ui/js/pages/settings.js")
    assert "const profileTab = ['local', 'usb', 'smb', 'storagebox'].includes" in script
    assert "saveBtn.classList.toggle('hidden', hideGlobalSave)" in script
    assert "const saved = await saveSettings();" in script
    for action in (
        "usb-profile-check",
        "smb-profile-check",
        "storagebox-key-status",
        "storagebox-key-generate",
        "storagebox-key-public",
        "storagebox-key-deploy",
        "storagebox-test",
    ):
        assert action in script


def test_local_profile_paths_are_validated_before_save_in_both_languages() -> None:
    import json

    script = _read("ui/js/pages/settings.js")
    german = json.loads(_read("ui/i18n/de.json"))
    english = json.loads(_read("ui/i18n/en.json"))

    assert "function normalizeCanonicalStoragePath(value)" in script
    assert "submitted.includes('//')" in script
    assert "segment === '.' || segment === '..'" in script
    assert "classList.toggle('input-error', !normalized)" in script
    assert "activeTab === 'local' && !validateLocalProfilesForSave()" in script
    assert german["settings"]["profiles"]["invalidLocalPath"]
    assert english["settings"]["profiles"]["invalidLocalPath"]
    for payload in (german, english):
        health = payload["settings"]["health"]
        assert health["registryStorageInventoryTitle"]
        assert health["registrySchemaTitle"]
        assert health["failedPhase"]
        assert health["failureReason"]
        assert health["rollbackStatus"]
        assert health["missingKeys"]
        assert health["unknownKeys"]
        assert health["canonicalContentChanged"]
    assert "details.failed_phase" in script
    assert "details.rollback_status" in script
    assert "reason: status === 'applied' ? 'registrySchemaComplete' : ''" in script
    assert "function _migrationRegistryAffectedCount(details = {})" in script
    assert "details.missing_keys" in script
    assert "details.unknown_keys" in script
    assert "details.canonical_content_changed === true" in script


def test_settings_layout_is_sticky_and_responsive() -> None:
    css = _read("ui/settings-redesign.css")
    assert ".settings-page-header" in css
    assert "position: sticky" in css
    assert "@media (max-width: 1050px)" in css
    assert "@media (max-width: 767px)" in css
    assert ".settings-profile-field" in css
    assert ".settings-workspace-header" in css
    assert ".settings-tab-panel .settings-section" in css
    assert ".settings-tab-panel > .settings-section" not in css


def test_smb_profiles_expose_mount_workflow_controls() -> None:
    script = _read("ui/js/pages/settings.js")
    german = json.loads(_read("ui/i18n/de.json"))
    english = json.loads(_read("ui/i18n/en.json"))

    assert "generateSmbManagedMountPath" in script
    assert "generateSmbManagedMountPathWithSuffix" in script
    assert "extractSmbManagedPathSuffix" in script
    assert "updateSmbAutoMountPath" in script
    assert "dataset.smbProfileAutoPath" in script
    assert "onSmbProfileInputChanged(event)" in script
    assert "refreshSelectedSmbProfileMountStatus" in script
    assert "profiles.mountStatusNow" not in script
    assert "${slug}-smb-${cleanSuffix}" in script
    assert "data-settings-action=\"smb-profile-status\"" not in script
    assert "data-settings-action=\"smb-profile-mount\"" in script
    assert "data-settings-action=\"smb-profile-unmount\"" in script
    assert "data-smb-profile-mount-status" in script
    assert "data-smb-profile-mount-at-start" in script
    assert "data-smb-profile-keep-mounted" in script
    assert "await loadSettings()" not in script
    assert german["settings"]["profiles"]["mountNow"] == "Laufwerk einhängen"
    assert english["settings"]["profiles"]["unmountNow"] == "Unmount drive"
    assert german["settings"]["profiles"]["mountAtStart"]
    assert english["settings"]["profiles"]["keepMounted"]


def test_advanced_settings_separates_reminders_and_passphrases_into_subtabs() -> None:
    script = _read("ui/js/pages/settings.js")
    css = _read("ui/settings-redesign.css")
    assert "settingsState.advancedTab" in script
    assert 'data-settings-advanced-tab="reminders"' in script
    assert 'data-settings-advanced-tab="passphrases"' in script
    assert "renderSettingsNotificationReminderDiagnostics" in script
    assert "renderSettingsPerRepoPassphrases" in script
    assert "systemHealth?.notification_reminders" in script
    assert "/api/notification-reminders/diagnostics" in script
    assert "notificationReminderDiagnosticsHint" in script
    assert "backupOverdueDiagnostics" in script
    assert "restoreTestOverdueDiagnostics" in script
    assert "next_scheduled_run" in script
    assert "nextScheduledRun" in script
    assert "monitoredRun" in script
    assert "reminderInfo" in script
    assert "_renderReminderDetailLine" in script
    assert "_renderReminderStackLine" in script
    assert "function _formatReminderTimestamp" in script
    assert "day: '2-digit'" in script
    assert "month: '2-digit'" in script
    assert ".settings-subtab-card" in css
    assert "settings-reminder-diagnostics-card" in script
    assert "reminder-diagnostics-table" in script
    assert ".reminder-diagnostics-table-wrap" in css
    assert "table-layout: fixed" in css
    assert "overflow-x: hidden" in css
    assert ".reminder-detail-line" in css
    assert ".reminder-detail-label" in css
    assert ".reminder-detail-stack" in css
    assert '<td class="reminder-date-cell reminder-detail-stack">' not in script
    assert '<div class="reminder-detail-stack">' in script
    assert ".reminder-diagnostics-table tbody tr:hover td" in css
    assert ".reminder-stack-line" in css
    assert "settings-passphrase-card" in script
    assert "settings-passphrase-table" in script
    assert ".settings-passphrase-table-wrap" in css
    assert "white-space: nowrap" in css


def test_settings_primary_tab_switch_reuses_existing_dom() -> None:
    script = _read("ui/js/pages/settings.js")
    assert "function activateSettingsTab(tabKey)" in script
    assert "panel.dataset.settingsPanel !== active.key" in script
    assert "activateSettingsTab(tab);" in script
    assert "usersPanel.innerHTML = renderSettingsUsers();" in script


def test_settings_menu_translations_live_in_settings_namespace() -> None:
    import json

    for language in ("de", "en"):
        payload = json.loads(_read(f"ui/i18n/{language}.json"))
        menu = payload["settings"]["menu"]
        assert menu["areas"]
        assert menu["saved"]


def test_settings_about_and_sidebar_show_current_project_contact_metadata() -> None:
    script = _read("ui/js/pages/settings.js")
    bindings = _read("ui/js/components/app-bindings.js")
    css = _read("ui/style.css")

    assert "key: 'about', label: settingsT('tabs.about'), group: 'system'" in script
    assert 'data-settings-panel="about"' in script
    assert "renderSettingsAbout()" in script
    assert "renderSettingsHomepageWidget(data.homepage_widget || {})" in script
    general_panel = script.split('data-settings-panel="general"', 1)[1].split(
        'data-settings-panel="about"', 1
    )[0]
    assert "renderSettingsAbout()" not in general_panel
    assert "thorsten.steinberg@gmx.de" in script
    assert "mailto:${escAttr(info.contactEmail)}" in script
    assert "https://github.com/borgforge/borg-backup-ui" in script
    assert "borgforge/borg-backup-ui" in script
    assert "gitlab.thetwist.de" not in script
    assert "settings-about-contact" in script
    assert "settings-about-repository" in script
    assert "settings-about-borg-version" not in script
    assert "settingsState.aboutTab" in script
    assert "aboutLicenses" in script
    assert "maybeLoadAboutLicenses()" in script
    assert "if (active.key === 'about') maybeLoadAboutLicenses();" in script
    assert "profileTab || ['about', 'factory-reset', 'integrations', 'scripts', 'databases'].includes(active.key)" in script
    assert "(!hasLicenseContent && !licenseError)" in script
    assert "fetch('/api/licenses?id=project'" in script
    assert "fetch('/api/licenses?id=third-party'" in script
    assert "function renderAboutMarkdown(markdown)" in script
    assert 'data-settings-action="about-subtab"' in script
    assert 'data-about-subtab="project"' in script
    assert 'data-about-subtab="third-party"' in script
    assert "projectLicenseText" in script
    assert "settingsT('forms.projectSummary')" in script
    assert "settingsT('forms.version')" in script
    assert "settingsT('forms.projectInfo')" in script
    assert "settingsT('forms.projectMaintenance')" in script
    assert "settingsT('forms.maintainer')" in script
    assert "settingsT('forms.projectLicense')" in script
    assert "settingsT('forms.thirdPartyIntro')" in script
    assert "thirdPartyNotice" in script
    assert "about-project-version" in script
    assert "about-info-sections" in script
    assert script.index("settingsT('forms.projectInfo')") < script.index("settingsT('forms.projectMaintenance')")
    assert script.index("settings-about-repository") < script.index("settingsT('forms.maintainer')")
    assert "about-license-text" in script
    assert "about-license-notices" in script
    assert "about-markdown-viewer" in script
    assert "max-height" not in css.split(".about-license-text", 1)[1].split("}", 1)[0]
    assert ".about-info-sections" in css
    assert ".about-info-section h4" in css
    assert ".about-license-card" in css
    assert ".about-markdown-viewer table" in css
    assert "renderAboutBundle(bundle, thirdPartyNotice.python_runtime)" in script
    assert "data-license-bundle" in script
    assert "settingsState.appInfo" in script
    assert "v.contact_email, v.repository_url" in bindings


def test_settings_status_checks_do_not_reload_the_page() -> None:
    script = _read("ui/js/pages/settings.js")
    key_status = script.split("async function storageboxKeyStatus()", 1)[1].split(
        "async function storageboxKeyGenerate()", 1
    )[0]
    connection_test = script.split("async function storageboxTest()", 1)[1].split(
        "async function sendWeeklyReport()", 1
    )[0]
    assert "refreshSettings()" not in key_status
    assert "refreshSettings()" not in connection_test
    assert "_storageboxRenderChecks()" in key_status
    assert "_storageboxRenderChecks()" in connection_test


def test_storage_profiles_use_borg_server_target_type_without_visible_ssh_mode() -> None:
    script = _read("ui/js/pages/settings.js")

    assert "profiles.targetTypeBorgServer" in script
    assert "data-storage-profile-ssh-mode" not in script
    assert "targetType) === 'borg_server' ? 'borg_serve' : 'shell'" in script


def test_existing_storagebox_ssh_key_is_shown_as_warning() -> None:
    script = _read("ui/js/pages/settings.js")
    generate = script.split("async function storageboxKeyGenerate()", 1)[1].split(
        "async function storageboxKeyPublic()", 1
    )[0]

    assert "const generated = d?.generated !== false;" in generate
    assert "const type = generated ? 'success' : 'warning';" in generate
    assert "showMsg('storagebox-setup-msg', type, apiMessage(d, settingsT('storagebox.keyGenerated')));" in generate
    assert "_storageboxRefreshWithFlash" not in script


def test_smtp_test_mail_uses_persisted_settings_only() -> None:
    script = _read("ui/js/pages/settings.js")
    send_test = script.split("async function sendTestEmail()", 1)[1].split(
        "function _notificationEventEnabled", 1
    )[0]

    assert "saveBeforeTestEmail" in send_test
    assert "'GLOBAL_MAIL_RECIPIENT'" in send_test
    assert "'GLOBAL_SMTP_PASSWORD'" in send_test
    assert "settingsState.data?.smtp?.[key]" in send_test
    assert "body: JSON.stringify({})," in send_test
    assert "JSON.stringify({ recipient })" not in send_test
    assert "document.querySelector('[data-key=\"GLOBAL_MAIL_RECIPIENT\"]')?.value" not in send_test


def test_settings_menu_reuses_storage_icons_and_has_no_duplicate_health_footer() -> None:
    script = _read("ui/js/pages/settings.js")
    css = _read("ui/settings-redesign.css")

    for location in ("usb", "smb", "storagebox"):
        assert f"icon: locationIcon('{location}')" in script
    assert "function settingsMenuIcon(key)" in script
    assert "settings-menu-status-dot" not in script
    assert ".settings-menu-icon svg" in css


def test_profile_lists_reuse_storage_icons_and_hide_duplicate_config_path() -> None:
    script = _read("ui/js/pages/settings.js")
    html = _read("ui/index.html")

    for location in ("usb", "smb", "storagebox"):
        assert f"icon: locationIcon('{location}')" in script
        assert f'class="settings-profile-symbol ${{type}}"' in script
    assert "settings-conf-path" not in html
    assert "`Config: ${data.conf_file}`" not in script


def test_profile_pages_keep_local_save_and_block_in_use_deletes() -> None:
    script = _read("ui/js/pages/settings.js")

    assert "footer.classList.toggle('hidden', !editing)" in script
    assert "async function blockProfileRemovalIfInUse(row, type)" in script
    assert "await reloadSettingsDataAfterSave(type);" in script
    assert "profiles.cannotRemoveUsb" in script
    assert "if (await blockProfileRemovalIfInUse(row, 'usb')) return;" in script
    assert "if (await blockProfileRemovalIfInUse(row, 'smb')) return;" in script
    assert "if (await blockProfileRemovalIfInUse(row, 'storage')) return;" in script
    assert "Repositorys:" in script
    assert "data-smb-repositories-count" in script
    assert "data-smb-repository-refs" in script
    assert "profileInUseResourcesDialog" in script


def test_profile_save_uses_live_dom_payload_and_dynamic_empty_state() -> None:
    script = _read("ui/js/pages/settings.js")

    assert "if (activeTab === 'usb') profileUpdates.usb = getUsbProfilesFromDom();" in script
    assert "if (activeTab === 'smb') profileUpdates.smb = getSmbProfilesFromDom();" in script
    assert "if (activeTab === 'storagebox') profileUpdates.storagebox = getStorageProfilesFromDom();" in script
    assert "profile_updates: profileUpdates" in script
    assert "function updateUsbProfilesEmptyState()" in script
    assert 'id="usb-profiles-empty-state"' in script
    assert "empty.classList.toggle('hidden', getUsbProfilesFromDom().length > 0);" in script
    assert "fetch('/api/settings/basic')" in script


def test_settings_save_is_scoped_to_active_panel_and_reloads_backend_state() -> None:
    script = _read("ui/js/pages/settings.js")

    assert "const activePanel = document.querySelector('#settings-content .settings-tab-panel:not(.hidden)');" in script
    assert "activePanel?.querySelectorAll('[data-key]').forEach(el => {" in script
    assert "Object.prototype.hasOwnProperty.call(updates, 'GLOBAL_DATA_DIR')" in script
    assert "await reloadSettingsDataAfterSave();" in script


def test_config_backup_diff_label_uses_backup_to_active_direction() -> None:
    script = _read("ui/js/pages/settings.js")

    assert "Diff: Backup → aktiv" in script
    assert "Diff: aktiv → Backup" not in script


def test_profile_secret_import_allows_missing_profiles_from_bundle_settings() -> None:
    script = _read("ui/js/pages/settings.js")

    assert "const canImportMissingProfile = String(r.status) !== 'profile_missing' || !!(sp && sp.present);" in script
    assert 'data-profile-secret-preview-select="${idx}" ${canImportMissingProfile ? \'checked\' : \'disabled\'}' in script


def test_editable_backup_conf_keys_are_part_of_runtime_schema() -> None:
    script = _read("ui/js/pages/settings.js")
    example = _read("runtime/config/backup.conf.example")
    schema_keys = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", example, re.MULTILINE))
    literal_keys = set(re.findall(r"data-key=[\"']([A-Z][A-Z0-9_]*)[\"']", script))
    literal_keys.update(re.findall(r"f(?:text|num|mono|pwd)\('([A-Z][A-Z0-9_]*)'", script))

    assert literal_keys <= schema_keys


@pytest.mark.parametrize("script", ["user_creation_ui.cjs", "account_actions_ui.cjs"])
def test_account_actions_in_both_languages(script):
    """Exercise account forms and translations in Chromium (#781, #778)."""
    import shutil
    import subprocess

    if not shutil.which("node") or subprocess.run([
        "node", "-e", "const {chromium}=require('playwright');"
        "process.exit(require('fs').existsSync(process.env.BBUI_CHROMIUM || chromium.executablePath()) ? 0 : 1)"
    ], capture_output=True).returncode:
        pytest.skip("Playwright and Chromium are required for account checks")
    subprocess.run(["node", f"tests/{script}"], cwd=ROOT, check=True)
