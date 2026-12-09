#!/usr/bin/env node
/*
 * Layout audit: every public page x 2 widths x 2 languages.
 * Takes a full-page screenshot and reports presentation bugs that the jury would see:
 *   - horizontal scroll on the page
 *   - visible elements that stick out past the viewport
 *   - text clipped by its own box (scrollWidth > clientWidth with overflow hidden/clip)
 *   - text contrast below WCAG AA against the nearest opaque background
 *
 * Usage: node scripts/qa-layout-audit.cjs <outDir> [baseUrl] [walletUrl]
 *   baseUrl   default http://127.0.0.1:3000
 *   walletUrl default https://saq-bol-wallet-production.up.railway.app (pass "-" to skip)
 */
const { chromium } = require("@playwright/test");
const fs = require("node:fs");
const path = require("node:path");

const out = path.resolve(process.argv[2] || "layout-audit");
const base = (process.argv[3] || "http://127.0.0.1:3000").replace(/\/$/, "");
const wallet = (process.argv[4] || "https://saq-bol-wallet-production.up.railway.app").replace(/\/$/, "");
const only = process.env.ONLY ? new RegExp(process.env.ONLY) : null;

const SITE = [
  ["home", "/"],
  ["pitch", "/pitch"],
  ["mobile", "/mobile"],
  ["mobile-tour", "/mobile?tour=1"],
  ["soc", "/soc"],
  ["download-android", "/download/android"],
];
const WALLET = [
  ["wallet-signin", "/wallet/"],
  ["wallet-soc", "/soc/"],
];
const WIDTHS = [[375, 812], [1320, 900]];
const LANGS = ["kk", "ru"];

async function audit(page) {
  return page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    const issues = [];
    const describe = el => {
      const id = el.id ? `#${el.id}` : "";
      const cls = typeof el.className === "string" && el.className.trim() ? "." + el.className.trim().split(/\s+/).slice(0, 3).join(".") : "";
      const text = (el.innerText || el.getAttribute("aria-label") || "").trim().replace(/\s+/g, " ").slice(0, 60);
      return `${el.tagName.toLowerCase()}${id}${cls} "${text}"`;
    };
    const visible = el => {
      const s = getComputedStyle(el);
      if (s.visibility === "hidden" || s.display === "none" || Number(s.opacity) === 0) return false;
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0;
    };
    const se = document.scrollingElement;
    if (se.scrollWidth > vw + 1) issues.push({ kind: "hscroll", detail: `scrollWidth ${se.scrollWidth} > ${vw}` });

    const clippedByAncestor = el => {
      for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        const s = getComputedStyle(p);
        if (/(hidden|clip|auto|scroll)/.test(s.overflowX) || s.position === "fixed") return true;
      }
      return false;
    };
    const all = [...document.body.querySelectorAll("*")].filter(el => !el.closest("svg,canvas,[aria-hidden=true],.sr-only") && visible(el));
    for (const el of all) {
      const r = el.getBoundingClientRect();
      if ((r.right > vw + 2 || r.left < -2) && !clippedByAncestor(el)) {
        issues.push({ kind: "out-of-viewport", detail: `${describe(el)} [${Math.round(r.left)}..${Math.round(r.right)}]` });
      }
      const s = getComputedStyle(el);
      const hasText = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      if (hasText && /(hidden|clip)/.test(s.overflowX) && s.textOverflow !== "ellipsis" && el.scrollWidth > el.clientWidth + 2) {
        issues.push({ kind: "clipped-text", detail: `${describe(el)} ${el.scrollWidth}>${el.clientWidth}` });
      }
    }

    const parse = c => {
      const m = c.match(/rgba?\(([^)]+)\)/);
      if (!m) return null;
      const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number);
      return { r: p[0], g: p[1], b: p[2], a: p[3] === undefined ? 1 : p[3] };
    };
    const lum = ({ r, g, b }) => {
      const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
      return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
    };
    const blend = (fg, bg) => ({ r: fg.r * fg.a + bg.r * (1 - fg.a), g: fg.g * fg.a + bg.g * (1 - fg.a), b: fg.b * fg.a + bg.b * (1 - fg.a), a: 1 });
    const background = el => {
      const layers = [];
      for (let p = el; p; p = p.parentElement) {
        const s = getComputedStyle(p);
        if (s.backgroundImage && s.backgroundImage !== "none") return null; // gradient/image: cannot judge
        const c = parse(s.backgroundColor);
        if (c && c.a > 0) { layers.push(c); if (c.a >= 0.99) break; }
      }
      let bg = { r: 255, g: 255, b: 255, a: 1 };
      for (const layer of layers.reverse()) bg = blend(layer, bg);
      return bg;
    };
    const seen = new Set();
    for (const el of all) {
      const hasText = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1);
      if (!hasText) continue;
      const s = getComputedStyle(el);
      if (el.closest("[disabled],[aria-disabled=true]")) continue;
      const fg = parse(s.color);
      const bg = background(el);
      if (!fg || !bg) continue;
      const col = blend({ ...fg, a: fg.a * Number(s.opacity) }, bg);
      const [hi, lo] = [lum(col), lum(bg)].sort((a, b) => b - a);
      const ratio = (hi + 0.05) / (lo + 0.05);
      const size = parseFloat(s.fontSize);
      const large = size >= 24 || (size >= 18.66 && Number(s.fontWeight) >= 700);
      if (ratio < (large ? 3 : 4.5)) {
        const key = `${s.color}|${s.backgroundColor}|${describe(el).slice(0, 40)}`;
        if (seen.has(key)) continue;
        seen.add(key);
        issues.push({ kind: "contrast", detail: `${ratio.toFixed(2)} ${describe(el)} fg=${s.color}` });
      }
    }
    return issues;
  });
}

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const pages = [...SITE.map(([n, p]) => [n, base + p])];
  if (wallet !== "-") pages.push(...WALLET.map(([n, p]) => [n, wallet + p]));
  const report = {};
  for (const [name, url] of pages) {
    if (only && !only.test(name)) continue;
    for (const [w, h] of WIDTHS) {
      for (const lang of LANGS) {
        const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1, reducedMotion: "reduce" });
        await ctx.addInitScript(l => {
          try {
            localStorage.setItem("bcc-shield.locale", l);
            sessionStorage.setItem("bcc-shield.locale", l);
            localStorage.setItem("qadam.language", l);
          } catch { /* storage blocked */ }
        }, lang);
        const page = await ctx.newPage();
        const key = `${name}-${w}-${lang}`;
        try {
          // /pitch picks its language from ?lang=ru, not from storage.
          const target = name === "pitch" && lang === "ru" ? url + "?lang=ru" : url;
          await page.goto(target, { waitUntil: "load", timeout: 45000 }).catch(() => page.waitForTimeout(3000));
          await page.waitForTimeout(2500);
          report[key] = await audit(page);
          await page.screenshot({ path: path.join(out, `${key}.png`), fullPage: true });
        } catch (e) {
          report[key] = [{ kind: "error", detail: String(e).slice(0, 200) }];
        }
        console.log(`${key}: ${report[key].length} issue(s)`);
        await ctx.close();
      }
    }
  }
  fs.writeFileSync(path.join(out, "report.json"), JSON.stringify(report, null, 2));
  await browser.close();
})();
