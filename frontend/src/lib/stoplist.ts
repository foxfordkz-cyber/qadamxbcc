import { z } from "zod";

/**
 * Shared recipient stop-list (backend app/api/v1/stoplist.py). An entry is added only after a
 * second officer approves the proposal (four-eyes) and lapses after 72 hours unless renewed.
 * Browser-safe: no server-only imports.
 */
export const STOPLIST_WINDOW_SECONDS = 72 * 3600;
export const stoplistSources = ["victim_complaint", "guardian_scam", "soc_hub", "lookalike_registry", "soc_officer"] as const;
export type StoplistSource = (typeof stoplistSources)[number];

const recipientMask = z.object({ display_name: z.string(), iban_masked: z.string(), phone_masked: z.string() });
export const stoplistEntrySchema = z.object({
  id: z.uuid(), recipient_id: z.uuid(), recipient: recipientMask.nullable().optional(),
  card_masked: z.string().nullable().optional(), sources: z.array(z.string()).default([]),
  state: z.enum(["active", "expired", "removed"]), reporters: z.number().int().nonnegative(),
  created_at: z.iso.datetime({ offset: true }), expires_at: z.iso.datetime({ offset: true }),
  expires_in_seconds: z.number().int().nonnegative(), renewals: z.number().int().nonnegative(),
  closed_by: z.string().nullable().optional(), closed_at: z.iso.datetime({ offset: true }).nullable().optional(),
});
export const stoplistProposalSchema = z.object({
  id: z.uuid(), recipient_id: z.uuid(), recipient: recipientMask.nullable().optional(),
  card_masked: z.string().nullable().optional(), proposed_by: z.string(), proposed_at: z.iso.datetime({ offset: true }),
  sources: z.array(z.string()), reporters: z.number().int().nonnegative(), note: z.string().nullable().optional(),
  officer_keys: z.array(z.string()),
});
export const stoplistApprovalSchema = z.object({
  id: z.uuid(), kind: z.literal("stoplist_add"), subject_id: z.uuid(),
  state: z.enum(["pending_approval", "approved", "rejected"]), proposed_by: z.string(),
  proposed_at: z.iso.datetime({ offset: true }), payload: z.record(z.string(), z.unknown()),
}).passthrough();
export type StoplistEntry = z.infer<typeof stoplistEntrySchema>;
export type StoplistProposal = z.infer<typeof stoplistProposalSchema>;
export type StoplistApproval = z.infer<typeof stoplistApprovalSchema>;

export const stoplistNoteSchema = z.string().trim().min(1).max(200).refine(value => !/\p{C}/u.test(value));
export const stoplistProposeInput = z.object({ recipient_id: z.uuid(), note: stoplistNoteSchema }).strict();
export const stoplistRemoveInput = z.object({ note: stoplistNoteSchema }).strict();
export const stoplistRegistryInput = z.object({ recipient_id: z.uuid(), registry_ref: z.string().min(3).max(120).regex(/^[^\x00-\x1f]*$/) }).strict();

export type StoplistRoute = { kind: "list" | "proposals" | "propose" | "registry" } | { kind: "renew" | "remove"; recipient: string };
/** Which stop-list call a proxied path is; anything else is not a stop-list route. */
export function stoplistRoute(route: string, method: string): StoplistRoute | null {
  const verb = method.toUpperCase();
  if (verb === "GET" && route === "soc/stoplist") return { kind: "list" };
  if (verb === "GET" && route === "soc/stoplist/proposals") return { kind: "proposals" };
  if (verb !== "POST") return null;
  if (route === "soc/stoplist/propose") return { kind: "propose" };
  if (route === "soc/stoplist/registry") return { kind: "registry" };
  const match = /^soc\/stoplist\/([0-9a-f-]{36})\/(renew|remove)$/i.exec(route);
  return match && z.uuid().safeParse(match[1]).success ? { kind: match[2] as "renew" | "remove", recipient: match[1].toLowerCase() } : null;
}
export const stoplistListQuery = z.object({ state: z.enum(["active", "expired", "removed", "all"]).optional(), limit: z.coerce.number().int().min(1).max(200).optional() }).strict();

