import { ownRuleFirst, ownRuleText } from "./rules.mjs";
// "Почему пауза?": explains a held transfer using only what the server returned.
// The comparison row is built from the server's own reason evidence (synthetic
// training data) and is labelled so it is never read as real bank statistics.
const SKIP = new Set(["CUSTOMER_CANCELLED"]);

// The client's own rule comes first and is named in their words.
export function pauseReasons(tx) {
  const reasons = Array.isArray(tx?.reasons) ? tx.reasons : [];
  return ownRuleFirst(reasons.filter(r => r && !SKIP.has(r.code) && (r.reason_ru || r.reason_kk))).map(r => {
    if (r.code !== "CLIENT_RULE_BREACH") return r;
    const ru = ownRuleText(r, (x) => x), kk = ownRuleText(r, (_, x) => x);
    return ru ? {...r, reason_ru: ru + ". " + r.reason_ru, reason_kk: kk + ". " + r.reason_kk} : r;
  });
}

export function amountComparison(tx) {
  const spike = pauseReasons(tx).find(r => r.code === "AMOUNT_SPIKE");
  const e = spike?.evidence;
  if (!e || !e.amount || !e.avg || !e.ratio) return null;
  return {amount: String(e.amount), avg: String(e.avg), ratio: String(e.ratio)};
}

export function pauseWhy(tx, T, E, lang, open = false, summary = "") {
  const reasons = pauseReasons(tx);
  if (!reasons.length) return "";
  const key = lang === "ru" ? "reason_ru" : "reason_kk";
  const rows = reasons.map(r => {
    const delta = Number(r.score_delta);
    const badge = Number.isFinite(delta) && delta > 0 ? `<b>+${E(delta)}</b>` : "";
    return `<li><span>${E(r[key] || r.reason_ru || r.reason_kk)}</span>${badge}</li>`;
  }).join("");
  const cmp = amountComparison(tx);
  const compare = cmp
    ? `<p class="why-pause-compare"><strong>${T("Эта сумма","Бұл сома")}:</strong> ${E(cmp.amount)} ₸ · <strong>${T("в учебных данных обычно","оқу деректерінде әдетте")}:</strong> ${E(cmp.avg)} ₸ · ${T("в","")} ${E(cmp.ratio)} ${T("раза больше","есе көп")}</p>
       <p class="why-pause-note">${T("Синтетический учебный расчёт, не статистика реального банка.","Синтетикалық оқу есебі, нақты банк статистикасы емес.")}</p>`
    : "";
  const score = Number.isFinite(Number(tx.risk_score))
    ? `<p class="why-pause-score">${T("Оценка риска сервера","Сервердің тәуекел бағасы")}: <strong>${E(Number(tx.risk_score))}/100</strong></p>` : "";
  return `<details class="why-pause" data-why-pause${open ? " open" : ""}><summary>${summary || T("Почему пауза?","Неге кідіріс?")}</summary>${score}<ul>${rows}</ul>${compare}
    <p class="why-pause-note">${T("Деньги остаются на счёте, пока вы не подтвердите перевод. Учебный режим.","Сіз растамайынша ақша шотта қалады. Оқу режимі.")}</p></details>`;
}
