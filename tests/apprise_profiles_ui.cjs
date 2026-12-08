const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');

for (const language of ['de', 'en']) {
  test(`Apprise provider selection and compatibility guidance (${language})`, () => {
    const labels = JSON.parse(fs.readFileSync(`ui/i18n/${language}.json`, 'utf8'));
    const translate = (key, params = {}) => {
      const text = key.split('.').reduce((value, part) => value?.[part], labels) || key;
      return text.replace(/\{(\w+)\}/g, (_, name) => params[name] ?? '');
    };
    const context = vm.createContext({
      window: {BBUI: {api: {_fetch401Wrapped: true}, components: {i18n: {t: translate}}}, addEventListener() {}},
      document: {addEventListener() {}},
      escHtml: value => String(value), escAttr: value => String(value),
      notificationEventOptions: () => [], settingsCard: (_title, _icon, body) => body,
      locationIcon: () => '',
    });
    vm.runInContext(fs.readFileSync('ui/js/api/client.js', 'utf8'), context);
    vm.runInContext(fs.readFileSync('ui/js/pages/settings.js', 'utf8'), context);
    const state = context.window.BBUI.settingsState;
    // The optional input lets the same check use real adapter metadata during
    // upgrade validation. The committed inventory always checks every schema.
    const inventory = JSON.parse(fs.readFileSync(process.argv[2] || 'plugin/apprise-providers.json', 'utf8'));
    state.appriseProviders = inventory.providers;
    state.appriseProvidersLoaded = true;
    for (const provider of inventory.providers) {
      state.appriseProviderFilter = provider.service_name;
      const choices = context._renderAppriseProviderResults('');
      for (const schema of provider.schemas) {
        assert.ok(choices.includes(`data-apprise-provider="${schema}"`), schema);
        const form = context._renderAppriseUrlConfig(schema, {}, true);
        assert.ok(form.includes('apprise-profile-url'), schema);
        if (provider.tokens?.length && context._appriseTemplateTokenKeys(context._appriseSelectedTemplate(schema, {})).length) {
          assert.ok(form.includes('apprise-url-builder'), schema);
        }
      }
    }
    assert.ok(context._renderAppriseUrlConfig('custom-provider', {}, true).includes('apprise-profile-url'));

    for (const code of ['apprise_notificationapi_retired', 'apprise_chime_retired',
      'apprise_native_url_rejected', 'apprise_provider_unavailable', 'apprise_url_missing',
      'apprise_runtime_unavailable', 'apprise_url_validation_failed']) {
      const profile = {id: 'old-alerts', name: 'Old alerts', provider: 'apprise', url_set: true,
        warning_code: code, selected_events: ['backup_success']};
      state.appriseProfiles = [profile];
      state.appriseSelectedProfileId = profile.id;
      const warning = translate(`api.messages.${code}`);
      assert.ok(context.renderSettingsAppriseProfiles().includes(warning));
      state.appriseDraftProfile = context._appriseDraftFromProfile(profile);
      assert.ok(context.renderSettingsAppriseProfiles().includes(warning));
      state.appriseDraftProfile = null;
      state.appriseProfiles = [{...profile, provider: 'ntfy', warning_code: ''}];
      assert.ok(!context.renderSettingsAppriseProfiles().includes(warning));
    }

    const oldTemplate = 'pushed://{app_key}/{app_secret}@{targets}';
    const newTemplate = 'pushed://{app_key}/{app_secret}/{targets}';
    state.appriseProviders = [{service_name: 'Pushed', schemas: ['pushed'],
      templates: [newTemplate], tokens: [
        {key: 'app_key', private: true}, {key: 'app_secret', private: true}, {key: 'targets'}
      ]}];
    const profile = {id: 'pushed-profile', provider: 'pushed', url_set: true,
      url_template: oldTemplate, url_fields: {targets: 'team'}};
    const draft = context._appriseDraftFromProfile(profile);
    assert.equal(context._appriseSelectedTemplate('pushed', draft), oldTemplate);
    const editor = context._renderAppriseUrlConfig('pushed', draft, true);
    assert.ok(editor.includes(`value="${oldTemplate}" selected`));
    assert.ok(editor.includes(`value="${newTemplate}"`));
    assert.equal(context._appriseSelectedTemplate('unknown-provider', draft), '');

    // Saving a metadata edit keeps the write-only URL absent from the request.
    // An explicit correction retains encoded characters and query options.
    state.appriseDraftProfile = draft;
    let explicit = '';
    const fields = {provider: 'pushed', name: 'Renamed', url_template: oldTemplate};
    const inputs = ['app_key', 'app_secret', 'targets'].map(key => ({
      dataset: {appriseUrlToken: key, appriseUrlSecret: key === 'targets' ? 'false' : 'true'},
      value: key === 'targets' ? 'team' : ''
    }));
    context.document.querySelector = selector => {
      const field = selector.match(/data-apprise-field="([^"]+)"/)?.[1];
      return field ? {value: field === 'apprise_url' ? explicit : fields[field] || '', checked: true} : null;
    };
    context.document.querySelectorAll = selector => selector === '[data-apprise-url-token]' ? inputs : [];
    let payload = context._collectAppriseProfilePayload();
    assert.equal(payload.profile_id, profile.id);
    assert.equal(payload.url_template, oldTemplate);
    assert.equal(payload.apprise_url, undefined);
    assert.deepEqual(JSON.parse(JSON.stringify(payload.url_fields)), {targets: 'team'});
    explicit = 'pushed://key/secret/@user?format=text&test=escaped%2Fvalue';
    payload = context._collectAppriseProfilePayload();
    assert.equal(payload.apprise_url, explicit);
    assert.equal(draft.apprise_url, '');
  });
}
