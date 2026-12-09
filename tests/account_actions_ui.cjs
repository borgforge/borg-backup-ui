'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const { chromium } = require('playwright');

const html = fs.readFileSync('ui/index.html', 'utf8');
const sidebar = html.slice(html.indexOf('<nav class="sidebar">'), html.indexOf('<!-- Mobile Nav Backdrop -->'));
const dialog = html.slice(html.indexOf('<div id="settings-dialog-modal"'), html.indexOf('<!-- Storage Key Deploy Modal -->'));

/** Exercise the actual sidebar, shared dialog and sign-out handling with controlled responses. */
async function checkAccount(browser, language, role) {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const labels = JSON.parse(fs.readFileSync(`ui/i18n/${language}.json`, 'utf8'));
  let logoutAllowed = false;
  let scope;
  let passwordChanged = false;
  await page.route('http://bbui.test/**', async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path === '/') return route.fulfill({ contentType: 'text/html', body: sidebar + dialog });
    if (path === '/login') return route.fulfill({ contentType: 'text/html', body: 'Login' });
    if (path.startsWith('/ui/i18n/')) return route.fulfill({ path: path.slice(1) });
    if (path === '/api/auth/status') return route.fulfill({ json: { current_user: 'anna', current_role: role } });
    if (path === '/api/auth/change-password') {
      passwordChanged = req.postDataJSON().current_password === 'test-current';
      return route.fulfill(passwordChanged
        ? { json: { ok: true } }
        : { status: 403, json: { code: 'forbidden', message: 'The current password is invalid' } });
    }
    if (path === '/api/auth/logout-all-sessions') scope = req.postDataJSON().scope;
    if (path === '/api/auth/logout' || path === '/api/auth/logout-all-sessions') {
      return route.fulfill({ status: logoutAllowed ? 200 : 403, json: { ok: logoutAllowed, code: 'forbidden' } });
    }
    return route.fulfill({ json: null });
  });
  await page.goto('http://bbui.test/');
  for (const file of ['style', 'design-system', 'settings-redesign']) await page.addStyleTag({ path: `ui/${file}.css` });
  for (const file of ['components/i18n', 'api/client', 'utils/dom', 'utils/format', 'pages/settings', 'components/app-bindings']) {
    await page.addScriptTag({ path: `ui/js/${file}.js` });
  }
  await page.evaluate(async lang => {
    const { components } = window.BBUI;
    let role;
    window.BBUI.core = { getCurrentRole: () => role, setCurrentRole: value => { role = value; } };
    window.bindWizardPolicyHelp = window.updateClock = window.refreshStatus = window.scheduleAutoRefresh = () => {};
    await components.i18n.init();
    components.i18n.setLanguage(lang);
    components.appBindings.init();
  }, language);
  await page.waitForSelector('#auth-password-btn');
  assert.equal(await page.locator('[data-page="settings"]').isVisible(), role === 'admin');
  assert.equal(await page.locator('#auth-password-btn').getAttribute('aria-label'), labels.settings.users.changePassword);
  await page.setViewportSize({ width: 680, height: 900 });
  assert.ok(await page.locator('#auth-own-sessions-btn').isVisible());
  await page.click('#auth-password-btn');
  await page.fill('#pwd-current', 'incorrect');
  await page.fill('#pwd-new', 'new-test-password');
  await page.fill('#pwd-new-confirm', 'new-test-password');
  await page.click('#settings-dialog-confirm-btn');
  await page.waitForSelector('#auth-feedback.error-state');
  assert.ok((await page.textContent('#auth-feedback')).includes(labels.auth.errors.currentPasswordInvalid));
  await page.click('#auth-password-btn');
  await page.fill('#pwd-current', 'test-current');
  await page.fill('#pwd-new', 'new-test-password');
  await page.fill('#pwd-new-confirm', 'new-test-password');
  await page.click('#settings-dialog-confirm-btn');
  await page.waitForSelector('#auth-feedback.success-state');
  assert.ok(passwordChanged);
  assert.equal(await page.inputValue('#pwd-current'), '');
  await page.setViewportSize({ width: 1200, height: 900 });
  await page.click('#auth-own-sessions-btn');
  await page.click('#settings-dialog-confirm-btn');
  await page.waitForSelector('#auth-feedback.error-state');
  assert.equal(scope, 'current');
  await page.click('#auth-logout-btn');
  await page.getByText(labels.sidebar.logoutFailed, { exact: true }).waitFor();
  assert.equal(page.url(), 'http://bbui.test/');
  logoutAllowed = true;
  await page.click('#auth-logout-btn');
  await page.waitForURL('http://bbui.test/login');
  assert.deepEqual(errors, []);
  await page.close();
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.BBUI_CHROMIUM });
  try {
    for (const language of ['de', 'en']) {
      for (const role of ['viewer', 'operator', 'admin']) await checkAccount(browser, language, role);
    }
  } finally {
    await browser.close();
  }
})();
