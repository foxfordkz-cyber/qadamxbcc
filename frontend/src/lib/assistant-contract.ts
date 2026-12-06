import { z } from "zod";

// Mirrors the API's ChatRequest: alternating turns, visitor first and last, bounded size.
const turn = z.object({ role: z.enum(["user", "assistant"]), content: z.string().trim().min(1).max(1200) }).strict();
export const assistantInput = z.object({ lang: z.enum(["kk", "ru"]), messages: z.array(turn).min(1).max(12) }).strict()
  .refine(({ messages }) => messages[0].role === "user" && messages.at(-1)?.role === "user"
    && messages.every((item, index) => index === 0 || item.role !== messages[index - 1].role)
    && messages.reduce((total, item) => total + item.content.length, 0) <= 6000);
export type AssistantTurn = z.infer<typeof turn>;

// Card numbers and one-time codes never leave the visitor's browser.
export function containsSecret(text: string): boolean {
  return /(?:\d[ -]?){13,19}/.test(text) || /(?:код|code|cvv|cvc|пин|pin)\D{0,12}\d{3,6}/i.test(text);
}

// Keep the most recent turns that still start with the visitor and fit the API limits.
export function conversation(history: AssistantTurn[], next: string): AssistantTurn[] {
  let turns = [...history, { role: "user" as const, content: next }].slice(-12);
  if (turns[0].role !== "user") turns = turns.slice(1);
  while (turns.reduce((total, item) => total + item.content.length, 0) > 6000 && turns.length > 1) turns = turns.slice(2);
  return turns;
}
