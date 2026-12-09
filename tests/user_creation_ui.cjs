'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const { chromium } = require('playwright');

async function checkForm(browser, language) {
  const page = await browser.newPage();
  const labels = JSON.parse(fs.readFileSync(`ui/i18n/${language}.json`, 'utf8'));
  let reason = 'Username already exists';
  let requests = 0;
  await page.route('http://bbui.test/**', async route => {
    if (route.request().url() === 'http://bbui.test/') {
      return route.fulfill({ contentType: 'text/html', body: '<main id="settings-content"></main>' });
    }
    assert.equal(route.request().url(), 'http://bbui.test/api/auth/users');
    requests++;
    return route.fulfill(reason
      ? { status: 400, json: { code: 'bad_request', message: reason } }
      : { json: { ok: true } });
  });
  await page.goto('http://bbui.test/');
  await page.evaluate(resources => {
    function t(key, params = {}) {
      const value = key.split('.').reduce((obj, name) => obj?.[name], resources) || key;
      return value.replace(/\{(\w+)\}/g, (_, name) => params[name] ?? '');
    }
    window.BBUI = { components: { i18n: { t } } };
  }, labels);
  for (const file of ['utils/dom', 'utils/format', 'api/client', 'pages/settings']) {
    await page.addScriptTag({ path: `ui/js/${file}.js` });
  }
  await page.evaluate(() => {
    const content = document.getElementById('settings-content');
    content.innerHTML = renderSettingsUsers();
    content.addEventListener('click', onSettingsContentClick);
    refreshSettings = async () => { window.refreshed = true; };
  });
  const create = page.locator('[data-settings-action="user-create"]');
  const error = page.locator('#user-create-error');
  const password = page.locator('#user-new-password');
  const name = page.locator('#user-new-name');
  await create.click();
  assert.equal(await error.textContent(), labels.auth.errors.usernameRequired);
  assert.equal(await name.getAttribute('aria-invalid'), 'true');
  await name.fill('example');
  await password.fill('1234567890😀');
  await create.click();
  assert.equal(await error.textContent(), labels.auth.errors.passwordTooShort);
  assert.equal(await password.getAttribute('aria-invalid'), 'true');
  assert.equal(requests, 0);

  await password.fill('12345678901😀');
  assert.equal(await error.textContent(), '');
  assert.equal(await password.getAttribute('aria-invalid'), null);
  await create.click();
  await page.getByText(labels.auth.errors.usernameExists, { exact: true }).waitFor();
  assert.equal(await name.getAttribute('aria-invalid'), 'true');
  assert.equal(await password.inputValue(), '12345678901😀');

  reason = 'Username is invalid (3-64 characters: a-z, 0-9, ., _, -)';
  await name.fill('x');
  await create.click();
  await page.getByText(labels.auth.errors.usernameInvalid, { exact: true }).waitFor();
  assert.equal(await name.getAttribute('aria-invalid'), 'true');

  reason = 'Invalid role';
  await name.fill('another');
  await create.click();
  await page.getByText(labels.auth.errors.roleInvalid, { exact: true }).waitFor();
  assert.equal(await page.locator('#user-new-role').getAttribute('aria-invalid'), 'true');

  reason = 'Password must contain at least 12 characters';
  await name.fill('corrected');
  await create.click();
  await page.getByText(labels.auth.errors.passwordTooShort, { exact: true }).waitFor();
  assert.equal(await password.getAttribute('aria-invalid'), 'true');
  reason = 'Unexpected private diagnostic';
  await create.click();
  await page.locator('#users-msg.error-state').waitFor();
  assert.ok((await page.locator('#users-msg').textContent()).includes(labels.api.errors.bad_request));
  assert.ok(!(await page.locator('body').textContent()).includes(reason));
  reason = '';
  await create.click();
  await page.waitForFunction(() => window.refreshed);
  assert.equal(requests, 6);
  await page.close();
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.BBUI_CHROMIUM });
  try {
    for (const language of ['de', 'en']) await checkForm(browser, language);
  } finally {
    await browser.close();
  }
})();
