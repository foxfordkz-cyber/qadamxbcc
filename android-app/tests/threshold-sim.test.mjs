import test from "node:test";
import assert from "node:assert/strict";
import { bands, clampThresholds, delta, simCsv, simPath, simRows } from "../www/threshold-sim.mjs";
import { socUI } from "../www/soc-ui.mjs";

// Shape and numbers exactly as returned by GET /wallet/soc/threshold-simulation.
const SIM = {
  days: 30, sample_limit: 500, sampled: 6, evaluated: 6, fraud_confirmed: 3, honest: 3, span_days: 30,
  first_sample_at: "2026-12-01T10:00:00Z", last_sample_at: "2026-12-09T10:00:00Z",
  current: {hold_threshold: 40, block_threshold: 75, approved: 2, held: 2, blocked: 2, fraud_stopped: 2,
    fraud_stopped_kzt: "400000.00", fraud_missed: 1, fraud_missed_kzt: "250000.00", honest_paused: 2,
    honest_paused_per_1000: 666.7, soc_cases_per_day: 0.1},
  proposed: {hold_threshold: 30, block_threshold: 75, approved: 1, held: 3, blocked: 2, fraud_stopped: 3,
    fraud_stopped_kzt: "650000.00", fraud_missed: 0, fraud_missed_kzt: "0.00", honest_paused: 2,
    honest_paused_per_1000: 666.7, soc_cases_per_day: 0.2},
};
const ru = (r) => r, kk = (_r, k) => k;

test("sliders keep hold below or equal to block and the moved slider wins", () => {
  assert.deepEqual(clampThresholds(30, 75, "hold"), {hold: 30, block: 75});
  assert.deepEqual(clampThresholds(80, 75, "hold"), {hold: 80, block: 80});
  assert.deepEqual(clampThresholds(80, 75, "block"), {hold: 75, block: 75});
  assert.deepEqual(clampThresholds(0, 500, "hold"), {hold: 40, block: 100});
  assert.equal(simPath(30, 35, 80), "/wallet/soc/threshold-simulation?days=30&hold=35&block=80");
  assert.deepEqual(bands(40, 75), {approve: "0–39", pause: "40–74", block: "75–100"});
  assert.deepEqual(bands(60, 60), {approve: "0–59", pause: "—", block: "60–100"});
});

test("CSV carries the API numbers unchanged for current vs proposed", () => {
  assert.equal(delta(SIM, "fraud_stopped_kzt"), 250000);
  assert.equal(delta(SIM, "fraud_missed"), -1);
  const csv = simCsv(SIM, ru);
  assert.ok(csv.startsWith("﻿Показатель,Текущие 40/75,Предлагаемые 30/75,Разница\n"));
  assert.match(csv, /Остановлено денег мошенников, KZT",400000.00,650000.00,250000/);
  assert.match(csv, /Пропущено мошеннических переводов,1,0,-1/);
  assert.match(csv, /Честных переводов на паузе\, на 1 000",666.7,666.7,0/);
  assert.match(csv, /Порог паузы,40,30,-10/);
  assert.match(simCsv(SIM, kk), /Тоқтатылған алаяқтық ақшасы, KZT",400000.00,650000.00/);
  assert.equal(simRows(kk).length, simRows(ru).length);
});

for (const [lang, T] of [["ru", ru], ["kk", kk]]) test(`simulator card renders API figures in ${lang}`, () => {
  const ui = socUI({T, E: s => String(s ?? "").replaceAll("<", "&lt;"), amount: v => Number(v).toLocaleString("ru-RU") + " ₸",
    status: s => s, label: s => s, caseState: s => s, lang: () => lang, loading: () => false, days: () => 30});
  const html = ui.simulator(SIM);
  assert.match(html, /name="sim-hold" value="30"/);
  assert.match(html, /name="sim-block" value="75"/);
  assert.match(html, /data-sim-proposed="fraud_stopped_kzt">650\s000 ₸/);
  assert.match(html, /data-sim-current="fraud_missed">1</);
  assert.match(html, /data-sim-proposed="soc_cases_per_day">0,2</);
  assert.match(html, /download="threshold-simulation-30-75-30d.csv"/);
  assert.match(html, /data-action="sim-print"/);
  assert.match(html, /class="sim-report"/);
  assert.match(html, lang === "ru" ? /Симулятор порогов/ : /Шектер симуляторы/);
  assert.doesNotMatch(html, lang === "ru" ? /Шектер симуляторы/ : /Симулятор порогов/);
  assert.match(ui.simulator(null, {failed: true}), lang === "ru" ? /недоступен/ : /қолжетімсіз/);
});
