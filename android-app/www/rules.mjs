// The client's own rules and the credit lock (Bekzat's backend). Tightening applies at once;
// relaxing waits 24 hours, so a scammer on the phone cannot talk the client out of it.

export const LIMITS = ["50000", "100000", "200000"];

export function effectiveText(iso, T, now = new Date()) {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  const hm = String(at.getHours()).padStart(2, "0") + ":" + String(at.getMinutes()).padStart(2, "0");
  const day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diff = Math.round((day(at) - day(now)) / 86400000);
  if (diff <= 0) return T("вступит в силу сегодня в ", "бүгін ") + hm + T("", " күшіне енеді");
  if (diff === 1) return T("вступит в силу завтра в ", "ертең ") + hm + T("", " күшіне енеді");
  const date = String(at.getDate()).padStart(2, "0") + "." + String(at.getMonth() + 1).padStart(2, "0");
  return T("вступит в силу ", "") + date + T(" в ", " ") + hm + T("", " күшіне енеді");
}

const pendingFor = (rules, field) => (rules?.pending || []).find((p) => p.field === field);

export function rulesView(rules, lock, { T, E, amount }) {
  const limit = rules?.max_new_recipient_kzt == null ? null : String(Math.round(Number(rules.max_new_recipient_kzt)));
  const limitWait = pendingFor(rules, "max_new_recipient_kzt");
  const nightWait = pendingFor(rules, "night_transfers_off");
  const later = (p) => p ? '<p class="rule-wait" role="status">' + T("Ослабление ", "Жеңілдету ") + E(effectiveText(p.effective_at, T)) + '</p>' : "";
  const choice = (value, label) => {
    const on = value === limit;
    return '<button class="rule-choice" data-action="rule-limit" data-value="' + (value ?? "") + '" aria-pressed="' + on + '">' + label + '</button>';
  };
  const toggle = (action, on, label, hint) =>
    '<button class="rule-toggle" data-action="' + action + '" role="switch" aria-checked="' + on + '"><span><b>' + label + '</b><small>' + hint + '</small></span><i class="switch" aria-hidden="true"></i></button>';
  return '<header class="rules-head"><h1 tabindex="-1">' + T("Мои правила", "Менің ережелерім") + '</h1>' +
    '<p>' + T("Ужесточение действует сразу. Ослабление — через 24 часа, чтобы мошенник по телефону не уговорил вас.",
      "Қатайту бірден күшіне енеді. Жеңілдету — 24 сағаттан кейін, алаяқ телефонмен көндіре алмауы үшін.") + '</p></header>' +
    '<section class="paper rule"><h2>' + T("Новому получателю — не больше", "Жаңа алушыға — ең көбі") + '</h2>' +
      '<div class="rule-choices">' + LIMITS.map((v) => choice(v, E(amount(v)))).join("") + choice(null, T("Без лимита", "Шексіз")) + '</div>' + later(limitWait) + '</section>' +
    '<section class="paper rule">' + toggle("rule-night", rules?.night_transfers_off === true, T("Без переводов ночью", "Түнде аударым жоқ"), T("С 00:00 до 06:00 переводы ставятся на паузу.", "00:00-ден 06:00-ге дейін аударымдар кідіртіледі.")) + later(nightWait) + '</section>' +
    '<section class="paper rule">' + toggle("credit-lock", lock?.enabled === true, T("Запрет новых кредитов", "Жаңа несиеге тыйым"), T("Кредит или новый лимит не оформить, пока запрет включён.", "Тыйым қосулы тұрғанда несие не жаңа лимит рәсімделмейді.")) +
      (lock?.enabled && lock.disable_at ? '<p class="rule-wait" role="status">' + T("Снятие запрета ", "Тыйымды алу ") + E(effectiveText(lock.disable_at, T)) + '</p>' : "") + '</section>';
}

// The pause screen names the client's own rule first.
export function ownRuleText(reason, T, amount) {
  const rules = String(reason?.evidence?.rules || "").split(",").filter(Boolean);
  const parts = [];
  if (rules.includes("max_new_recipient")) {
    const limit = reason.evidence.limit ? String(reason.evidence.limit).replace(/\s?₸$/, "") + " ₸" : "";
    parts.push(T("новому получателю — не больше ", "жаңа алушыға — ең көбі ") + limit);
  }
  if (rules.includes("night_off")) parts.push(T("без переводов ночью (00:00–06:00)", "түнде аударым жоқ (00:00–06:00)"));
  return parts.length ? T("Ваше правило: ", "Сіздің ережеңіз: ") + parts.join("; ") : "";
}

export function ownRuleFirst(reasons) {
  return [...(reasons || [])].sort((a, b) => (b.code === "CLIENT_RULE_BREACH") - (a.code === "CLIENT_RULE_BREACH"));
}
