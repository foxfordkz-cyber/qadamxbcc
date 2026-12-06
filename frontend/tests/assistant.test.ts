import assert from "node:assert/strict";
import test from "node:test";
import { NextRequest } from "next/server";
import { GET, POST } from "../src/app/api/assistant/route";
import { assistantInput, containsSecret, conversation, type AssistantTurn } from "../src/lib/assistant-contract";

const origin = "https://shield.example.kz";
const settings = {
  BCC_ENVIRONMENT: "demo", BCC_API_MODE: "live", BCC_REQUIRE_DEMO_UPSTREAM: "true", BCC_EDGE_SUBMISSION_LIMITS: "true",
  BCC_API_URL: "https://demo-api.example.kz", BCC_DEMO_PUBLIC_ORIGIN: origin, BCC_REQUEST_RATE_LIMIT_PER_MINUTE: "10000",
  BCC_DEMO_UPSTREAM_API_KEY: "transfer-test-0123456789-ABCDEFGHIJKLM",
  BCC_DEMO_UPSTREAM_SOC_KEY: "soc-test-9876543210-NOPQRSTUVWXYZabcd",
};
const visitor = "a".repeat(64);

function hosted(t: test.TestContext, upstream: (url: string, init?: RequestInit) => Response) {
  const previous = new Map(Object.keys(settings).map(key => [key, process.env[key]]));
  const originalFetch = globalThis.fetch;
  Object.assign(process.env, settings);
  const calls: { url: string; init?: RequestInit }[] = [];
  globalThis.fetch = async (url, init) => { calls.push({ url: String(url), init }); return upstream(String(url), init); };
  t.after(() => { globalThis.fetch = originalFetch; for (const [key, value] of previous) { if (value === undefined) delete process.env[key]; else process.env[key] = value; } });
  return calls;
}
const ask = (body: unknown, headers: Record<string, string> = {}) => new NextRequest(`${origin}/api/assistant`, {
  method: "POST", body: JSON.stringify(body), headers: { origin, "content-type": "application/json", "x-saq-visitor": visitor, ...headers },
});
const question = { lang: "kk", messages: [{ role: "user", content: "Банктен қоңырау шалып тұр" }] };

test("the assistant forwards one bounded conversation with the service key and the visitor hash", async t => {
  const calls = hosted(t, () => Response.json({ reply: "Тұтқаны қойыңыз." }));
  const response = await POST(ask(question));

  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { reply: "Тұтқаны қойыңыз." });
  assert.equal(calls[0].url, "https://demo-api.example.kz/api/v1/assistant/chat");
  const headers = calls[0].init?.headers as Record<string, string>;
  assert.equal(headers["X-BCC-API-Key"], settings.BCC_DEMO_UPSTREAM_API_KEY);
  assert.equal(headers["X-Saq-Visitor"], visitor);
  assert.deepEqual(JSON.parse(String(calls[0].init?.body)), question);
});

test("the assistant refuses cross-site posts, missing visitor ids and malformed conversations", async t => {
  const calls = hosted(t, () => Response.json({ reply: "x" }));
  assert.equal((await POST(ask(question, { origin: "https://evil.example" }))).status, 403);
  assert.equal((await POST(ask(question, { "x-saq-visitor": "" }))).status, 503);
  assert.equal((await POST(ask({ ...question, model: "claude-opus-5-5" }))).status, 422);
  assert.equal((await POST(ask({ lang: "kk", messages: [{ role: "assistant", content: "hi" }] }))).status, 422);
  assert.deepEqual(calls, []);
});

test("upstream limits and the spend cap become calm, typed errors", async t => {
  let next = () => Response.json({ detail: "assistantRateLimited" }, { status: 429, headers: { "Retry-After": "120" } });
  hosted(t, () => next());
  const limited = await POST(ask(question));
  assert.equal(limited.status, 429);
  assert.equal(limited.headers.get("retry-after"), "120");
  next = () => Response.json({ detail: "assistantBudgetReached" }, { status: 503 });
  assert.deepEqual(await (await POST(ask(question))).json(), { error: "budget" });
  next = () => { throw new Error("offline"); };
  assert.deepEqual(await (await POST(ask(question))).json(), { error: "unavailable" });
});

test("status follows the API and stays off when the API is unreachable", async t => {
  let enabled = true;
  hosted(t, url => { assert.match(url, /\/api\/v1\/assistant\/status$/); if (!enabled) throw new Error("down"); return Response.json({ enabled: true, model: "claude-haiku-5-5" }); });
  assert.deepEqual(await (await GET()).json(), { enabled: true });
  enabled = false;
  assert.deepEqual(await (await GET()).json(), { enabled: false });
});

test("card numbers and one-time codes never leave the browser", () => {
  assert.equal(containsSecret("Карта 4400 4301 2345 6789"), true);
  assert.equal(containsSecret("SMS код 482913 келді"), true);
  assert.equal(containsSecret("CVV: 123"), true);
  assert.equal(containsSecret("Маған 450 000 теңге аудар дейді"), false);
  assert.equal(containsSecret("Звонят с номера 505"), false);
});

test("the browser keeps the newest turns that the API accepts", () => {
  const history: AssistantTurn[] = Array.from({ length: 20 }, (_, i) => ({ role: i % 2 ? "assistant" : "user", content: "x".repeat(10) }));
  const turns = conversation(history, "соңғы сұрақ");
  assert.equal(turns.length, 11);
  assert.equal(turns[0].role, "user");
  assert.equal(turns.at(-1)?.content, "соңғы сұрақ");
  assert.equal(assistantInput.safeParse({ lang: "ru", messages: turns }).success, true);
  const long: AssistantTurn[] = Array.from({ length: 10 }, (_, i) => ({ role: i % 2 ? "assistant" : "user", content: "y".repeat(1100) }));
  assert.equal(assistantInput.safeParse({ lang: "ru", messages: conversation(long, "?") }).success, true);
});
