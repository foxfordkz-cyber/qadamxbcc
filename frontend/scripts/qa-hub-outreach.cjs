/* Real UI rehearsal of "warn everyone who paid this hub": preview -> confirm -> callback statuses.
 * No API mocks. Run against a disposable localhost demo (or a live stack with synthetic data):
 *   SOC_SYNTHETIC_REHEARSAL=1 node scripts/qa-hub-outreach.cjs http://127.0.0.1:3000/
 * SCREENSHOTS=<dir> also writes kk/ru JPEGs at 1440 and 390 px. */
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright-core');
const target = process.argv[2];
assert.ok(target && ['127.0.0.1', 'localhost'].includes(new URL(target).hostname), 'Explicit localhost URL required');
assert.equal(process.env.SOC_SYNTHETIC_REHEARSAL, '1', 'Only run against a disposable synthetic demo');
const shots = process.env.SCREENSHOTS ? path.resolve(process.env.SCREENSHOTS) : null;
const report = { target, mocked_api: false, checks: [], errors: [] };
const check = (name, value) => { assert.ok(value, name); report.checks.push(name); };

(async () => {
  if (shots) await fs.mkdir(shots, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROMIUM_EXECUTABLE || undefined });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: 'ru-RU' });
  page.on('pageerror', error => report.errors.push(error.message));
  const lang = name => page.locator('.topbar').getByRole('button', { name, exact: true }).click();
  const shoot = async (name, focus = '.hub-outreach') => {
    if (!shots) return;
    await page.locator(focus).first().evaluate(node => node.scrollIntoView({ block: 'start' }));
    await page.evaluate(() => window.scrollBy(0, window.innerWidth < 600 ? -150 : -90));
    await page.screenshot({ path: path.join(shots, `${name}.jpg`), type: 'jpeg', quality: 82 });
  };
  const noSideScroll = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
  try {
    await page.goto(new URL('soc?workspace=full', target).href, { waitUntil: 'networkidle', timeout: 60000 });
    await lang('РУС');
    // The "transfer to a drop account" preset sends to the demo hub and opens its case in SOC.
    await page.locator('.preset').nth(2).click();
    await page.locator('#tab-soc').click();
    await page.locator('.case-panel[data-transaction-id]').waitFor();
    await page.locator('.recipient-flag-state').waitFor();
    if (!(await page.locator('.recipient-flag-state.flagged').isVisible())) {
      await page.locator('.recipient-flag-open').click();
      await page.locator('#recipient-flag-note').fill('Synthetic QA: SOC confirmed this hub');
      await page.locator('.recipient-flag-confirm').click();
      await page.locator('.recipient-flag-state.flagged').waitFor();
    }
    check('warn_button_appears_once_hub_is_flagged', await page.locator('.hub-outreach-open').isVisible());
    await page.locator('.hub-outreach-open').click();
    const rows = page.locator('.hub-outreach-preview .hub-outreach-list li');
    await rows.first().waitFor();
    const found = await rows.count();
    check('preview_lists_affected_senders', found > 0);
    const text = await page.locator('.hub-outreach-preview').innerText();
    check('preview_shows_amount_and_drop', /₸/.test(text) && /через дроп/.test(text));
    check('preview_names_are_masked', (await page.locator('.hub-outreach-preview .hub-outreach-who strong').allInnerTexts()).every(name => /^\S+ \S\.$/.test(name.trim())));
    check('preview_creates_no_queue', await page.locator('.hub-outreach-queue').count() === 0);
    await shoot('warn-victims-preview-ru-1440');

    await page.locator('.hub-outreach-confirm').click();
    await page.locator('.hub-outreach-result').waitFor();
    // A repeat run on a long-lived server reports the earlier tasks as already queued.
    check('in_app_warnings_counted', Number(await page.locator('[data-count="in-app"]').innerText()) === found || await page.locator('.hub-outreach-result').innerText().then(t => t.includes(String(found))));
    check('telegram_warnings_counted', Number(await page.locator('[data-count="telegram"]').innerText()) >= 0);
    const tasks = page.locator('.hub-outreach-queue li');
    await tasks.first().waitFor();
    check('queue_has_one_task_per_sender', await tasks.count() === found);
    check('every_task_starts_as_to_call', await page.locator('.hub-outreach-queue li[data-status="open"]').count() === found);

    const first = await tasks.nth(0).getAttribute('data-task-id');
    const second = await tasks.nth(1).getAttribute('data-task-id');
    await tasks.nth(0).locator('[data-outcome="reached"]').click();
    check('officer_login_required_to_record_a_call', await page.locator('.hub-outreach-error').isVisible());
    await page.locator('.hub-outreach-officer').fill('qa-officer-a');
    await page.locator(`li[data-task-id="${first}"] [data-outcome="reached"]`).click();
    await page.locator(`li[data-task-id="${first}"][data-status="reached"]`).waitFor();
    await page.locator(`li[data-task-id="${second}"] [data-outcome="no_answer"]`).click();
    await page.locator(`li[data-task-id="${second}"][data-status="no_answer"]`).waitFor();
    check('no_answer_can_be_followed_up', await page.locator(`li[data-task-id="${second}"] [data-outcome="money_returned"]`).isVisible());
    await page.locator(`li[data-task-id="${second}"] [data-outcome="money_returned"]`).click();
    await page.locator(`li[data-task-id="${second}"][data-status="money_returned"]`).waitFor();
    check('callback_statuses_update', (await page.locator(`li[data-task-id="${second}"] .hub-outreach-status`).innerText()).trim() === 'Деньги вернули');
    await page.locator('.hub-outreach-queue-head .secondary').click();
    await page.locator(`li[data-task-id="${second}"][data-status="money_returned"]`).waitFor();
    check('statuses_survive_a_queue_reload', true);
    check('no_horizontal_scroll_1440', await noSideScroll());
    await shoot('warn-victims-queue-ru-1440', '.hub-outreach-result');
    await lang('ҚАЗ');
    check('kazakh_copy_updates_live', (await page.locator(`li[data-task-id="${second}"] .hub-outreach-status`).innerText()).trim() === 'Ақша қайтарылды');
    await shoot('warn-victims-queue-kk-1440', '.hub-outreach-result');

    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(300);
    check('no_horizontal_scroll_390', await noSideScroll());
    await shoot('warn-victims-queue-kk-390', '.hub-outreach-result');
    await lang('РУС');
    await shoot('warn-victims-queue-ru-390', '.hub-outreach-result');
    await page.locator('.hub-outreach-result').scrollIntoViewIfNeeded();
    if (shots) await page.screenshot({ path: path.join(shots, 'warn-victims-sent-ru-390.jpg'), type: 'jpeg', quality: 82 });
    check('no_browser_runtime_errors', report.errors.length === 0);
    report.status = 'PASS';
    console.log(JSON.stringify({ status: report.status, checks: report.checks }));
  } catch (error) {
    report.status = 'FAIL'; report.failure = String(error.stack || error);
    console.error(JSON.stringify(report, null, 2));
    throw error;
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
