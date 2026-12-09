'use strict';

const assert = require('node:assert/strict');
const { chromium } = require('playwright');

/** Start the real UI with a delayed account response and a controlled setup endpoint. */
async function checkStartup(browser, role, scenario) {
  const page = await browser.newPage({ locale: 'de-DE' });
  page.setDefaultTimeout(7000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  let setupRequests = 0;
  let releaseRole;
  const roleReady = new Promise(resolve => { releaseRole = resolve; });
  await page.route('http://bbui.test/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/') return route.fulfill({ path: 'ui/index.html' });
    if (path.startsWith('/ui/')) return route.fulfill({ path: path.slice(1) });
    if (path === '/api/auth/status') {
      await roleReady;
      return route.fulfill({ json: { current_user: 'test', current_role: role, auth_mode: 'users' } });
    }
    if (path === '/api/setup-status') {
      setupRequests++;
      if (role !== 'admin' || scenario === 'denied') return route.fulfill({ status: 403, json: { code: 'forbidden' } });
      if (scenario === 'invalid') return route.fulfill({ json: {} });
      const configured = scenario !== 'required';
      const optional = scenario === 'optional';
      return route.fulfill({ json: {
        global_data_dir_set: configured, ready: configured,
        setup: { show_optional_wizard: optional, optional_incomplete: optional, missing_optional: optional ? ['job'] : [] },
      } });
    }
    if (path === '/api/status') return route.fulfill({ json: { backups: [] } });
    if (path === '/api/jobs') return route.fulfill({ json: { jobs: [] } });
    if (path === '/api/version' || path === '/api/system-health') return route.fulfill({ json: { version: 'test', startup_state: { mode: scenario === 'maintenance' ? 'maintenance' : 'normal' } } });
    return route.fulfill({ json: {} });
  });

  const authRequest = page.waitForRequest('http://bbui.test/api/auth/status');
  await page.goto('http://bbui.test/');
  await authRequest;
  await page.evaluate(() => window.BBUI.components.i18n.setLanguage('en'));
  assert.equal(setupRequests, 0, 'No setup request before resolving the role');
  releaseRole();
  await page.waitForSelector('#auth-current-user[data-username="test"]');
  const panel = page.locator('#dashboard-setup-actions');
  const modal = page.locator('#setup-wizard-modal');
  if (scenario === 'maintenance') {
    await page.waitForSelector('#startup-maintenance-banner');
    assert.equal(await page.evaluate(() => window.BBUI.core.getCurrentPage()), role === 'admin' ? 'settings' : 'hilfe');
    assert.equal(await modal.isVisible(), false);
  } else if (scenario === 'required' || scenario === 'optional') {
    await modal.waitFor();
    assert.equal(await page.locator('#setup-wizard-data-dir-input').isVisible(), scenario === 'required');
    if (scenario === 'optional') await panel.waitFor();
  } else {
    await page.waitForFunction(() => window.BBUI.core.state.lastRefresh !== null);
    await page.evaluate(async () => {
      window.BBUI.components.i18n.setLanguage('de');
      await refreshStatus();
    });
    assert.equal(await panel.isVisible(), false);
    assert.equal(await panel.innerHTML(), '');
    assert.equal(await modal.isVisible(), false);
    assert.equal(await page.evaluate(() => window.BBUI.core.isSetupRequired()), false);
    assert.equal(await page.evaluate(() => window.BBUI.core.getCurrentPage()), 'dashboard');
    assert.equal(await page.locator('.nav-item[data-page="restore"]').isVisible(), role !== 'viewer');
    assert.equal(await page.locator('.nav-item[data-page="restore-tests"]').isVisible(), true);
    await page.evaluate(() => renderDashboardActiveRuns([{operation: 'restore', job_key: 'example'}]));
    const active = page.locator('#dashboard-active-runs');
    assert.match(await active.innerText(), /example/);
    assert.equal(await active.locator('[data-dashboard-page="restore"]').count(), role === 'viewer' ? 0 : 1);
    await page.evaluate(() => window.BBUI.core.navigate('restore'));
    assert.equal(await page.evaluate(() => window.BBUI.core.getCurrentPage()), role === 'viewer' ? 'dashboard' : 'restore');
  }
  assert.equal(setupRequests > 0, role === 'admin' && scenario !== 'maintenance');
  assert.deepEqual(errors, []);
  await page.close();
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.BBUI_CHROMIUM });
  try {
    for (const role of ['viewer', 'operator', 'admin']) {
      await checkStartup(browser, role, 'configured');
      await checkStartup(browser, role, 'maintenance');
    }
    for (const scenario of ['denied', 'invalid', 'required', 'optional']) await checkStartup(browser, 'admin', scenario);
  } finally {
    await browser.close();
  }
})();
