import { z } from "zod";

/**
 * "Warn everyone who paid this hub" (backend app/services/outreach.py, docs/HUB_OUTREACH.md).
 * Preview is a dry run; the button creates one callback task per client, an in-app warning
 * and a Telegram message to a consented trusted contact.
 */
export const outreachPreviewRoute = /^soc\/hubs\/([0-9a-f-]{36})\/outreach\/preview$/i;
export const outreachRunRoute = /^soc\/hubs\/([0-9a-f-]{36})\/outreach$/i;
export const outreachTasksRoute = /^soc\/outreach\/tasks$/i;
export const outreachCloseRoute = /^soc\/outreach\/tasks\/([0-9a-f-]{36})\/close$/i;
export const outreachOutcomes = ["reached", "no_answer", "money_returned", "not_victim", "declined"] as const;
export type OutreachOutcome = (typeof outreachOutcomes)[number];

const amount = z.string().regex(/^\d{1,16}(?:\.\d{1,2})?$/);
const time = z.iso.datetime({ offset: true, local: true });
const masked = z.string().min(1).max(64);
export const outreachPreviewSchema = z.object({
  hub_id: z.uuid(), found: z.number().int().nonnegative(), with_trusted_contact: z.number().int().nonnegative(),
  not_processed: z.number().int().nonnegative(),
  items: z.array(z.object({
    client_id: z.string(), client: masked, via: z.enum(["hub", "drop"]), drop: masked.nullable(),
    payments: z.number().int().positive(), amount_kzt: amount, last_paid_at: time,
    priority: z.number().int().min(0).max(100), trusted_contact: z.boolean(),
  })).max(200),
});
export const outreachRunSchema = z.object({
  found: z.number().int().nonnegative(), created: z.number().int().nonnegative(), existing: z.number().int().nonnegative(),
  telegram_queued: z.number().int().nonnegative(), without_trusted_contact: z.number().int().nonnegative(),
  not_processed: z.number().int().nonnegative(),
});
export const outreachTaskSchema = z.object({
  id: z.string(), hub_id: z.string(), client_id: z.string(), client: masked, via: z.enum(["hub", "drop"]), drop: masked.nullable(),
  payments: z.number().int().positive(), amount_kzt: amount, last_paid_at: time,
  priority: z.number().int().min(0).max(100), state: z.enum(["open", "done"]), outcome: z.enum(outreachOutcomes).nullable(),
});
export const outreachTasksSchema = z.object({ items: z.array(outreachTaskSchema).max(200) });
export const outreachCloseInput = z.object({ outcome: z.enum(outreachOutcomes) }).strict();
export const outreachTasksQuery = z.object({
  state: z.enum(["open", "done"]).default("open"), hub_id: z.uuid().optional(),
  limit: z.coerce.number().int().min(1).max(200).default(50),
}).strict();
export type OutreachPreview = z.infer<typeof outreachPreviewSchema>;
export type OutreachRun = z.infer<typeof outreachRunSchema>;
export type OutreachTask = z.infer<typeof outreachTaskSchema>;

export function outreachSchema(route: string, method: string) {
  const post = method.toUpperCase() === "POST";
  if (!post && outreachPreviewRoute.test(route)) return outreachPreviewSchema;
  if (post && outreachRunRoute.test(route)) return outreachRunSchema;
  if (!post && outreachTasksRoute.test(route)) return outreachTasksSchema;
  if (post && outreachCloseRoute.test(route)) return outreachTaskSchema;
  return undefined;
}
