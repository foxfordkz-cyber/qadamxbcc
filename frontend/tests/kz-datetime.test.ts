import assert from "node:assert/strict";
import test from "node:test";
import { kzDateTime } from "../src/lib/kz-datetime";

const at = "2026-03-01T09:05:07Z";

test("dates and times print in the Kazakhstan numeric form for both languages", () => {
  assert.equal(kzDateTime(at, { timeZone: "Asia/Almaty" }), "01.03.2026, 14:05:07");
  assert.equal(kzDateTime(at, { timeZone: "Asia/Qyzylorda", date: "day-month" }), "01.03, 14:05:07");
  assert.equal(kzDateTime(at, { timeZone: "Asia/Almaty", time: "minutes" }), "01.03.2026, 14:05");
  assert.equal(kzDateTime(at, { timeZone: "Asia/Almaty", date: "day-month", time: "minutes" }), "01.03, 14:05");
  assert.equal(kzDateTime(at, { timeZone: "Asia/Almaty", date: "none" }), "14:05:07");
  assert.equal(kzDateTime(at, { timeZone: "Asia/Almaty", date: "none", time: "minutes" }), "14:05");
  assert.equal(kzDateTime(at, { timeZone: "Asia/Almaty", time: "none" }), "01.03.2026");
});

test("the clock is 24-hour, including midnight and the afternoon", () => {
  assert.equal(kzDateTime("2026-03-01T19:00:00Z", { timeZone: "Asia/Almaty", date: "none" }), "00:00:00");
  assert.equal(kzDateTime("2026-03-01T09:00:00Z", { timeZone: "Asia/Almaty", date: "none" }), "14:00:00");
});

test("the text matches what full ICU prints for kk-KZ and ru-KZ", () => {
  const options = { timeZone: "Asia/Almaty", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" } as const;
  for (const locale of ["kk-KZ", "ru-KZ"]) {
    if (!Intl.DateTimeFormat.supportedLocalesOf(locale).length) continue;
    assert.equal(kzDateTime(at, { timeZone: "Asia/Almaty" }), new Intl.DateTimeFormat(locale, options).format(new Date(at)));
  }
});

test("a missing or unreadable value prints a dash", () => {
  for (const value of [null, undefined, "", "not a date"]) assert.equal(kzDateTime(value), "—");
});