/** Response contract for a stop-list call (used by the proxy and the browser client). */
export function validateStoplistResponse(route: string, method: string, value: unknown): unknown {
  const kind = stoplistRoute(route, method);
  if (!kind) return value;
  if (kind.kind === "list") return z.array(stoplistEntrySchema).parse(value);
  if (kind.kind === "proposals") return z.array(stoplistProposalSchema).parse(value);
  if (kind.kind === "propose") return stoplistApprovalSchema.parse(value);
  if (kind.kind === "registry") return z.object({ proposal_id: z.uuid().nullable() }).parse(value);
  const entry = stoplistEntrySchema.parse(value);
  if (!("recipient" in kind) || entry.recipient_id.toLowerCase() !== kind.recipient) throw new Error("subject mismatch");
  return entry;
}

/** Same as backend stoplist.reporter_key: sha256(identity)[:32]. */
export async function reporterKey(identity: string): Promise<string> {
  const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(identity));
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("").slice(0, 32);
}
export const officerIdentity = (login: string) => `officer:${login.trim().toLowerCase()}`;

export type ApproveBlock = "officerMissing" | "ownProposal" | "ownEvidence" | null;
/** Why this officer may not approve this proposal (mirrors backend four_eyes + stoplist.barred). */
export async function approveBlock(proposal: Pick<StoplistProposal, "proposed_by" | "officer_keys">, login: string): Promise<ApproveBlock> {
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{1,55}$/.test(login.trim())) return "officerMissing";
  const identity = officerIdentity(login);
  if (proposal.proposed_by.toLowerCase() === identity) return "ownProposal";
  if (proposal.officer_keys.includes(await reporterKey(identity))) return "ownEvidence";
  return null;
}

/** Remaining time until the 72 h expiry, counted from the server's expires_at. */
export function timeLeft(expiresAt: string, now: number) {
  const seconds = Math.max(0, Math.floor((Date.parse(expiresAt) - now) / 1000));
  return { seconds, hours: Math.floor(seconds / 3600), minutes: Math.floor((seconds % 3600) / 60), share: Math.min(1, seconds / STOPLIST_WINDOW_SECONDS) };
}

type Searchable = { recipient_id: string; recipient?: z.infer<typeof recipientMask> | null; card_masked?: string | null };
/**
 * Search by a card, phone or account mask: the typed digits must appear among the visible digits
 * of one mask (e.g. "0003", "•••• 0003", "+7 ... 00 03"), or the text in the name or recipient id.
 */
export function matchesStoplist(item: Searchable, query: string): boolean {
  const raw = query.trim().toLowerCase();
  if (!raw) return true;
  const digits = raw.replace(/\D/g, "");
  const masks = [item.card_masked, item.recipient?.iban_masked, item.recipient?.phone_masked].filter((value): value is string => !!value);
  if (digits.length >= 2 && masks.some(mask => maskMatches(mask, digits))) return true;
  const text = raw.replace(/[•*\s]/g, "");
  if (text.length >= 2 && [item.recipient?.display_name ?? "", item.recipient_id].some(value => value.toLowerCase().replace(/\s/g, "").includes(text))) return true;
  return false;
}

/** Typed digits appear in the visible part of a mask, or a full number agrees with its visible head and tail. */
function maskMatches(mask: string, digits: string): boolean {
  if (mask.replace(/\D/g, "").includes(digits)) return true;
  const hidden = mask.search(/[•*]/);
  if (hidden < 0 || digits.length < 8) return false;
  const head = mask.slice(0, hidden).replace(/\D/g, ""), tail = mask.slice(mask.search(/[•*][^•*]*$/)).replace(/\D/g, "");
  return head.length > 0 && tail.length >= 4 && digits.startsWith(head) && digits.endsWith(tail);
}

/** Number of clients behind a stop-list hold (RECIPIENT_STOPLISTED reason), or null when there is none. */
export function stoplistReporters(reasons: { code: string; evidence?: unknown }[] | undefined): number | null {
  const reason = reasons?.find(item => item.code === "RECIPIENT_STOPLISTED");
  if (!reason) return null;
  const n = reason.evidence && typeof reason.evidence === "object" && "n" in reason.evidence ? Number(reason.evidence.n) : NaN;
  return Number.isInteger(n) && n > 0 ? n : 1;
}

/** Card mask in the bank's form, first four and last four digits only. */
export const maskCard = (card: string) => `${card.slice(0, 4)} •••• •••• ${card.slice(-4)}`;
