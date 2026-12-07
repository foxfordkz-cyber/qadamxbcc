// Android share target: "Share → Saq Bol" from WhatsApp, Telegram or the gallery.
// The native ShareInbox plugin hands over the shared text or a JPEG of the screenshot.
// Nothing is uploaded here: text goes to the existing message check, a screenshot is
// first read on the device by the same OCR as the manual "Read a screenshot" field.
import { Capacitor, registerPlugin } from "./vendor/capacitor.js";

const MAX_TEXT = 2000;
const MAX_IMAGE = 8 * 1024 * 1024;
const native = () => Capacitor.isNativePlatform();
const inbox = registerPlugin("ShareInbox");

function bytes(base64) {
  const raw = atob(base64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

// Accepts only what the check can use: trimmed plain text, or a PNG/JPEG within the OCR limits.
export function normalizeShared(item) {
  if (!item || typeof item !== "object") return null;
  if (item.kind === "text" && typeof item.text === "string") {
    const text = item.text.replace(/\u0000/g, "").trim().slice(0, MAX_TEXT);
    return text ? { kind: "text", text } : null;
  }
  if (item.kind === "image" && typeof item.data === "string" && ["image/jpeg", "image/png"].includes(item.mime)) {
    if (item.data.length > Math.ceil(MAX_IMAGE / 3) * 4) return null;
    try {
      const data = bytes(item.data);
      if (!data.length || data.length > MAX_IMAGE) return null;
      return { kind: "image", file: new File([data], item.mime === "image/png" ? "shared.png" : "shared.jpg", { type: item.mime }) };
    } catch {
      return null;
    }
  }
  if (item.kind === "image" && item.file instanceof Blob && ["image/jpeg", "image/png"].includes(item.file.type) && item.file.size <= MAX_IMAGE) {
    return { kind: "image", file: item.file };
  }
  return null;
}

// Returns the item shared at launch or while the app was in the background, once.
export async function takeShared() {
  if (!native()) return null;
  try {
    const { item } = await inbox.take();
    return normalizeShared(item);
  } catch {
    return null;
  }
}

// Calls back when a new item is shared while the app is open (singleTask activity).
// In the browser the same path is reachable with a "qadam-share" event for tests.
export function onShared(callback) {
  if (native()) void inbox.addListener("shared", async () => callback(await takeShared())).catch(() => {});
  window.addEventListener("qadam-share", (event) => callback(normalizeShared(event.detail)));
}

// Splits the text into plain and marked parts for the phrases found by the on-device matcher.
export function markPhrases(text, phrases) {
  const source = String(text || "");
  const lower = source.toLowerCase();
  const ranges = [];
  for (const phrase of phrases || []) {
    const needle = String(phrase || "").toLowerCase();
    if (!needle) continue;
    for (let at = lower.indexOf(needle); at >= 0; at = lower.indexOf(needle, at + needle.length)) {
      ranges.push([at, at + needle.length]);
    }
  }
  ranges.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
  const merged = [];
  for (const r of ranges) {
    const last = merged[merged.length - 1];
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
    else merged.push([...r]);
  }
  const parts = [];
  let cursor = 0;
  for (const [from, to] of merged) {
    if (from > cursor) parts.push({ text: source.slice(cursor, from), marked: false });
    parts.push({ text: source.slice(from, to), marked: true });
    cursor = to;
  }
  if (cursor < source.length) parts.push({ text: source.slice(cursor), marked: false });
  return parts;
}
