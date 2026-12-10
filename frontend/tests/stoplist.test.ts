import assert from "node:assert/strict";
import test from "node:test";
import { NextRequest } from "next/server";
import { GET, POST } from "../src/app/api/v1/[...path]/route";
import { ids } from "../src/lib/demo-ids";
import { approveBlock, matchesStoplist, officerIdentity, reporterKey, stoplistReporters, stoplistRoute, timeLeft } from "../src/lib/stoplist";
import { resetStoplistDemo } from "../src/lib/stoplist-demo";
import { stoplistText } from "../src/lib/stoplist-copy";

function withEnv(t: { after: (fn: () => void) => void }, settings: Record<string, string>) {
  const previous = new Map(Object.keys(settings).map(key => [key, process.env[key]]));
  const originalFetch = globalThis.fetch;
  Object.assign(process.env, settings);
  t.after(() => { globalThis.fetch = originalFetch; for (const [key, value] of previous) { if (value === undefined) delete process.env[key]; else process.env[key] = value; } });
}

test("search finds an entry by card, phone or account mask, and by a full number", () => {
  const row = { recipient_id: ids.stranger, card_masked: "4400 •••• •••• 0003", recipient: { display_name: "Алексей К.", iban_masked: "KZ** •••• 0003", phone_masked: "+7 ••• ••• 00 03" } };
  for (const query of ["0003", "4400 •••• 0003", "4400000000000003", "+7 ••• 00 03", "77010000003", "KZ** 0003", "Алексей", ""]) assert.equal(matchesStoplist(row, query), true, query);
  for (const query of ["0004", "4500000000000003", "Марат", "9"]) assert.equal(matchesStoplist(row, query), false, query);
});

test("approve is refused, with a reason, to the proposer and to an officer whose report is evidence", async () => {
  const mine = { proposed_by: "officer:alice.k", officer_keys: [] };
  assert.equal(await approveBlock(mine, ""), "officerMissing");
  assert.equal(await approveBlock(mine, "Alice.K"), "ownProposal");
  assert.equal(await approveBlock(mine, "bob.s"), null);
  const evidence = { proposed_by: "system:stoplist", officer_keys: [await reporterKey(officerIdentity("bob.s"))] };
  assert.equal(await approveBlock(evidence, "bob.s"), "ownEvidence");
  assert.equal(await approveBlock(evidence, "carol"), null);
  // Same digest as backend stoplist.reporter_key: sha256(identity)[:32].
  assert.equal(await reporterKey("officer:officer.alice"), "0f84e04847bdb0e73b4911f7f51562a4");
  for (const key of ["ownProposal", "ownEvidence", "officerMissing", "reportedBy"] as const) {
    assert.notEqual(stoplistText("kk", key), stoplistText("ru", key));
  }
});

test("time left counts down from the server's 72 h expiry and held transfers name the reporters", () => {
  const now = Date.parse("2026-12-09T12:00:00Z");
  assert.deepEqual(timeLeft("2026-12-11T13:30:00Z", now), { seconds: 49.5 * 3600, hours: 49, minutes: 30, share: 49.5 / 72 });
  assert.equal(timeLeft("2026-12-09T11:00:00Z", now).seconds, 0);
  assert.equal(stoplistReporters([{ code: "RECIPIENT_STOPLISTED", evidence: { n: 3, window_hours: 72 } }]), 3);
  assert.equal(stoplistReporters([{ code: "NEW_RECIPIENT" }]), null);
  assert.equal(stoplistRoute(`soc/stoplist/${ids.hub}/renew`, "POST")?.kind, "renew");
  assert.equal(stoplistRoute(`soc/stoplist/${ids.hub}/renew`, "GET"), null);
  assert.equal(stoplistRoute("soc/stoplist/../approvals", "POST"), null);
});

