import { test, expect } from "@playwright/test";

// The Decisions screen exists only in the SOC workspace. It must render inside the shell,
// not fall back to the login form (regression: 9 Dec, the screen showed "Вход в кабинет").
const proposal = (id, by) => ({
  id, kind: "stoplist_add", subject_id: "00000000-0000-4000-8000-000000000002", state: "pending_approval",
  proposed_by: by, proposed_at: "2026-12-10T08:00:00Z", decided_by: null, decided_at: null,
  decision_note: null, payload: {note: "Транзитный счёт, 12 входящих за час"},
});

for (const [width, height] of [[1280, 720], [1920, 1080]]) test(`SOC Decisions screen renders for the officer at ${width}`, async ({page, baseURL}, info) => {
  const errors = []; page.on("pageerror", e => errors.push(e.message));
  const decided = [];
  await page.route("https://wallet.test/**", async route => {
    const u = new URL(route.request().url());
    if (!u.pathname.startsWith("/mobile/v1/")) return route.fulfill({response: await route.fetch({url: new URL(u.pathname, baseURL).href})});
    const p = u.pathname.slice(11), method = route.request().method();
    if (p === "compatibility") return route.fulfill({json: {api_major: 1, minimum_android_build: 0}});
    if (p === "auth/login") return route.fulfill({json: {role: "admin", subject: "admin", token: "fixture-session"}});
    if (p === "session") return route.fulfill({json: {role: "admin", officer: "admin_demo"}});
    if (p === "api/soc/approvals") {
      const state = u.searchParams.get("state");
      return route.fulfill({json: state ? [] : [proposal("own-1", "officer:admin_demo"), proposal("other-2", "officer:officer2_demo")]
        .filter(x => !decided.includes(x.id))});
    }
    if (p.startsWith("api/soc/approvals/") && method === "POST") { decided.push(p.split("/")[3]); return route.fulfill({json: {}}); }
    if (p === "api/audit/verify") return route.fulfill({json: {ok: true, checked: 42, first_broken_id: null}});
    if (p === "wallet/soc") return route.fulfill({json: {days: 7, states: {}, case_states: {}}});
    if (p === "api/soc/feed") return route.fulfill({json: {items: [], pagination: {has_more: false, total: 0}}});
    return route.fulfill({json: {}});
  });
  await page.addInitScript(() => localStorage.setItem("qadam.language", "ru"));
  await page.setViewportSize({width, height});
  await page.goto("https://wallet.test/");
  await page.locator("[name=login]").fill("admin_demo");
  await page.locator("[name=password]").fill("fixture");
  await page.locator("#personal-login [type=submit]").click();
  await expect(page.locator(".sx-shell")).toBeVisible();
  await page.locator('[data-nav="approvals"]').first().click();
  await expect(page.locator(".sx-approvals")).toContainText("Ждут решения · 2");
  await expect(page.locator("#personal-login")).toHaveCount(0);
  await expect(page.locator('[data-approve="own-1"]')).toHaveCount(0);
  await expect(page.locator('[data-approve="other-2"]')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({path: info.outputPath(`decisions-${width}-ru.png`), animations: "disabled"});
  await page.locator('[data-approve="other-2"]').click();
  await expect(page.locator(".sx-approvals")).toContainText("Ждут решения · 1");
  await page.locator(".sx-lang").first().click();
  await expect(page.locator(".sx-approvals")).toContainText("Шешім күтеді · 1");
  await page.screenshot({path: info.outputPath(`decisions-${width}-kk.png`), animations: "disabled"});
  expect(errors).toEqual([]);
});
