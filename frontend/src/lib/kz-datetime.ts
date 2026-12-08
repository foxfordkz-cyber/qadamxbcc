/**
 * Dates and times as Kazakhstan writes them, in both Kazakh and Russian:
 * 01.03.2026, 14:05:07. The two languages share this numeric form, but ICU
 * data is not shared everywhere: a browser without Kazakh locale data falls
 * back to its own locale (Chromium 141 printed "03/01/2026, 02:05 PM"), and
 * the server, with full ICU, printed the Kazakh form. Only the calendar fields
 * come from Intl here, so the server and every browser print the same text.
 */
export type KzDateStyle = "full" | "day-month" | "none";
export type KzTimeStyle = "seconds" | "minutes" | "none";
export interface KzDateTimeOptions {
  /** IANA zone; leave it out for the device's own zone. */
  timeZone?: string;
  date?: KzDateStyle;
  time?: KzTimeStyle;
}

const formatters = new Map<string, Intl.DateTimeFormat>();
function fields(value: Date, timeZone: string | undefined) {
  const key = timeZone ?? "";
  let formatter = formatters.get(key);
  if (!formatter) {
    // en-US ships with every ICU build; its numeric fields are plain ASCII digits.
    formatter = new Intl.DateTimeFormat("en-US", {
      timeZone, year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23", numberingSystem: "latn",
    });
    formatters.set(key, formatter);
  }
  const parts: Partial<Record<Intl.DateTimeFormatPartTypes, string>> = {};
  for (const part of formatter.formatToParts(value)) parts[part.type] = part.value;
  return parts;
}

/** "—" for a missing or unreadable value, like the rest of the interface. */
export function kzDateTime(value: string | number | Date | null | undefined, { timeZone, date = "full", time = "seconds" }: KzDateTimeOptions = {}) {
  if (value === null || value === undefined || value === "") return "—";
  const instant = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(instant.getTime())) return "—";
  const f = fields(instant, timeZone);
  const day = date === "full" ? `${f.day}.${f.month}.${f.year}` : date === "day-month" ? `${f.day}.${f.month}` : "";
  const clock = time === "seconds" ? `${f.hour}:${f.minute}:${f.second}` : time === "minutes" ? `${f.hour}:${f.minute}` : "";
  return day && clock ? `${day}, ${clock}` : day || clock;
}
