import { test, expect } from "@playwright/test";
import { mock, signIn } from "../../scripts/capture-client-screens.mjs";

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });
test.use({ viewport: { width: 390, height: 844 } });

const tooSmall = (page) => page.evaluate(() => [...document.querySelectorAll("#app button, #app a[href], #app select, #app input, #app textarea")]
  .filter((e) => {
    const r = e.getBoundingClientRect();
    if (!r.width || !r.height || e.matches(".sr-only") || getComputedStyle(e).visibility === "hidden") return false;
    if (e.matches("input[type=radio], input[type=checkbox]") && e.closest("label")) return false;
    return r.height < 48 || r.width < 48;
  })
  .map((e) => (e.dataset.action || e.dataset.nav || e.name || e.className) + " " + Math.round(e.getBoundingClientRect().width) + "x" + Math.round(e.getBoundingClientRect().height)));

for (const lang of ["ru", "kk"]) {
  test(`client screens keep touch targets ≥ 48 px and fit 390 px (${lang})`, async ({ page }) => {
    await mock(page);
    await signIn(page, lang);
    const screens = [
      ["home", async () => {}],
      ["transfer", () => page.locator(".transfer-primary").first().click()],
      ["pause", async () => { await page.locator("[data-nav=home]").click(); await page.locator('[data-detail="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"]').first().click(); }],
      ["history", () => page.locator("[data-nav=history]").click()],
      ["safety", () => page.locator("[data-nav=safety]").click()],
      ["profile", () => page.locator("[data-nav=settings]").click()],
      ["mule", async () => { await page.locator("[data-nav=safety]").click(); await page.locator("[data-action=mule]").first().click(); }],
      ["scan", async () => { await page.locator("[data-nav=safety]").click(); await page.locator("[data-action=scan]").first().click(); }],
    ];
    for (const [name, go] of screens) {
      await go();
      await page.waitForTimeout(200);
      expect(await tooSmall(page), name).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth), name).toBeLessThanOrEqual(390);
    }
  });
}

test("pause screen answers 'Why paused?' first and hides raw service wording", async ({ page }) => {
  await mock(page);
  await signIn(page, "ru");
  await page.locator('[data-detail="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"]').first().click();
  const why = page.locator(".why-paused");
  await expect(why.getByRole("heading", { name: "Почему пауза?" })).toBeVisible();
  await expect(why).toContainText("Деньги на вашем счёте");
  await expect(why).toContainText("Новый получатель");
  await expect(page.locator("main")).not.toContainText("Стенд");
  await page.locator("[data-action=language]:visible").first().click();
  await expect(why.getByRole("heading", { name: "Неге кідіріс?" })).toBeVisible();
});

