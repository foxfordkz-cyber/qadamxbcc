// Screenshots every /pitch slide at 1920×1080 in kk and ru, after its entrance animation has played.
// BASE=http://localhost:3000 OUT=pitchshots node scripts/pitch-deck/capture.cjs  (ONLY=8,13 LANGS=kk for a subset)
const { chromium } = require('playwright');
(async () => {
  const out = process.env.OUT || 'pitchshots';
  const base = process.env.BASE || 'http://localhost:3000';
  require('fs').mkdirSync(out, { recursive: true });
  const langs = (process.env.LANGS || 'kk,ru').split(',');
  const only = process.env.ONLY ? process.env.ONLY.split(',').map(Number) : null;
  const browser = await chromium.launch();
  for (const lang of langs) {
    const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
    const errors = [];
    page.on('pageerror', e => errors.push(String(e)));
    await page.goto(`${base}/pitch${lang === 'ru' ? '?lang=ru' : ''}`, { waitUntil: 'networkidle', timeout: 180000 });
    await page.waitForTimeout(3000);
    const n = await page.locator('.sh-slide').count();
    for (let i = 1; i <= n; i++) {
      if (i > 1) await page.keyboard.press('ArrowRight');
      if (only && !only.includes(i)) continue;
      await page.waitForTimeout(Number(process.env.WAIT || 6200));
      await page.screenshot({ path: `${out}/${lang}-${String(i).padStart(2, '0')}.png` });
      // overflow check inside the active slide
      const over = await page.evaluate(() => {
        const s = document.querySelector('.sh-slide[data-on]');
        const r = s.getBoundingClientRect(); const bad = [];
        for (const el of s.querySelectorAll('*')) { const b = el.getBoundingClientRect(); if (b.width && (b.right > r.right + 1 || b.bottom > r.bottom + 1) && getComputedStyle(el).visibility !== 'hidden') bad.push(el.className && String(el.className).slice(0, 40)); }
        return bad.slice(0, 5);
      });
      if (over.length) console.log(lang, i, 'overflow', over.join(' | '));
    }
    console.log(lang, 'slides', n, 'errors', errors.length, errors.slice(0, 2).join(' / '));
    if (errors.length) process.exitCode = 1;
    await page.close();
  }
  await browser.close();
})();
