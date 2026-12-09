import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

// The jury's main path: a hand-made 25 000 ₸ transfer to Daniyar is approved by default,
// and the visible «call from the bank» chip turns the same transfer into a paused one.
const copy = {
  kk: { chip: "Сценарий: «банктен» қоңырау", signals: "Көрсетуге арналған белгілер", why: "Неге кідіріс" },
  ru: { chip: "Сценарий: звонок «из банка»", signals: "Сигналы для показа", why: "Почему пауза" },
} as const;
const shots = process.env.QA_OUTPUT ?? path.join(__dirname, "..", "..", ".local-checks", "bank-call-scenario");

async function open(page: Page, lang: keyof typeof copy) {
  await page.addInitScript(locale => { if (window === window.top) localStorage.setItem("bcc-shield.locale", locale); }, lang);
  await page.goto("/mobile?screen=transfer");
  await expect(page.locator(".phone-form")).toBeVisible();
}

async function sendDaniyar(page: Page) {
  await page.locator(".contact").first().click();
  await page.locator("#transfer-amount").fill("25000");
  await page.locator(".transfer-cta").click();
  const confirm = page.locator(".transfer-confirm");
  await expect(confirm).toBeEnabled();
  await confirm.click();
}

// The demo keeps transfers in server memory and an active hold on Daniyar also holds a retry,
// so every approved default transfer runs before the first paused one.
test.describe.configure({ mode: "serial" });

for (const lang of ["kk", "ru"] as const) {
  test(`${lang}: default transfer is approved, no invented signals`, async ({ page }) => {
    await open(page, lang);
    const chip = page.getByRole("button", { name: copy[lang].chip });
    await expect(chip).toBeVisible();
    await expect(chip).toHaveAttribute("aria-pressed", "false");
    await expect(page.locator(".demo-context")).not.toHaveAttribute("open", /.*/);
    await sendDaniyar(page);
    await expect(page.locator(".receipt-approved")).toBeVisible();
    await expect(page.locator("dialog[open]")).toHaveCount(0);
  });
}

for (const lang of ["kk", "ru"] as const) {
  test(`${lang}: chip → transfer to Daniyar → pause screen with «Why paused?»`, async ({ page }) => {
    await open(page, lang);
    const chip = page.getByRole("button", { name: copy[lang].chip });
    await expect(chip).toBeVisible();
    // The chip sits above the transfer form, not inside the collapsed signals block.
    const chipBox = (await chip.boundingBox())!;
    const recipientBox = (await page.locator("#recipient").boundingBox())!;
    expect(chipBox.y).toBeLessThan(recipientBox.y);
    await page.screenshot({ path: path.join(shots, `${lang}-1-chip.png`) });

    await chip.click();
    await expect(chip).toHaveAttribute("aria-pressed", "true");
    const signals = page.locator(".demo-context");
    await expect(signals).toHaveAttribute("open", "");
    await expect(signals.locator("summary")).toContainText(copy[lang].signals);
    const switches = signals.getByRole("switch");
    await expect(switches.nth(0)).toHaveAttribute("aria-checked", "true"); // active call
    await expect(switches.nth(1)).toHaveAttribute("aria-checked", "true"); // from deposit
    await page.screenshot({ path: path.join(shots, `${lang}-2-signals-on.png`), fullPage: true });

    await sendDaniyar(page);
    const dialog = page.locator("dialog[open]");
    await expect(dialog).toBeVisible();
    await expect(page.locator(".receipt-cooling_off")).toBeAttached();
    const why = dialog.locator(".ai-warning");
    await expect(why).toContainText(copy[lang].why);
    await expect(why.locator("li").first()).toBeVisible();
    await page.screenshot({ path: path.join(shots, `${lang}-3-paused.png`) });
  });
}
