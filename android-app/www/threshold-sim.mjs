// "What if we change the thresholds" — presentation helpers only.
// Every figure comes from GET /wallet/soc/threshold-simulation; nothing is recomputed here.

export const CURRENT_HOLD = 40;
export const CURRENT_BLOCK = 75;

export function simPath(days, hold, block) {
  return "/wallet/soc/threshold-simulation?days=" + Number(days) + "&hold=" + Number(hold) + "&block=" + Number(block);
}

// Keep 1 <= hold <= block <= 100 while a slider moves; the moved one wins.
export function clampThresholds(hold, block, moved) {
  const h = Math.max(1, Math.min(100, Math.round(Number(hold) || CURRENT_HOLD)));
  const b = Math.max(1, Math.min(100, Math.round(Number(block) || CURRENT_BLOCK)));
  if (h <= b) return { hold: h, block: b };
  return moved === "block" ? { hold: b, block: b } : { hold: h, block: h };
}

export function bands(hold, block) {
  return {
    approve: hold > 0 ? "0–" + (hold - 1) : "—",
    pause: block > hold ? hold + "–" + (block - 1) : "—",
    block: block + "–100",
  };
}

// better: +1 when a higher value is better for the bank, -1 when lower is better.
export function simRows(T) {
  return [
    { key: "fraud_stopped_kzt", money: true, better: 1, label: T("Остановлено денег мошенников", "Тоқтатылған алаяқтық ақшасы") },
    { key: "fraud_stopped", better: 1, label: T("Остановлено мошеннических переводов", "Тоқтатылған алаяқтық аударымдары") },
    { key: "fraud_missed", better: -1, label: T("Пропущено мошеннических переводов", "Өткізіп алынған алаяқтық аударымдары") },
    { key: "fraud_missed_kzt", money: true, better: -1, label: T("Пропущено денег мошенников", "Өткізіп алынған алаяқтық ақшасы") },
    { key: "honest_paused_per_1000", decimal: true, better: -1, label: T("Честных переводов на паузе, на 1 000", "Кідіртілген адал аударымдар, 1 000-ға") },
    { key: "soc_cases_per_day", decimal: true, better: -1, label: T("Дел SOC в день", "Тәулігіне SOC істері") },
    { key: "held", better: 0, label: T("Пауза 15 минут", "15 минуттық кідіріс") },
    { key: "blocked", better: 0, label: T("Отклонено", "Қабылданбады") },
  ];
}

export function delta(sim, key) {
  const a = sim?.current?.[key], b = sim?.proposed?.[key];
  if (a == null || b == null) return null;
  return Math.round((Number(b) - Number(a)) * 100) / 100;
}

// Plain numbers (dot decimals) so spreadsheets parse them in any locale; UTF-8 BOM for Excel.
export function simCsv(sim, T) {
  const cell = v => {
    const s = v == null ? "" : String(v);
    return /[";\n,]/.test(s) ? '"' + s.replaceAll('"', '""') + '"' : s;
  };
  const p = sim.proposed, c = sim.current;
  const lines = [
    [T("Показатель", "Көрсеткіш"), T("Текущие", "Қазіргі") + " " + c.hold_threshold + "/" + c.block_threshold,
      T("Предлагаемые", "Ұсынылған") + " " + p.hold_threshold + "/" + p.block_threshold, T("Разница", "Айырма")],
    ...simRows(T).map(r => [r.label + (r.money ? ", KZT" : ""), c[r.key], p[r.key], delta(sim, r.key)]),
    [T("Порог паузы", "Кідіріс шегі"), c.hold_threshold, p.hold_threshold, p.hold_threshold - c.hold_threshold],
    [T("Порог блокировки", "Бұғаттау шегі"), c.block_threshold, p.block_threshold, p.block_threshold - c.block_threshold],
    [T("Период, дн.", "Кезең, күн"), sim.days, sim.days, ""],
    [T("Переводов в выборке", "Іріктемедегі аударымдар"), sim.evaluated, sim.evaluated, ""],
    [T("Подтверждённое мошенничество", "Расталған алаяқтық"), sim.fraud_confirmed, sim.fraud_confirmed, ""],
  ];
  return "﻿" + lines.map(l => l.map(cell).join(",")).join("\n") + "\n";
}
