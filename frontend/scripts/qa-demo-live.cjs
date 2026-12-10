/* /demo/live at 1920×1080 against a local production preview. The jury stand is stubbed with the
 * response shapes of backend/app/mobile_gateway/jury_autopilot.py; a second pass makes it unreachable.
 * Usage: node scripts/qa-demo-live.cjs http://127.0.0.1:3000 [screenshot-dir]
 */
const assert = require('node:assert/strict');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright-core');
require('tsx/cjs');
const { STEPS, TOTAL, JURY_ORIGIN } = require('../src/lib/demo-live.ts');

const origin = process.argv[2];
const shots = process.argv[3];
assert.ok(origin && ['localhost', '127.0.0.1'].includes(new URL(origin).hostname), 'Pass a localhost preview URL');

const results = [
  { transaction_id: '6f0c', amount_kzt: 450000, active_call: true, is_new_recipient: true, guardian: 'Алия · Demo', status: 'cooling_off', opening_balance: '1250000.00' },
  { status: 'cooling_off', risk_score: 82, cooling_off_until: '2026-12-09T18:15:00Z', codes: ['ACTIVE_CALL', 'NEW_RECIPIENT', 'FAMILY_APPROVAL_REQUIRED'], headline_kk: 'Аударым 15 минутқа кідіртілді', headline_ru: 'Перевод на паузе 15 минут', reasons_kk: ['Қоңырау кезіндегі аударым', 'Жаңа алушы', 'Жақын адамның растауы керек'], reasons_ru: ['Перевод во время звонка', 'Новый получатель', 'Нужно подтверждение близкого'] },
  { check_id: 'c1', verified: false, message_kk: 'Банк сізге қоңырау шалмаған. Қоңырауды тоқтатыңыз.', message_ru: 'Банк вам не звонил. Положите трубку.' },
  { notice_id: 'n1', state: 'NOTIFICATION_SENT', channel: 'simulated_guardian', expires_at: '2026-12-09T18:10:00Z' },
  { answer: 'suspect', state: 'SUSPICION_REPORTED', transfer: 'cooling_off' },
  { case_id: '0b7e8a51-2f6d-5c1a-9a0e-1c2d3e4f5a6b', source: 'guardian_signal', state: 'NEW', version: 1, open_cases: 1 },
  { state: 'CLOSED', reason: 'confirmed_fraud', version: 2 },
  { status: 'cancelled', opening_balance: '1250000.00', balance: '1250000.00', balance_unchanged: true, active_pause: null },
];

function stand() {
  let done = 0;
  const calls = [];
  const body = () => ({
    room: 'qa-room', run: 1, step: done, total: TOTAL, done: done === TOTAL, next: null, simulated: true, links: {},
    steps: STEPS.map((item, i) => ({ step: i + 1, key: item.key, screen: item.screen, title_kk: item.title[0], title_ru: item.title[1], caption_kk: item.caption[0], caption_ru: item.caption[1], status: i < done ? 'done' : 'pending', ...(i < done ? { latency_ms: 40 + i, result: results[i] } : {}) })),
  });
  return { calls, handle: async route => {
    const url = new URL(route.request().url());
    calls.push(route.request().method() + ' ' + url.pathname + url.search);
    const headers = { 'access-control-allow-origin': '*' };
    if (url.pathname === '/health') return route.fulfill({ headers, json: { status: 'ok' } });
    if (url.pathname.endsWith('/reset')) done = 0;
    else if (url.pathname.endsWith('/next') && Number(url.searchParams.get('step')) === done + 1) done++;
    return route.fulfill({ status: url.pathname === '/api/v1/demo/autopilot' ? 201 : 200, headers, json: body() });
  } };
}

async function run(browser, lang, online) {
  const context = await browser.newContext({ viewport: { width: 1920, height: 1080 } });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', msg => { if (msg.type() === 'error' && online) errors.push(msg.text()); });
  const fake = stand();
  await context.route(JURY_ORIGIN + '/**', online ? fake.handle : route => route.abort('connectionrefused'));
  await page.goto(new URL('/demo/live' + (lang === 'ru' ? '?lang=ru' : ''), origin).href);
  const k = lang === 'kk' ? 0 : 1;
  const mode = page.locator('.dl-root');
  await page.waitForFunction(() => document.querySelector('.dl-root')?.getAttribute('data-mode') !== 'connecting');
  assert.equal(await mode.getAttribute('data-mode'), online ? 'live' : 'offline');
  for (let step = 1; step <= TOTAL; step++) {
    await page.keyboard.press(step % 2 ? 'Space' : 'ArrowRight');
    await page.locator('.dl-caption-n', { hasText: `${step}/${TOTAL}` }).waitFor();
    await page.locator('.dl-caption h1', { hasText: STEPS[step - 1].title[k] }).waitFor();
    assert.equal(await page.locator('.dl-progress li[data-state="done"]').count(), step);
    if (online) assert.equal(await page.locator(`.dl-pane[data-active="true"]`).getAttribute('data-screen'), STEPS[step - 1].screen);
    if (shots && [2, 3, 5, 7, 8].includes(step)) { await page.waitForTimeout(600); await page.screenshot({ path: path.join(shots, `demo-live-${online ? 'live' : 'offline'}-${lang}-${step}.png`) }); }
  }
  if (online) {
    await page.locator('.dl-pane[data-screen="client"]').getByText(lang === 'kk' ? 'Баланс өзгерген жоқ' : 'Баланс не изменился', { exact: true }).waitFor();
    assert.deepEqual(fake.calls.filter(call => call.includes('/next')), Array.from({ length: TOTAL }, (_, i) => `POST /api/v1/demo/autopilot/qa-room/next?step=${i + 1}`));
  } else {
    assert.equal(await page.locator('video.dl-video, .dl-novideo').count(), 1);
  }
  await page.keyboard.press('r');
  await page.locator('.dl-caption-n', { hasText: `0/${TOTAL}` }).waitFor();
  if (online) assert.ok(fake.calls.at(-1).endsWith('/reset'));
  // The page must fit the projector without scrollbars.
  assert.deepEqual(await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]), [1920, 1080]);
  assert.deepEqual(errors, []);
  await context.close();
  console.log(`ok ${online ? 'live' : 'offline'} ${lang}`);
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const lang of ['kk', 'ru']) await run(browser, lang, true);
    await run(browser, 'kk', false);
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
