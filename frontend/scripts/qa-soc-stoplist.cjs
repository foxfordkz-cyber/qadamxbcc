/* SOC stop-list rehearsal against an isolated synthetic localhost demo (BCC_API_MODE=demo), no API mocks.
 * Usage: node scripts/qa-soc-stoplist.cjs http://127.0.0.1:3107/
 * Proposes as one officer, checks the proposer cannot approve (with a visible reason), approves as a
 * second officer, then saves kk/ru screenshots at 1440 and 390 px with no horizontal scroll. */
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || '@playwright/test');
const target = process.argv[2];
assert.ok(target && ['127.0.0.1', 'localhost'].includes(new URL(target).hostname), 'Explicit localhost URL required');
const output = path.resolve(process.env.QA_OUTPUT || path.join(__dirname, '../../docs/screenshots/final/stoplist'));
const FRIEND = '00000000-0000-4000-8000-000000000002';
const checks = [];
const check = (name, value) => { assert.ok(value, name); checks.push(name); };

async function open(browser, width, lang) {
  const page = await browser.newPage({ viewport: { width, height: width < 600 ? 844 : 1000 }, locale: lang === 'kk' ? 'kk-KZ' : 'ru-RU' });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(new URL('soc', target).href, { waitUntil: 'networkidle', timeout: 90000 });
  await page.getByRole('button', { name: lang === 'kk' ? 'ҚАЗ' : 'РУС', exact: true }).first().click();
  await page.getByTestId('soc-mode-stoplist').click();
  await page.getByTestId('stoplist-officer').waitFor();
  return { page, errors };
}
const noHorizontalScroll = page => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);

(async () => {
  await fs.mkdir(output, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROMIUM_EXECUTABLE || undefined });
  try {
    // Four-eyes flow, in Russian at desktop width.
    const { page, errors } = await open(browser, 1440, 'ru');
    await page.getByTestId('stoplist-officer').fill('alice.k');
    await page.getByTestId('stoplist-recipient').fill(FRIEND);
    await page.getByTestId('stoplist-note').fill('Синтетический QA: два пакета инцидентов');
    await page.getByTestId('stoplist-propose').click();
    await page.getByTestId('stoplist-notice').filter({ hasText: 'Предложение создано' }).waitFor();
    const proposal = page.locator(`[data-testid="stoplist-proposal"][data-recipient-id="${FRIEND}"]`);
    await proposal.waitFor();
    check('proposer_cannot_approve', await proposal.getByTestId('stoplist-approve').isDisabled());
    check('reason_is_shown', (await proposal.getByTestId('stoplist-approve-reason').innerText()).includes('другой сотрудник'));
    await page.getByTestId('stoplist-officer').fill('bob.s');
    await proposal.getByTestId('stoplist-approve').waitFor({ state: 'visible' });
    await page.waitForFunction(id => !document.querySelector(`[data-testid="stoplist-proposal"][data-recipient-id="${id}"] [data-testid="stoplist-approve"]`)?.hasAttribute('disabled'), FRIEND);
    await proposal.getByTestId('stoplist-approve').click();
    await page.getByTestId('stoplist-notice').filter({ hasText: 'Подтверждено' }).waitFor();
    const entry = page.locator(`[data-testid="stoplist-entry"][data-recipient-id="${FRIEND}"]`);
    await entry.waitFor();
    check('second_officer_activates_entry', (await entry.innerText()).includes('Подтверждено'));
    await page.getByTestId('stoplist-search').fill('4400 0002');
    check('search_by_card_mask', await page.getByTestId('stoplist-entry').count() === 1);
    await page.getByTestId('stoplist-search').fill('');
    check('no_page_errors', errors.length === 0);
    await page.close();

    for (const lang of ['ru', 'kk']) for (const width of [1440, 390]) {
      const { page: shot } = await open(browser, width, lang);
      if (width === 390) await shot.getByTestId('stoplist-officer').fill('bob.s');
      await shot.locator('[data-testid="stoplist-entry"]').first().waitFor();
      check(`no_horizontal_scroll_${lang}_${width}`, await noHorizontalScroll(shot));
      const section = shot.locator('.soc-stoplist');
      await section.scrollIntoViewIfNeeded();
      await shot.screenshot({ path: path.join(output, `stoplist-${lang}-${width}.jpg`), type: 'jpeg', quality: 80, fullPage: true });
      await shot.close();
    }
  } finally { await browser.close(); }
  console.log(JSON.stringify({ target, checks, output }, null, 2));
})().catch(error => { console.error(error); process.exit(1); });