test("demo BFF: propose → self-approval refused → second officer approves → renew → remove", async t => {
  withEnv(t, { BCC_API_MODE: "demo", BCC_REQUEST_RATE_LIMIT_PER_MINUTE: "10000" });
  resetStoplistDemo();
  const origin = "http://127.0.0.1:3000";
  const call = async (method: "GET" | "POST", route: string, officer?: string, body?: unknown) => {
    const [pathname] = route.split("?");
    const request = new NextRequest(`${origin}/api/v1/${route}`, { method, headers: { host: "127.0.0.1:3000", origin, "content-type": "application/json", ...(officer ? { "x-soc-officer": officer } : {}) }, body: body === undefined ? undefined : JSON.stringify(body) });
    const response = await (method === "GET" ? GET : POST)(request, { params: Promise.resolve({ path: pathname.split("/") }) });
    return { status: response.status, body: await response.json() };
  };
  const proposal = { recipient_id: ids.friend, note: "Two incident packets" };
  assert.equal((await call("POST", "soc/stoplist/propose", undefined, proposal)).status, 400);
  const proposed = await call("POST", "soc/stoplist/propose", "alice.k", proposal);
  assert.equal(proposed.status, 202);
  assert.equal(proposed.body.kind, "stoplist_add");
  assert.equal(proposed.body.proposed_by, "officer:alice.k");
  const pending = await call("GET", "soc/stoplist/proposals");
  const row = pending.body.find((item: { id: string }) => item.id === proposed.body.id);
  assert.equal(row.card_masked, "4400 •••• •••• 0002");
  assert.deepEqual(row.sources, ["soc_officer"]);
  // Four-eyes: the proposer cannot approve; nothing is listed yet.
  const self = await call("POST", `soc/approvals/${proposed.body.id}/approve`, "alice.k", {});
  assert.deepEqual([self.status, self.body.error], [403, "self_approval_refused"]);
  assert.equal((await call("GET", "soc/stoplist")).body.some((item: { recipient_id: string }) => item.recipient_id === ids.friend), false);
  const approved = await call("POST", `soc/approvals/${proposed.body.id}/approve`, "bob.s", {});
  assert.deepEqual([approved.status, approved.body.state, approved.body.decided_by], [200, "approved", "officer:bob.s"]);
  const again = await call("POST", `soc/approvals/${proposed.body.id}/approve`, "carol", {});
  assert.deepEqual([again.status, again.body.error], [409, "approval_not_pending"]);
  const list = await call("GET", "soc/stoplist?state=active");
  const entry = list.body.find((item: { recipient_id: string }) => item.recipient_id === ids.friend);
  assert.equal(entry.state, "active");
  assert.ok(entry.expires_in_seconds > 71 * 3600 && entry.expires_in_seconds <= 72 * 3600);
  assert.equal((await call("POST", "soc/stoplist/propose", "carol", proposal)).body.error, "stoplist_entry_active");
  assert.equal((await call("POST", `soc/stoplist/${ids.friend}/renew`, "carol", {})).body.renewals, 1);
  assert.equal((await call("POST", `soc/stoplist/${ids.friend}/remove`, "carol", {})).status, 422);
  const removed = await call("POST", `soc/stoplist/${ids.friend}/remove`, "carol", { note: "False positive" });
  assert.deepEqual([removed.body.state, removed.body.closed_by], ["removed", "officer:carol"]);
});

