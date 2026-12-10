// Records the public in-browser tour (/mobile?tour=1) as a backup video, one file per language.
// Usage: node scripts/record-tour.mjs deliverables/demo   (needs frontend/node_modules and Chrome)
import { createRequire } from "node:module";
import { mkdirSync, renameSync, readdirSync, rmSync } from "node:fs";
import path from "node:path";

const require = createRequire(new URL("../frontend/package.json", import.meta.url));
const { chromium } = require("playwright");

const SITE = process.env.SAQ_BOL_SITE ?? "https://saq-bol-bcc.zerdeliportald.workers.dev";
const OUT = process.argv[2];
const DWELL = 4500;

for (const lang of ["kk", "ru"]) {
  const dir = path.join(OUT, lang);
  mkdirSync(dir, { recursive: true });
  const browser = await chromium.launch({ channel: "chrome" });
  const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, recordVideo: { dir, size: { width: 1280, height: 720 } }, locale: lang === "kk" ? "kk-KZ" : "ru-RU" });
  const page = await context.newPage();
  await page.goto(`${SITE}/mobile?tour=1&lang=${lang}`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: lang === "kk" ? "ҚАЗ" : "РУС" }).click();
  const next = page.getByRole("button", { name: lang === "kk" ? "Келесі" : "Далее" });
  await next.waitFor({ timeout: 90_000 });
  let steps = 0;
  await page.waitForTimeout(DWELL);
  while (steps < 20 && await next.isVisible().catch(() => false) && await next.isEnabled().catch(() => false)) {
    await next.click();
    steps += 1;
    await page.waitForTimeout(DWELL);
  }
  await page.waitForTimeout(2500);
  const title = await page.title();
  await context.close();
  await browser.close();
  const file = readdirSync(dir).find((name) => name.endsWith(".webm"));
  renameSync(path.join(dir, file), path.join(OUT, `saq-bol-tour-${lang}.webm`));
  rmSync(dir, { recursive: true, force: true });
  console.log(`${lang}: ${steps} steps, last page "${title}"`);
}
