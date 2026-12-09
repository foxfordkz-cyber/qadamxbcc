import { ids } from "./demo-ids";
import { DemoError } from "./demo";
import { officerIdentity, reporterKey, STOPLIST_WINDOW_SECONDS, type StoplistApproval, type StoplistEntry, type StoplistProposal } from "./stoplist";

/**
 * In-memory stop-list for the offline demo. Same rules as backend stoplist + four_eyes:
 * the proposer (or an officer whose own report is evidence) cannot approve; 72 h expiry.
 */
const masks: Record<string, NonNullable<StoplistEntry["recipient"]>> = {
  [ids.friend]: { display_name: "Данияр А.", iban_masked: "KZ** •••• 0002", phone_masked: "+7 ••• ••• 00 02" },
  [ids.stranger]: { display_name: "Алексей К.", iban_masked: "KZ** •••• 0003", phone_masked: "+7 ••• ••• 00 03" },
  [ids.hub]: { display_name: "Марат Т.", iban_masked: "KZ** •••• 0004", phone_masked: "+7 ••• ••• 00 04" },
};
type Store = { entries: StoplistEntry[]; proposals: (StoplistProposal & { state: StoplistApproval["state"] })[] };
const root = globalThis as typeof globalThis & { bccDemoStoplist?: Store };
const iso = (ms: number) => new Date(ms).toISOString();

function seed(now = Date.now()): Store {
  const created = now - 20 * 3600_000;
  return {
    entries: [{ id: "5e5e0000-0000-4000-8000-000000000004", recipient_id: ids.hub, recipient: masks[ids.hub], sources: ["guardian_scam", "soc_hub", "victim_complaint"],
      state: "active", reporters: 3, created_at: iso(created), expires_at: iso(created + STOPLIST_WINDOW_SECONDS * 1000), expires_in_seconds: 0, renewals: 0, closed_by: null, closed_at: null }],
    proposals: [{ id: "5e5e0000-0000-4000-8000-000000000003", recipient_id: ids.stranger, recipient: masks[ids.stranger], proposed_by: "system:stoplist",
      proposed_at: iso(now - 35 * 60_000), sources: ["guardian_scam", "victim_complaint"], reporters: 2, note: null, officer_keys: [], state: "pending_approval" }],
  };
}
const store = () => (root.bccDemoStoplist ??= seed());
export function resetStoplistDemo(now = Date.now()) { root.bccDemoStoplist = seed(now); }

function officer(login: string | null): string {
  if (!login || !/^[A-Za-z0-9][A-Za-z0-9._-]{1,55}$/.test(login.trim())) throw new DemoError(400, "officer_identity_required");
  return officerIdentity(login);
}
function sweep(now: number) {
  for (const entry of store().entries) if (entry.state === "active" && Date.parse(entry.expires_at) <= now) Object.assign(entry, { state: "expired", closed_by: "system:expiry", closed_at: iso(now) });
}
const view = (entry: StoplistEntry, now: number): StoplistEntry => ({ ...entry, expires_in_seconds: entry.state === "active" ? Math.max(0, Math.floor((Date.parse(entry.expires_at) - now) / 1000)) : 0 });
const active = (recipient: string) => store().entries.find(entry => entry.recipient_id === recipient && entry.state === "active");
const approval = (row: Store["proposals"][number], decided?: string): StoplistApproval => ({ id: row.id, kind: "stoplist_add", subject_id: row.recipient_id, state: row.state,
  proposed_by: row.proposed_by, proposed_at: row.proposed_at, decided_by: decided ?? null, payload: { note: row.note, sources: row.sources, officer_keys: row.officer_keys } });

export function listStoplistDemo(state = "active", now = Date.now()): StoplistEntry[] {
  sweep(now);
  return store().entries.filter(entry => state === "all" || entry.state === state).sort((a, b) => b.created_at.localeCompare(a.created_at)).map(entry => view(entry, now));
}
export function listStoplistProposalsDemo(): StoplistProposal[] {
  return store().proposals.filter(row => row.state === "pending_approval").map(({ state: _state, ...row }) => row);
}
export async function proposeStoplistDemo(login: string | null, input: { recipient_id: string; note: string }, now = Date.now()): Promise<StoplistApproval> {
  const actor = officer(login);
  const recipient = input.recipient_id.toLowerCase();
  if (!masks[recipient]) throw new DemoError(404, "account_not_found");
  sweep(now);
  if (active(recipient)) throw new DemoError(409, "stoplist_entry_active");
  const key = await reporterKey(actor);
  const pending = store().proposals.find(row => row.recipient_id === recipient && row.state === "pending_approval");
  if (pending) {
    // As in the backend, an officer's report joins the open proposal as evidence and bars that officer.
    pending.sources = [...new Set([...pending.sources, "soc_officer"])].sort();
    pending.officer_keys = [...new Set([...pending.officer_keys, key])];
    pending.reporters += 1;
    return approval(pending);
  }
  const row = { id: globalThis.crypto.randomUUID(), recipient_id: recipient, recipient: masks[recipient], proposed_by: actor, proposed_at: iso(now),
    sources: ["soc_officer"], reporters: 1, note: input.note, officer_keys: [], state: "pending_approval" as const };
  store().proposals.unshift(row);
  return approval(row);
}
/** Null when the id is not a demo stop-list proposal (so other approval kinds keep their handling). */
export async function approveStoplistDemo(id: string, login: string | null, now = Date.now()): Promise<StoplistApproval | null> {
  const row = store().proposals.find(item => item.id === id.toLowerCase());
  if (!row) return null;
  const actor = officer(login);
  if (row.state !== "pending_approval") throw new DemoError(409, "approval_not_pending");
  if (row.proposed_by === actor || row.officer_keys.includes(await reporterKey(actor))) throw new DemoError(403, "self_approval_refused");
  row.state = "approved";
  sweep(now);
  const previous = active(row.recipient_id);
  if (previous) Object.assign(previous, { state: "expired", closed_by: "system:expiry", closed_at: iso(now) });
  store().entries.unshift({ id: globalThis.crypto.randomUUID(), recipient_id: row.recipient_id, recipient: row.recipient, sources: row.sources, state: "active",
    reporters: row.reporters, created_at: iso(now), expires_at: iso(now + STOPLIST_WINDOW_SECONDS * 1000), expires_in_seconds: 0, renewals: 0, closed_by: null, closed_at: null });
  return approval(row, actor);
}
export function renewStoplistDemo(recipient: string, login: string | null, now = Date.now()): StoplistEntry {
  officer(login); sweep(now);
  const entry = active(recipient.toLowerCase());
  if (!entry) throw new DemoError(409, "stoplist_entry_not_active");
  entry.expires_at = iso(now + STOPLIST_WINDOW_SECONDS * 1000); entry.renewals += 1;
  return view(entry, now);
}
export function removeStoplistDemo(recipient: string, login: string | null, now = Date.now()): StoplistEntry {
  const actor = officer(login); sweep(now);
  const entry = active(recipient.toLowerCase());
  if (!entry) throw new DemoError(409, "stoplist_entry_not_active");
  Object.assign(entry, { state: "removed", closed_by: actor, closed_at: iso(now) });
  return view(entry, now);
}
