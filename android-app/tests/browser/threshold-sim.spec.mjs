import { test, expect } from "@playwright/test";
import { mkdirSync } from "node:fs";
import path from "node:path";

// Gateway fixture: a frozen synthetic sample replayed the same way the backend does.
const rows = [
  [12, false, 18000], [22, false, 45000], [31, false, 120000], [36, true, 380000], [38, true, 150000],
  [44, false, 260000], [52, true, 900000], [58, false, 75000], [63, false, 32000], [71, true, 1200000],
  [77, true, 640000], [82, false, 54000], [88, true, 2100000], [94, true, 310000], [27, false, 9000],
  [33, false, 61000], [47, false, 14000], [68, true, 480000], [19, false, 22000], [41, false, 37000],
];
function outcome(hold, block) {
  const out = {hold_threshold: hold, block_threshold: block, approved: 0, held: 0, blocked: 0, fraud_stopped: 0,
    fraud_stopped_kzt: 0, fraud_missed: 0, fraud_missed_kzt: 0, honest_paused: 0};
  let honest = 0;
  for (const [score, fraud, amount] of rows) {
    if (score >= block) out.blocked++; else if (score >= hold) out.held++; else out.approved++;
    const hit = score >= hold;
    if (fraud) { if (hit) { out.fraud_stopped++; out.fraud_stopped_kzt += amount; } else { out.fraud_missed++; out.fraud_missed_kzt += amount; } }
    else { honest++; out.honest_paused += hit; }
  }
  return {...out, fraud_stopped_kzt: out.fraud_stopped_kzt.toFixed(2), fraud_missed_kzt: out.fraud_missed_kzt.toFixed(2),
    honest_paused_per_1000: Math.round(10000 * out.honest_paused / honest) / 10, soc_cases_per_day: Math.round((out.held + out.blocked) / 30 * 10) / 10};
}
const shots = path.resolve("..", "docs", "screenshots", "final", "simulator");

test("SOC threshold simulator recomputes through the API in ru and kk", async ({page, baseURL}) => {
  test.setTimeout(60000);
  const errors = []; page.on("pageerror", e => errors.push(e.message));
  const asked = [];
  await page.route("https://wallet.test/**", async route => {
    const u = new URL(route.request().url());
    if (!u.pathname.startsWith("/mobile/v1/")) return route.fulfill({response: await route.fetch({url: new URL(u.pathname, baseURL).href})});
    const p = u.pathname.slice(11);
    if (p === "compatibility") return route.fulfill({json: {api_major: 1, minimum_android_build: 0}});
    if (p === "auth/login") return route.fulfill({json: {role: "admin", subject: "admin", token: "fixture-session"}});
    if (p === "wallet/soc/threshold-simulation") {
      const hold = Number(u.searchParams.get("hold")), block = Number(u.searchParams.get("block"));
      asked.push([hold, block]);
      return route.fulfill({json: {days: 30, sample_limit: 500, sampled: rows.length, evaluated: rows.length, fraud_confirmed: 9, honest: 11,
        first_sample_at: "2026-11-10T08:00:00Z", last_sample_at: "2026-12-09T08:00:00Z", span_days: 30,
        current: outcome(40, 75), proposed: outcome(hold, block)}});
    }
    if (p === "wallet/soc") return route.fulfill({json: {days: 30, from: "2026-11-10", states: {approved: {count: 9, amount: "400000"}, cooling_off: {count: 7, amount: "2000000"}, blocked: {count: 4, amount: "3100000"}},
      case_states: {NEW: 2, CLOSED: 9}, series: [], mean_engine_ms: 4.2, p95_engine_ms: 9.1, latency_sample_size: 20, latency_sample_limit: 500}});
    if (p === "api/soc/feed") return route.fulfill({json: {items: [], pagination: {has_more: false, total: 0}}});
    return route.fulfill({json: {}});
  });
  await page.addInitScript(() => localStorage.setItem("qadam.language", "ru"));
  await page.setViewportSize({width: 1440, height: 1000});
  await page.goto("https://wallet.test/");
  await page.locator("[name=login]").fill("admin_demo");
  await page.locator("[name=password]").fill("fixture");
  await page.locator("#personal-login [type=submit]").click();
  await expect(page.locator(".sx-shell")).toBeVisible();
  await page.locator('[data-nav="socAnalytics"]').first().click();
  const card = page.locator(".sx-sim");
  await expect(card).toContainText("Симулятор порогов");
  const current = outcome(40, 75);
  await expect(card.locator('[data-sim-current="fraud_missed"]')).toHaveText(String(current.fraud_missed));
  await page.locator('[name="sim-hold"]').fill("30");
  await expect.poll(() => asked.at(-1)).toEqual([30, 75]);
  const proposed = outcome(30, 75);
  await expect(card.locator('[data-sim-proposed="fraud_missed"]')).toHaveText(String(proposed.fraud_missed));
  await expect(card.locator('[data-sim-proposed="held"]')).toHaveText(String(proposed.held));
  await expect(card.locator("thead")).toContainText("Предлагаемые 30/75");
  await page.locator('[name="sim-block"]').fill("20");
  await expect.poll(() => asked.at(-1)).toEqual([20, 20]);
  await expect(card.locator('[name="sim-hold"]')).toHaveValue("20");
  await page.locator('[name="sim-block"]').fill("70");
  await page.locator('[name="sim-hold"]').fill("35");
  await expect.poll(() => asked.at(-1)).toEqual([35, 70]);
  const href = await card.locator("a[download]").getAttribute("href");
  const csv = decodeURIComponent(href.slice(href.indexOf(",") + 1));
  expect(csv).toContain("Предлагаемые 35/70");
  expect(csv).toContain("," + outcome(35, 70).fraud_stopped_kzt + ",");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  mkdirSync(shots, {recursive: true});
  await card.scrollIntoViewIfNeeded();
  await page.evaluate(() => { document.querySelector(".sx-sim").scrollIntoView({block: "start"}); scrollBy(0, -110); });
  await page.screenshot({path: path.join(shots, "simulator-1440-ru.jpg"), type: "jpeg", quality: 85, animations: "disabled"});
  await page.locator(".sx-lang").first().click();
  await expect(card).toContainText("Шектер симуляторы");
  await expect(card.locator("thead")).toContainText("Ұсынылған 35/70");
  await page.evaluate(() => { document.querySelector(".sx-sim").scrollIntoView({block: "start"}); scrollBy(0, -110); });
  await page.screenshot({path: path.join(shots, "simulator-1440-kk.jpg"), type: "jpeg", quality: 85, animations: "disabled"});
  await page.evaluate(() => { window.printed = []; window.print = () => window.printed.push(document.querySelector("#sim-print")?.textContent || ""); });
  await page.locator('[data-action="sim-print"]').click();
  await expect.poll(() => page.evaluate(() => window.printed.length)).toBe(1);
  const printed = await page.evaluate(() => window.printed[0]);
  expect(printed).toContain("Антифрод шектерін өзгерту");
  expect(printed).toContain("Ұсынылған 35/70");
  await expect(page.locator("#sim-print")).toHaveCount(0, {timeout: 5000});
  await page.setViewportSize({width: 390, height: 844});
  await expect(card).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.evaluate(() => { document.querySelector(".sx-sim").scrollIntoView({block: "start"}); scrollBy(0, -110); });
  await page.screenshot({path: path.join(shots, "simulator-390-kk.jpg"), type: "jpeg", quality: 80, animations: "disabled"});
  expect(errors).toEqual([]);
});
