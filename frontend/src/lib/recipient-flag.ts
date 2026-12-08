import { z } from "zod";

export const recipientFlagInputSchema = z.object({
  flagged: z.boolean(), note: z.string().trim().min(1).max(200).refine(value => !/\p{C}/u.test(value), "Use plain text without control characters"),
  request_id: z.uuid(), expected_version: z.number().int().nonnegative(),
}).strict();
export const recipientFlagSchema = z.object({
  account_id: z.uuid(), flagged: z.boolean(), version: z.number().int().nonnegative(),
  updated_at: z.iso.datetime({ offset: true }).nullable(),
});
export const recipientFlagReceiptSchema = recipientFlagSchema.extend({
  audit_id: z.uuid(), actor: z.string(), note: z.string().max(200), previous_flagged: z.boolean(),
});
export type RecipientFlagInput = z.infer<typeof recipientFlagInputSchema>;
export type RecipientFlag = z.infer<typeof recipientFlagSchema>;
export type RecipientFlagReceipt = z.infer<typeof recipientFlagReceiptSchema>;
export const FLAG_PENDING_PREFIX = "saqbol.recipient-flag.pending.";
const markerSchema = z.object({ account_id: z.uuid(), request_id: z.uuid() });
export function flagMarker(accountId: string, input: RecipientFlagInput): string {
  return JSON.stringify(markerSchema.parse({ account_id: accountId, request_id: input.request_id }));
}
export function readFlagMarker(accountId: string, raw: string | null) {
  try { const value = markerSchema.parse(JSON.parse(raw ?? "null")); return value.account_id === accountId ? value : null; } catch { return null; }
}

/**
 * Four-eyes: lifting a flag is a proposal by one named officer that a second officer approves
 * (backend four_eyes). The identity travels in X-SOC-Officer; the shared service key only proves SOC.
 */
export const OFFICER_HEADER = "X-SOC-Officer";
export const officerSchema = z.string().trim().regex(/^[A-Za-z0-9][A-Za-z0-9._-]{1,55}$/);
export const approvalRoute = /^soc\/approvals\/([0-9a-f-]{36})\/approve$/i;
export const approvalDecisionSchema = z.object({ note: z.string().trim().min(1).max(200).optional() }).strict();
export const flagApprovalSchema = z.object({
  id: z.uuid(), kind: z.literal("lift_flag"), subject_id: z.uuid(),
  state: z.enum(["pending_approval", "approved", "rejected"]),
  proposed_by: z.string(), proposed_at: z.iso.datetime({ offset: true }),
  decided_by: z.string().nullable().optional(), decided_at: z.iso.datetime({ offset: true }).nullable().optional(),
  decision_note: z.string().nullable().optional(), payload: z.record(z.string(), z.unknown()),
});
export type FlagApproval = z.infer<typeof flagApprovalSchema>;
/** A lift answers with a receipt when it applies at once and with a pending approval under four-eyes. */
export const recipientFlagReplySchema = z.union([recipientFlagReceiptSchema, flagApprovalSchema]);
export const isFlagApproval = (value: RecipientFlagReceipt | FlagApproval): value is FlagApproval => "kind" in value;
export function officerHeaders(officer: string): Record<string, string> {
  const parsed = officerSchema.safeParse(officer);
  return parsed.success ? { [OFFICER_HEADER]: parsed.data } : {};
}
