import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { QUESTIONS, answered, emptyMule, freezable, looksLikeMule, muleView, requestBody } from "../www/mule.mjs";
import { markPhrases, normalizeShared } from "../www/share-inbox.mjs";

const ctx = { T: (ru) => ru, E: (v) => String(v ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";"), amount: (v) => v + " ₸", when: (v) => v, button: (a, l) => `<button data-action="${a}">${l}</button>` };

test("mule check needs every answer and flags the usual pattern", () => {
  const state = emptyMule();
  assert.equal(answered(state), false);
  for (const [key] of QUESTIONS) state.answers[key] = false;
  assert.equal(answered(state), true);
  assert.equal(looksLikeMule(state.answers), false);
  state.answers.asked_to_forward = true;
  assert.equal(looksLikeMule(state.answers), true);
  assert.match(muleView(state, null, ctx), /Похоже на схему/);
});

test("only untouched incoming credits are offered and only the chosen ones are sent", () => {
  const items = [
    { original_id: "a", review_state: "none", amount: "100", payer: { display_name: "A" }, received_at: "t" },
    { original_id: "b", review_state: "reported", amount: "200", payer: { display_name: "B" }, received_at: "t" },
    { original_id: "c", review_state: "cleared", refund_transaction_id: "r", amount: "300", payer: { display_name: "C" }, received_at: "t" },
  ];
  assert.deepEqual(freezable(items).map((i) => i.original_id), ["a"]);
  const state = { ...emptyMule(), step: 2, selected: ["a"], requestId: "req", answers: { asked_to_receive: true } };
  const body = requestBody(state);
  assert.deepEqual(body.original_ids, ["a"]);
  assert.equal(body.confirmed, true);
  assert.deepEqual(Object.keys(body.answers).sort(), QUESTIONS.map(([k]) => k).sort());
  assert.equal(body.answers.knows_sender, false);
  const html = muleView(state, { incoming: items }, ctx);
  assert.match(html, /value="a" checked/);
  assert.doesNotMatch(html, /value="b"/);
  assert.match(html, /tel:505/);
});

test("confirmation shows the date, the code and no legal threats", () => {
  const html = muleView({ ...emptyMule(), step: 3, receipt: { code: "SB-7KQ4M-9DX2A", reported_at: "06.12 · 14:44", reserved_kzt: "240000.00", available_kzt: "5" } }, null, ctx);
  assert.match(html, /SB-7KQ4M-9DX2A/);
  assert.match(html, /06\.12 · 14:44/);
  assert.match(html, /Вы сообщили сами/);
  assert.doesNotMatch(html, /уголовн|ответственност|статья|штраф|қылмыст/i);
  const kk = muleView({ ...emptyMule(), step: 3, receipt: { code: "X", reported_at: "d", reserved_kzt: "1", available_kzt: "1" } }, null, { ...ctx, T: (ru, kk) => kk });
  assert.match(kk, /Сіз өзіңіз хабарладыңыз/);
  assert.doesNotMatch(kk, /[а-яё]{4,}\s(?:вы|ваш)/i);
});

test("shared items are limited to what the message check can use", () => {
  assert.deepEqual(normalizeShared({ kind: "text", text: "  hi  " }), { kind: "text", text: "hi" });
  assert.equal(normalizeShared({ kind: "text", text: "   " }), null);
  assert.equal(normalizeShared({ kind: "text", text: "x".repeat(5000) }).text.length, 2000);
  assert.equal(normalizeShared({ kind: "image", mime: "image/gif", data: "AAAA" }), null);
  const image = normalizeShared({ kind: "image", mime: "image/jpeg", data: Buffer.from([255, 216, 255]).toString("base64") });
  assert.equal(image.file.type, "image/jpeg");
  assert.equal(image.file.size, 3);
  assert.equal(normalizeShared({ kind: "file" }), null);
  assert.equal(normalizeShared(null), null);
});

test("marked phrases keep the original text and merge overlaps", () => {
  const parts = markPhrases("Срочно переведите на безопасный счёт. СРОЧНО!", ["срочно", "безопасный счёт", "безопасный"]);
  assert.equal(parts.map((p) => p.text).join(""), "Срочно переведите на безопасный счёт. СРОЧНО!");
  assert.deepEqual(parts.filter((p) => p.marked).map((p) => p.text), ["Срочно", "безопасный счёт", "СРОЧНО"]);
});

test("Android accepts shared text and images and registers the share plugin", async () => {
  const manifest = await readFile(new URL("../android/app/src/main/AndroidManifest.xml", import.meta.url), "utf8");
  assert.match(manifest, /android\.intent\.action\.SEND[\s\S]*mimeType="text\/plain"/);
  assert.match(manifest, /android\.intent\.action\.SEND[\s\S]*mimeType="image\/\*"/);
  const activity = await readFile(new URL("../android/app/src/main/java/kz/qadamx/bccshield/MainActivity.java", import.meta.url), "utf8");
  assert.match(activity, /registerPlugin\(ShareInbox\.class\)/);
  const plugin = await readFile(new URL("../android/app/src/main/java/kz/qadamx/bccshield/ShareInbox.java", import.meta.url), "utf8");
  assert.doesNotMatch(plugin, /HttpURLConnection|OkHttp|java\.net\.URL\b/);
});
