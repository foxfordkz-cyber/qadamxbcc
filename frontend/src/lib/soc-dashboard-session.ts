import { z } from "zod";

export const SOC_SESSION_KEY = "saq-bol.soc-workspace.v1";
const schema = z.object({
  mode: z.enum(["transfers", "cases", "stoplist"]).default("transfers"),
  selectedId: z.uuid().nullable().default(null),
  filter: z.enum(["all", "approved", "cooling_off", "blocked", "cancelled"]).default("all"),
  graphDepth: z.union([z.literal(1), z.literal(2)]).default(1),
  alertsOnly: z.boolean().optional(),
  riskOrder: z.boolean().optional(),
});
export type SocDashboardSession = z.infer<typeof schema>;
export function readSocDashboardSession(raw: string | null): SocDashboardSession {
  try { return schema.parse(JSON.parse(raw ?? "{}")); } catch { return schema.parse({}); }
}
// Names, search text, financial details and credentials are deliberately not retained.
export function writeSocDashboardSession(value: SocDashboardSession): string { return JSON.stringify(schema.parse(value)); }

/** Key of the per-tab flag that the empty-SOC auto start already ran once. */
export const SOC_AUTOSTART_KEY = "bcc-shield.soc-autostart";

/**
 * A first-time visitor opening an empty SOC used to see zeros and "no transfers" until they found
 * "Live feed". Start the synthetic feed once per tab when the ledger is empty and the stand can stream;
 * an officer who stops it is not overridden, and a ledger with history is shown as is.
 */
export function shouldAutoStartFeed(state: {
  readOnly: boolean; mode: "transfers" | "cases" | "stoplist"; canStart: boolean; active: boolean; inFlight: boolean;
  ledgerTotal: number | undefined; alreadyStarted: boolean;
}): boolean {
  return !state.readOnly && state.mode === "transfers" && state.canStart && !state.active && !state.inFlight
    && state.ledgerTotal === 0 && !state.alreadyStarted;
}
