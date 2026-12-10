import { test, expect } from "@playwright/test";

// Projector run for the jury: the model-ranked queue puts the riskiest transfer first, and the
// first feed rows show on a 1280×720 wall screen without scrolling.
const row = (id, score, amount, name) => ({transaction_id: id, amount, status: score >= 75 ? "blocked" : "approved", risk_score: score,
  created_at: "2026-12-10T10:00:00Z", sender: {id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", full_name: "Учебный клиент"},
  recipient: {id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc", full_name: name}, reasons: []});
const recent = [row("11111111-1111-4111-8111-111111111111", 5, "12000", "Новый Получатель"), row("22222222-2222-4222-8222-222222222222", 88, "900000", "Рискованный Получатель")];

test("SOC projector: model-ranked queue first, rows above the fold at 1280×720", async ({page, baseURL}) => {
  const errors = []; page.on("pageerror", e => errors.push(e.message));
  const orders = [];
  await page.route("https://wallet.test/**", async route => {
    const u = new URL(route.request().url());
    if (!u.pathname.startsWith("/mobile/v1/")) return route.fulfill({response: await route.fetch({url: new URL(u.pathname, baseURL).href})});
    const p = u.pathname.slice(11);
    if (p === "compatibility") return route.fulfill({json: {api_major: 1, minimum_android_build: 0}});
    if (p === "auth/login") return route.fulfill({json: {role: "admin", subject: "admin", token: "fixture-session"}});
    if (p === "wallet/soc") return route.fulfill({json: {days: 7, states: {blocked: {count: 1, amount: "900000"}}, case_states: {NEW: 1}, blocked_recipients: 1}});
    if (p === "api/soc/feed") {
      const order = u.searchParams.get("order") || "recent"; orders.push(order);
      const items = order === "risk" ? [...recent].sort((a, b) => b.risk_score - a.risk_score) : recent;
      return route.fulfill({json: {items, pagination: {has_more: false, total: items.length}}});
    }
    return route.fulfill({json: {}});
  });
  await page.addInitScript(() => localStorage.setItem("qadam.language", "ru"));
  await page.setViewportSize({width: 1280, height: 720});
  await page.goto("https://wallet.test/");
  await page.locator("[name=login]").fill("admin_demo");
  await page.locator("[name=password]").fill("fixture");
  await page.locator("#personal-login [type=submit]").click();
  await expect(page.locator(".sx-shell")).toBeVisible();
  await expect(page.locator(".sx-row").first()).toContainText("Новый П.");
  await page.locator("[data-action=projector]").first().click();
  const sort = page.locator("[data-action=feed-order]");
  await expect(sort).toHaveText(/Сначала новые/);
  await sort.click();
  await expect(sort).toHaveAttribute("aria-pressed", "true");
  await expect(sort).toHaveText(/По риску ML/);
  await expect(page.locator(".sx-row").first()).toContainText("Рискованный П.");
  expect(orders.at(-1)).toBe("risk");
  const first = await page.locator(".sx-row").first().boundingBox();
  expect(first.y + first.height).toBeLessThanOrEqual(720);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.locator(".sx-lang").first().click();
  await expect(sort).toHaveText(/ML тәуекелі бойынша/);
  await sort.click();
  await expect(page.locator(".sx-row").first()).toContainText("Новый П.");
  expect(orders.at(-1)).toBe("recent");
  expect(errors).toEqual([]);
});