test("live BFF forwards the officer and SOC key, keeps four-eyes refusals and validates replies", async t => {
  withEnv(t, {
    BCC_ENVIRONMENT: "pilot", BCC_API_MODE: "live", BCC_DEMO_ACTIONS_ENABLED: "false", BCC_MOBILE_LAN: "false",
    BCC_PUBLIC_ORIGIN: "https://shield.example.kz", BCC_PILOT_USER: "officer", BCC_PILOT_PASSWORD: "test-password-for-local-tests-only",
    BCC_API_KEY: "transfer-test-0123456789-ABCDEFGHIJKLM", BCC_SOC_API_KEY: "soc-test-9876543210-NOPQRSTUVWXYZabcd",
    BCC_API_URL: "http://backend.test", BCC_REQUEST_RATE_LIMIT_PER_MINUTE: "10000",
    BCC_CARD_ACCOUNT_MAP: JSON.stringify({ "4400000000000004": ids.hub }),
  });
  const auth = `Basic ${Buffer.from("officer:test-password-for-local-tests-only").toString("base64")}`;
  const seen: { url: string; headers: Record<string, string>; body?: string }[] = [];
  const now = new Date().toISOString(), later = new Date(Date.now() + 3600_000).toISOString();
  const approvalId = "00000000-0000-4000-8000-0000000000aa";
  globalThis.fetch = async (url, init) => {
    seen.push({ url: String(url), headers: init?.headers as Record<string, string>, body: init?.body as string | undefined });
    if (String(url).endsWith("/soc/stoplist?state=active")) return Response.json([{ id: approvalId, recipient_id: ids.hub, recipient: { display_name: "Марат Т.", iban_masked: "KZ** •••• 0004", phone_masked: "+7 ••• ••• 00 04" }, sources: ["soc_hub"], state: "active", reporters: 2, created_at: now, expires_at: later, expires_in_seconds: 3600, renewals: 0 }]);
    if (String(url).endsWith("/approve")) {
      const officer = (init?.headers as Record<string, string>)["X-SOC-Officer"];
      if (officer === "alice.k") return Response.json({ detail: "self_approval_refused" }, { status: 403 });
      return Response.json({ id: approvalId, kind: "stoplist_add", subject_id: ids.hub, state: "approved", proposed_by: "officer:alice.k", proposed_at: now, decided_by: "officer:bob.s", payload: {} });
    }
    return Response.json({ detail: "stoplist_entry_not_active" }, { status: 409 });
  };
  const send = (method: "GET" | "POST", route: string, officer?: string, body?: unknown) => {
    const [pathname] = route.split("?");
    const request = new NextRequest(`https://shield.example.kz/api/v1/${route}`, { method, body: body === undefined ? undefined : JSON.stringify(body),
      headers: { host: "shield.example.kz", origin: "https://shield.example.kz", authorization: auth, "content-type": "application/json", "x-bcc-soc-key": "untrusted", ...(officer ? { "x-soc-officer": officer } : {}) } });
    return (method === "GET" ? GET : POST)(request, { params: Promise.resolve({ path: pathname.split("/") }) });
  };
  const list = await send("GET", "soc/stoplist?state=active");
  assert.equal(list.status, 200);
  assert.equal((await list.json())[0].card_masked, "4400 •••• •••• 0004");
  assert.equal(seen[0].headers["X-BCC-SOC-Key"], "soc-test-9876543210-NOPQRSTUVWXYZabcd");
  assert.equal(seen[0].headers["X-SOC-Officer"], undefined);
  const refused = await send("POST", `soc/approvals/${approvalId}/approve`, "alice.k", {});
  assert.deepEqual([refused.status, (await refused.json()).error], [403, "self_approval_refused"]);
  const approved = await send("POST", `soc/approvals/${approvalId}/approve`, "bob.s", {});
  assert.equal((await approved.json()).kind, "stoplist_add");
  assert.equal(seen.at(-1)?.headers["X-SOC-Officer"], "bob.s");
  const renew = await send("POST", `soc/stoplist/${ids.hub}/renew`, "bob.s", {});
  assert.deepEqual([renew.status, (await renew.json()).error], [409, "stoplist_entry_not_active"]);
  assert.equal(seen.at(-1)?.headers["X-SOC-Officer"], "bob.s");
  assert.equal((await send("POST", `soc/stoplist/${ids.hub}/renew?x=1`, "bob.s", {})).status, 422);
  assert.equal((await send("GET", "soc/stoplist?state=bogus")).status, 422);
});
