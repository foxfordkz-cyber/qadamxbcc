// Records the /mobile?tour=1 tour holding each screen for a given number of seconds.
// node record-paced.mjs <outDir> <lang> <sec1,sec2,...>   (7 screens: 6 steps + final)
import { createRequire } from "node:module";
import { mkdirSync, renameSync, readdirSync, rmSync } from "node:fs";
import path from "node:path";

const require = createRequire(new URL("../../frontend/package.json", import.meta.url));
const { chromium } = require("playwright");
const SITE = process.env.SITE || "https://saq-bol-bcc.zerdeliportald.workers.dev";
const [, , OUT, lang, secs] = process.argv;
const holds = secs.split(",").map(Number);

const dir = path.join(OUT, `raw-${lang}`);
rmSync(dir, { recursive: true, force: true });
mkdirSync(dir, { recursive: true });
const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
const context = await browser.newContext({ viewport: { width: 1280, height: 720 }, recordVideo: { dir, size: { width: 1280, height: 720 } } });
const page = await context.newPage();
const t0 = Date.now();
await page.goto(`${SITE}/mobile?tour=1&lang=${lang}`, { waitUntil: "networkidle" });
await page.getByRole("button", { name: lang === "kk" ? "ҚАЗ" : "РУС" }).click();
const next = page.getByRole("button", { name: lang === "kk" ? "Келесі" : "Далее" });
await next.waitFor({ timeout: 90_000 });
await page.waitForTimeout(600);
const start = (Date.now() - t0) / 1000;  // video time when screen 1 is ready
const marks = [start];
for (let i = 0; i < holds.length; i++) {
  await page.waitForTimeout(holds[i] * 1000);
  if (i < holds.length - 1) {
    await next.click();
    marks.push((Date.now() - t0) / 1000);
  }
}
await context.close();
await browser.close();
const file = readdirSync(dir).find((n) => n.endsWith(".webm"));
renameSync(path.join(dir, file), path.join(OUT, `tour-${lang}-raw.webm`));
rmSync(dir, { recursive: true, force: true });
console.log(JSON.stringify({ start, marks }));
