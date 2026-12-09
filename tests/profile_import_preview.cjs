const assert = require('node:assert/strict');
const fs = require('node:fs');
const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({executablePath: process.env.BBUI_CHROMIUM || undefined});
  try {
    const index = fs.readFileSync('ui/index.html', 'utf8');
    const modal = index.slice(index.indexOf('<div id="settings-dialog-modal"'), index.indexOf('<!-- Storage Key Deploy Modal'));
    for (const [language, width] of [['de', 1100], ['en', 375]]) {
      const page = await browser.newPage({viewport: {width, height: 900}});
      const errors = [];
      page.on('pageerror', err => errors.push(err.message));
      await page.setContent(modal);
      for (const [, path] of index.matchAll(/<link rel="stylesheet" href="\/(ui\/[^"]+.css)"/g)) {
        await page.addStyleTag({path});
      }
      await page.addScriptTag({path: 'ui/js/utils/format.js'});
      await page.addScriptTag({path: 'ui/js/pages/settings.js'});
      const catalog = JSON.parse(fs.readFileSync(`ui/i18n/${language}.json`, 'utf8'));
      const labels = catalog.settings.transfer.fileCheck;
      await page.evaluate(strings => {
        window.BBUI.components = {i18n: {t: (key, params = {}) => key.split('.')
          .reduce((item, part) => item[part], strings).replace(/\{(\w+)\}/g, (_, name) => params[name])}};
        const ssh = {profile_name: 'Storage Box', profile_key: 'remote', profile_type: 'storage',
          profile_status: 'existing', custom_path: true, package: 'included', source_path: '/root/.ssh/id_rsa'};
        const preview = {settings_preview: {profiles_total: 2}, file_checks: [
          {...ssh, secret_type: 'ssh_private_key', target_path: '/root/.ssh/id_rsa', file_status: 'exists'},
          {...ssh, secret_type: 'ssh_public_key', target_path: '/root/.ssh/id_rsa.pub',
            source_path: '/root/.ssh/id_rsa.pub', package: 'omitted', file_status: 'missing'},
          {profile_name: 'Server <test>', profile_key: 'nas', profile_type: 'smb', profile_status: 'new',
            secret_type: 'smb_cred', package: 'included', target_path: '/boot/config/borg-backup/secrets/.smb-nas.cred',
            source_path: '/backup/credentials', file_status: 'present_mismatch'},
        ]};
        window.result = settingsTransferRunProfileSecretsWizard(preview, 'backup.profiles.enc');
        window.secretsOnly = profileImportPlan(preview, 'secrets_only', 'overwrite').map(row => row.action);
      }, catalog);
      const ok = page.locator('#settings-dialog-confirm-btn');
      await ok.click();
      const rows = page.locator('.profile-check-file');
      await rows.first().waitFor();
      assert.equal(await rows.count(), 3);
      assert.deepEqual(await page.evaluate(() => window.secretsOnly), ['skip', 'skip', 'skip']);
      assert((await rows.nth(0).innerText()).includes(labels.ssh_private_key));
      assert((await rows.nth(1).innerText()).includes(labels.omitted));
      assert((await rows.nth(2).innerText()).includes(labels.keep));
      assert.equal(await page.locator('.profile-check-group test').count(), 0);
      if (process.env.BBUI_SCREENSHOT_DIR) await page.screenshot({path: `${process.env.BBUI_SCREENSHOT_DIR}/profile-${language}.png`});
      await page.locator('[name=profile-secrets-file-mode][value=overwrite]').check({force: true});
      assert((await rows.nth(2).innerText()).includes(labels.replace));
      assert((await rows.nth(0).innerText()).includes(labels.skip));
      assert(await page.locator('.modal-body').evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      await ok.click();
      await page.locator('[data-settings-transfer-confirm-overwrite]').waitFor();
      assert.equal(await ok.isDisabled(), true);
      assert((await rows.nth(0).innerText()).includes('/root/.ssh/id_rsa'));
      await page.locator('[data-settings-transfer-confirm-overwrite]').check();
      await ok.click();
      assert.deepEqual(await page.evaluate(() => window.result), {scope: 'profiles_secrets', mode: 'overwrite'});
      await page.evaluate(() => {
        document.documentElement.dataset.theme = 'light';
        const first = {job_key: 'a', name: 'Appdata', location: 'local', archive_prefix: 'appdata-backup',
          repository_key: 'local', repository: {display_name: 'Appdata Lokal'}, conflict: 'exists',
          passphrase: {package: 'included', custom_path: true, repository_exists: true,
            target_path: '/boot/config/borg-backup/secrets/.borg-passphrase-appdata_local', status: 'present_match'}};
        const jobs = [first, {...first, job_key: 'b', name: 'Dokumente', archive_prefix: 'docs-backup'},
          {...first, job_key: 'c', location: 'usb', repository_key: 'usb', repository: {display_name: 'Appdata USB'},
            passphrase: {package: 'included', repository_exists: true,
              target_path: '/boot/config/borg-backup/secrets/.borg-passphrase-usb', status: 'present_match'}}];
        window.checkComparisons = () => renderJobPassphrases(['exists', 'present_mismatch', 'missing'].map(
          status => [{...first, passphrase: {...first.passphrase, status}}]));
        window.openJobs = () => {
          window.jobResult = settingsTransferRunSecureJobsWizard({jobs, job_count: 3, passphrase_count: 2}, jobs, 'backup.jobs.enc');
        };
        window.openJobs();
      });
      await ok.click();
      const choices = page.locator('[data-jobs-secure-row-select]');
      await choices.first().waitFor();
      assert.equal(await choices.count(), 3);
      assert.equal(await ok.isDisabled(), true);
      await choices.first().check();
      const capture = async name => {
        if (process.env.BBUI_SCREENSHOT_DIR) {
          await page.locator('#settings-dialog-modal .modal').first().screenshot({path: `${process.env.BBUI_SCREENSHOT_DIR}/${name}-${language}.png`, timeout: 2500});
        }
      };
      await capture('jobs');
      const search = page.locator('[data-jobs-secure-search]');
      await search.fill('appdata');
      await page.locator('[data-import-view=passphrases]').click();
      assert(await choices.first().isHidden());
      const files = page.locator('.job-passphrase-row');
      assert.equal(await files.count(), 2);
      const shared = await files.first().innerText();
      for (const value of ['Appdata', 'Dokumente', labels.included, labels.exists, labels.customPath, '.borg-passphrase-appdata']) {
        assert(shared.includes(value), value);
      }
      for (const file of await files.all()) {
        const text = await file.innerText();
        for (const value of [labels.local, labels.exists, labels.comparison, labels.present_match]) {
          assert(text.includes(value), value);
        }
      }
      assert.equal(await page.locator('.job-comparison-summary').innerText(),
        catalog.settings.transfer.allIdentical.replace('{matched}', '2').replace('{total}', '2'));
      const comparisons = await page.evaluate(() => {
        const div = document.createElement('div');
        div.innerHTML = window.checkComparisons();
        return [...div.querySelectorAll('.job-passphrase-row .ui-badge')].map(el => el.textContent);
      });
      assert.deepEqual(comparisons, [labels.notCompared, labels.present_mismatch, labels.notCompared]);
      assert(await page.locator('.modal-body').evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      await capture('passphrases');
      await page.locator('[data-import-view=jobs]').click();
      assert(await choices.first().isChecked());
      assert.equal(await search.inputValue(), 'appdata');
      await page.locator('[name=jobs-secure-global-mode][value=overwrite] + span').click();
      await page.locator('[name=jobs-secure-scope][value=passphrases_only]').check();
      assert(await page.locator('[data-job-import-actions]').isHidden());
      await ok.click();
      await page.locator('.job-passphrase-plan').waitFor();
      assert.equal(await files.count(), 1);
      assert((await files.first().innerText()).includes(labels.skip));
      assert.equal(await page.locator('[data-settings-transfer-confirm-overwrite]').count(), 0);
      await ok.click();
      assert.deepEqual(await page.evaluate(async () => (await window.jobResult).selectedJobs), ['a']);
      await page.evaluate(() => window.openJobs());
      await page.locator('[name=jobs-secure-kind][value=complete]').check();
      await ok.click();
      await choices.first().waitFor();
      assert.equal(await page.locator('[data-jobs-secure-row-select]:checked:disabled').count(), 3);
      await page.locator('[name=jobs-secure-global-mode][value=overwrite] + span').click();
      await ok.click();
      await page.locator('.job-passphrase-plan').waitFor();
      assert.equal(await files.count(), 2);
      assert.equal(await page.locator('.settings-transfer-plan-row').count(), 3);
      assert((await files.last().innerText()).includes(labels.keep));
      assert(await ok.isDisabled());
      await page.locator('[data-settings-transfer-confirm-overwrite]').check();
      await ok.click();
      assert.deepEqual(await page.evaluate(async () => (await window.jobResult).selectedJobs), ['a', 'b', 'c']);
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