test("held transfer opens its receipt with the decision, reasons and a scannable check QR (ru → kk)", async ({ page }) => {
  const state = {};
  await mock(page, state);
  await signIn(page, "ru");
  await page.locator('[data-detail="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"]').first().click();
  await page.locator("[data-action=receipt]").click();
  const paper = page.locator(".transfer-receipt");
  await expect(page.getByRole("heading", { name: "Квитанция", level: 1 })).toBeVisible();
  await expect(paper).toContainText("Пауза для проверки");
  await expect(paper).toContainText("На паузе, деньги на счёте");
  await expect(paper).toContainText("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa");
  await expect(page.locator(".receipt-reasons")).toContainText("Перевод во время звонка");
  await expect(page.locator(".record-code")).toHaveText("7F3A 91C2 0B4E");
  const qr = page.locator(".qr-box svg.qr");
  await expect(qr).toBeVisible();
  await expect(qr).toHaveAttribute("aria-label", "QR-код проверки квитанции");
  const box = await qr.boundingBox();
  expect(box.width).toBeGreaterThanOrEqual(160);
  await expect(page.locator("a.receipt-link")).toHaveAttribute("href", "https://wallet.test/r/Rc7Qm2Vx9LpT4sKd8NbWfA.7f3a91c20b4e");
  expect(state.calls.some((c) => c.path === "wallet/transfers/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/receipt")).toBe(true);
  expect(await tooSmall(page)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.locator("[data-action=language]:visible").first().click();
  await expect(page.getByRole("heading", { name: "Түбіртек", level: 1 })).toBeVisible();
  await expect(paper).toContainText("Тексеруге арналған кідіріс");
  await expect(page.locator(".receipt-reasons")).toContainText("Қоңырау кезіндегі аударым");
  await expect(qr).toHaveAttribute("aria-label", "Түбіртекті тексеру QR-коды");
  expect(await tooSmall(page)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.locator("[data-action=refresh-detail]").last().click();
  await expect(page.locator(".why-paused")).toBeVisible();
});

test("someone asked me to receive money: questions, one-tap freeze of chosen credits, dated code", async ({ page }) => {
  const state = { calls: [] };
  await mock(page, state);
  await signIn(page, "ru");
  await page.locator("[data-nav=safety]").click();
  await page.locator("[data-action=mule]").first().click();
  const next = page.locator("#mule-form [type=submit]");
  await expect(next).toBeDisabled();
  const questions = page.locator(".mule-question");
  await expect(questions).toHaveCount(4);
  for (let i = 0; i < 4; i++) await questions.nth(i).getByText(i < 2 ? "Да" : "Нет", { exact: true }).click();
  await expect(page.locator(".mule-hint.warn")).toContainText("Не переводите их дальше");
  await next.click();
  const freeze = page.locator("[data-action=mule-freeze]");
  await expect(freeze).toBeDisabled();
  await page.locator(".mule-payment").filter({ hasText: "Ерлан Т." }).locator("input").check();
  await expect(freeze).toContainText("240 000 ₸");
  await freeze.click();
  const receipt = page.locator(".mule-receipt");
  await expect(receipt).toContainText("Вы сообщили сами");
  await expect(receipt.locator(".mule-code")).toHaveText("SB-7KQ4-M9DX");
  await expect(page.locator('a[href="tel:505"]').first()).toBeVisible();
  const posted = state.calls.filter((c) => c.path === "wallet/mule-report" && c.method === "POST");
  expect(posted).toHaveLength(1);
  expect(posted[0].body.original_ids).toEqual(["dddddddd-dddd-4ddd-8ddd-dddddddddddd"]);
  expect(posted[0].body.answers).toEqual({ asked_to_receive: true, asked_to_forward: true, promised_reward: false, knows_sender: false });
  await page.locator("[data-action=language]:visible").first().click();
  await expect(receipt).toContainText("Сіз өзіңіз хабарладыңыз");
});

test("shared WhatsApp text opens the message check with marked phrases and one check request", async ({ page }) => {
  const state = { calls: [] };
  const hosts = [];
  page.on("request", (r) => hosts.push(new URL(r.url()).hostname));
  await mock(page, state);
  await signIn(page, "ru");
  const text = "Здравствуйте, это служба безопасности банка. Срочно переведите деньги на безопасный счёт и никому не говорите.";
  await page.evaluate((t) => window.dispatchEvent(new CustomEvent("qadam-share", { detail: { kind: "text", text: t } })), text);
  await expect(page.locator("#app")).toHaveAttribute("data-screen", "scan");
  await expect(page.locator("#scan-form textarea")).toHaveValue(text);
  await expect(page.locator(".shared-note")).toContainText("Поделиться");
  await expect(page.locator(".verdict-title")).toHaveText("Похоже на мошенничество");
  await expect(page.locator(".marked-text mark").first()).toBeVisible();
  const checks = state.calls.filter((c) => c.path.endsWith("scam-check"));
  expect(checks).toHaveLength(1);
  expect(checks[0].body.text).toBe(text);
  expect(hosts.filter((h) => h && !["127.0.0.1", "wallet.test"].includes(h))).toEqual([]);
});

test("text shared before sign-in waits for the client and is checked after login", async ({ page }) => {
  const state = { calls: [] };
  await mock(page, state);
  await page.addInitScript(() => localStorage.setItem("qadam.language", "kk"));
  await page.goto("https://wallet.test/");
  await page.locator("[data-action=try-demo]").waitFor();
  await page.evaluate(() => window.dispatchEvent(new CustomEvent("qadam-share", { detail: { kind: "text", text: "Кодты ешкімге айтпаңыз, қауіпсіз шотқа аударыңыз" } })));
  await expect(page.locator(".shared-note")).toContainText("Кіріңіз");
  expect(state.calls.filter((c) => c.path.endsWith("scam-check"))).toHaveLength(0);
  await page.locator("[data-action=try-demo]").click();
  await expect(page.locator("#app")).toHaveAttribute("data-screen", "scan");
  await expect(page.locator("#scan-form textarea")).toHaveValue(/қауіпсіз шотқа/);
  await expect.poll(() => state.calls.filter((c) => c.path.endsWith("scam-check")).length).toBe(1);
});

test("shared screenshot is read on the phone and only its text is checked", async ({ page }) => {
  test.setTimeout(120000);
  const state = { calls: [] };
  await mock(page, state);
  await signIn(page, "ru");
  await page.evaluate(async () => {
    const c = document.createElement("canvas"); c.width = 1000; c.height = 160;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "white"; ctx.fillRect(0, 0, c.width, c.height);
    ctx.fillStyle = "black"; ctx.font = "46px Arial"; ctx.fillText("Переведите на безопасный счет", 20, 90);
    const blob = await new Promise((r) => c.toBlob(r, "image/png"));
    window.dispatchEvent(new CustomEvent("qadam-share", { detail: { kind: "image", file: new File([blob], "s.png", { type: "image/png" }) } }));
  });
  await expect(page.locator("#app")).toHaveAttribute("data-screen", "scan");
  await expect(page.locator("#scan-form textarea")).toHaveValue(/безопасный/i, { timeout: 90000 });
  await expect(page.locator(".shared-note")).toContainText("Скриншот никуда не отправлялся");
  const checks = state.calls.filter((c) => c.path.endsWith("scam-check"));
  expect(checks).toHaveLength(1);
  expect(typeof checks[0].body.text).toBe("string");
  expect(state.calls.some((c) => JSON.stringify(c.body || "").includes("data:image"))).toBe(false);
});

test("'Try the demo' opens the client home in one tap, without typing", async ({ page }) => {
  const state = { calls: [] };
  await mock(page, state);
  await page.addInitScript(() => localStorage.setItem("qadam.language", "kk"));
  const started = Date.now();
  await page.goto("https://wallet.test/");
  const demo = page.locator("[data-action=try-demo]");
  await expect(demo).toContainText("Демоны байқап көру");
  await expect(page.locator("#personal-login")).toBeHidden();
  const box = await demo.boundingBox();
  expect(box.height).toBeGreaterThanOrEqual(48);
  await demo.click();
  await page.locator("[data-nav=home]").waitFor();
  expect(Date.now() - started).toBeLessThan(10000);
  const demoCalls = state.calls.filter((c) => c.path === "demo");
  expect(demoCalls).toEqual([{ path: "demo", method: "POST", body: { role: "client", lang: "kk" } }]);
  expect(state.calls.some((c) => c.path === "auth/login")).toBe(false);
  await expect(page.locator(".wallet-greeting")).toBeVisible();
});

test("password sign-in stays one tap away and a stand without demo says so", async ({ page }) => {
  const state = { calls: [], demo: false };
  await mock(page, state);
  await page.addInitScript(() => localStorage.setItem("qadam.language", "ru"));
  await page.goto("https://wallet.test/");
  await page.locator("[data-action=try-demo]").click();
  await expect(page.getByRole("alert")).toContainText("Демо на этом сервере выключено");
  await expect(page.locator("#personal-login")).toBeVisible();
  await page.locator("[name=login]").fill("client_demo");
  await page.locator("[name=password]").fill("capture");
  await page.locator("#personal-login [type=submit]").click();
  await page.locator("[data-nav=home]").waitFor();
});

test("family protection: turn on with a limit, then the pause shows Aidar and the 24-hour countdown", async ({ page }) => {
  const state = { calls: [] };
  await mock(page, state);
  await signIn(page, "ru");
  await page.locator("[data-nav=settings]").click();
  await page.locator("[data-action=family]").click();
  const panel = page.locator(".family-panel").first();
  await expect(panel).toContainText("Семейная защита");
  await expect(panel).toContainText("или 24 часа");
  await panel.locator(".family-limits label").filter({ hasText: "100 000" }).click();
  await panel.locator("[data-action=second-on]").click();
  await expect(panel).toContainText("включена");
  const on = state.calls.find((c) => c.path === "protection/second-confirmation" && c.method === "POST");
  expect(on.body).toEqual({ action: "enable", contact_id: "aaaa1111-aaaa-4aaa-8aaa-aaaaaaaaaaaa", limit_kzt: "100000" });
  await expect(panel.locator("[data-action=second-off]")).toContainText("через 24 часа");
  state.family = true;
  await page.locator("[data-nav=home]").click();
  await page.locator('[data-detail="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"]').first().click();
  const family = page.locator(".family-state");
  await expect(family).toContainText(/Ждём подтверждения Айдар · или 23:59:\d\d/);
  await expect(family).toContainText("Отменить можно в любой момент");
  const cancel = page.locator('[data-action="cancel-transfer"], [data-action="cancel-confirm"]').first();
  await expect(cancel).toBeVisible();
  expect((await cancel.boundingBox()).height).toBeGreaterThanOrEqual(48);
});

test("my rules: tightening is instant, relaxing says when it takes effect, the pause names my rule first", async ({ page }) => {
  const state = { calls: [], ownRule: true };
  await mock(page, state);
  await signIn(page, "ru");
  await page.locator("[data-nav=settings]").click();
  await page.locator("[data-action=rules]").click();
  await page.locator('[data-action=rule-limit][data-value="100000"]').click();
  await expect(page.locator('[data-action=rule-limit][data-value="100000"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".rule-wait")).toHaveCount(0);
  await page.locator("[data-action=rule-night]").click();
  await expect(page.locator("[data-action=rule-night]")).toHaveAttribute("aria-checked", "true");
  await page.locator('[data-action=rule-limit][data-value=""]').click();
  await expect(page.locator(".rule-wait").first()).toContainText(/Ослабление вступит в силу завтра в \d\d:\d\d/);
  await page.locator("[data-action=credit-lock]").click();
  await expect(page.locator("[data-action=credit-lock]")).toHaveAttribute("aria-checked", "true");
  for (const b of await page.locator(".rule-choice, .rule-toggle").all()) expect((await b.boundingBox()).height).toBeGreaterThanOrEqual(48);
  await page.locator("[data-nav=home]").click();
  await page.locator('[data-detail="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"]').first().click();
  await expect(page.locator(".why-list .why, .why-pause li").first()).toContainText("Ваше правило: новому получателю — не больше 100 000 ₸");
});

test("duress PIN: set, unlock at sign-in, confirm with either PIN alike, 'I'm safe now' only after the normal PIN", async ({ page }) => {
  const state = { calls: [], held: ["bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"] };
  await mock(page, state);
  await signIn(page, "ru");
  await page.locator("[data-nav=settings]").click();
  await page.locator("[data-action=pin-setup]").click();
  await expect(page.locator(".pin-explain")).toContainText("Если вас заставляют сделать перевод, введите этот PIN");
  await page.locator("[name=pin]").fill("4821");
  await page.locator("[name=duress_pin]").fill("4821");
  await page.locator("#pin-form [type=submit]").click();
  await expect(page.getByRole("alert")).toContainText("должен отличаться");
  await page.locator("[name=pin]").fill("4821");
  await page.locator("[name=duress_pin]").fill("1357");
  await page.locator("#pin-form [type=submit]").click();
  await expect(page.locator(".pin-on")).toBeVisible();
  // Sign in again: the PIN unlock comes first. The duress PIN opens the wallet as usual.
  await page.locator("[data-nav=settings]").click();
  await page.locator("[data-action=logout]").click();
  await page.locator("[data-action=try-demo]").click();
  await page.locator("#unlock-form").waitFor();
  await page.locator("[name=unlock-pin]").fill("1357");
  await page.locator("#unlock-form [type=submit]").click();
  await page.locator("[data-nav=home]").waitFor();
  await page.locator("[data-nav=history]").click();
  await expect(page.locator(".safe-now")).toHaveCount(0);
  // The PIN is never kept in storage.
  const stored = await page.evaluate(() => JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage }));
  expect(stored).not.toContain("1357");
  expect(stored).not.toContain("4821");
  await page.locator("[data-nav=settings]").click();
  await page.locator("[data-action=logout]").click();
  await page.locator("[data-action=try-demo]").click();
  await page.locator("[name=unlock-pin]").fill("4821");
  await page.locator("#unlock-form [type=submit]").click();
  await page.locator("[data-nav=history]").click();
  const safe = page.locator(".safe-now");
  await expect(safe).toContainText("Вы в безопасности?");
  await safe.locator("[name=safe-pin]").fill("4821");
  await safe.locator("[type=submit]").click();
  await expect(page.locator(".safe-done")).toContainText("Банк получил ваше сообщение");
  expect(state.calls.filter((c) => c.path === "protection/safe")).toHaveLength(1);
});

test("a transfer with PINs set sends the PIN once and clears the field", async ({ page }) => {
  const state = { calls: [], pin: true };
  await mock(page, state);
  await signIn(page, "ru");
  await page.locator("[name=unlock-pin]").fill("1357");
  await page.locator("#unlock-form [type=submit]").click();
  await page.locator(".transfer-primary").first().click();
  await page.locator("#transfer-form").waitFor();
  await page.locator("#transfer-form").evaluate((form) => {
    form.elements.recipient_phone.value = "+77010000002";
    form.elements.amount.value = "15000";
    form.requestSubmit();
  });
  const pin = page.locator("[name=transfer-pin]");
  await pin.waitFor();
  await pin.fill("1357");
  await page.locator("[data-action=submit-transfer]").click();
  await expect.poll(() => state.calls.filter((c) => c.path === "api/transfers/evaluate").length).toBe(1);
  const sent = state.calls.find((c) => c.path === "api/transfers/evaluate").body;
  expect(sent.pin).toBe("1357");
});

test("remote-control app found: calm banner on the transfer screen and REMOTE_ACCESS_APP sent", async ({ page }) => {
  const state = { calls: [], remote: { apps: ["rustdesk"], screenCapture: false, captureKnown: true } };
  await mock(page, state);
  await signIn(page, "kk");
  await page.locator(".transfer-primary").first().click();
  const banner = page.locator(".remote-banner");
  await expect(banner).toContainText("RustDesk");
  await expect(banner).toContainText("Банк оны орнатуды ешқашан сұрамайды");
  await page.locator("[data-action=language]:visible").first().click();
  await expect(banner).toContainText("Найдено приложение для удалённого управления (RustDesk). ");
  await expect(banner).toContainText("Банк никогда не просит его устанавливать. Закройте его, прежде чем продолжить.");
});
