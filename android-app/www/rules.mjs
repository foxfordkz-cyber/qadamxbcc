// "My rules": the client's own limit for a new recipient, night transfers off and the credit lock.
// Tightening works at once. Relaxing waits (the server says how long), so a caller who is
// pressing the client cannot lift a rule during the call.

const FIELDS = {
  max_new_recipient_kzt: ["Лимит новому получателю", "Жаңа алушыға лимит"],
  night_transfers_off: ["Ночные переводы", "Түнгі аударымдар"],
};

// Empty text removes the limit; anything that is not a positive amount is refused.
export function parseLimit(text) {
  const value = String(text ?? "").replace(/\s+/g, "").replace(",", ".");
  if (!value) return null;
  return /^\d+(\.\d{1,2})?$/.test(value) && Number(value) > 0 ? value : undefined;
}

// Send only what changed, as the server expects.
export function changes(rules, limitText, nightOff) {
  const limit = parseLimit(limitText);
  if (limit === undefined) return undefined;
  const body = {};
  const current = rules.max_new_recipient_kzt === null ? null : Number(rules.max_new_recipient_kzt);
  if ((limit === null ? null : Number(limit)) !== current) body.max_new_recipient_kzt = limit;
  if (nightOff !== rules.night_transfers_off) body.night_transfers_off = nightOff;
  return body;
}

export function rulesView(data, { T, E, amount, when, button }) {
  if (!data?.rules) return "";
  const { rules, lock, error } = data;
  const hours = Number(rules.relax_delay_hours);
  const pending = (rules.pending || []).map((p) =>
    "<li><b>" + E(T(...(FIELDS[p.field] || [p.field, p.field]))) + "</b> · " +
    (p.field === "night_transfers_off"
      ? T("снова разрешатся", "қайта рұқсат етіледі")
      : p.value === null ? T("лимит снимется", "лимит алынады") : T("станет ", "болады: ") + amount(p.value)) +
    " · " + E(when(p.effective_at)) + "</li>").join("");
  return '<h1 tabindex="-1">' + T("Мои правила", "Менің ережелерім") + "</h1>" +
    "<p>" + T("Ужесточить можно сразу. Смягчение вступает в силу через " + hours + " ч.", "Қатайту бірден іске қосылады. Жеңілдету " + hours + " сағаттан кейін күшіне енеді.") + "</p>" +
    '<form id="rules-form" class="form-stack paper">' +
    "<label>" + T("Максимум новому получателю, ₸", "Жаңа алушыға ең көбі, ₸") +
    '<input name="limit" inputmode="decimal" autocomplete="off" value="' + E(rules.max_new_recipient_kzt === null ? "" : String(Number(rules.max_new_recipient_kzt))) + '" placeholder="' + T("Без лимита", "Лимитсіз") + '"></label>' +
    '<label class="consent"><input type="checkbox" name="night"' + (rules.night_transfers_off ? " checked" : "") + "> " + T("Не отправлять переводы ночью", "Түнде аударым жібермеу") + "</label>" +
    (error ? '<p role="alert">' + T("Введите положительную сумму или оставьте поле пустым.", "Оң соманы енгізіңіз немесе өрісті бос қалдырыңыз.") + "</p>" : "") +
    "<button>" + T("Сохранить правила", "Ережелерді сақтау") + "</button></form>" +
    (pending ? '<section class="paper" role="status"><h2>' + T("Ожидают вступления", "Күшіне енуін күтуде") + "</h2><ul>" + pending + "</ul></section>" : "") +
    '<section class="paper"><h2>' + T("Запрет на кредиты", "Кредитке тыйым") + "</h2><p>" +
    (lock?.enabled
      ? lock.disable_at
        ? T("Ещё действует. Отключится ", "Әлі іске қосулы. Өшетін уақыты: ") + E(when(lock.disable_at))
        : T("Включён: новые кредиты и увеличение лимита отклоняются.", "Қосулы: жаңа кредит пен лимитті көтеру қабылданбайды.")
      : T("Выключен. Включите, чтобы никто не оформил кредит под давлением.", "Өшірулі. Қысыммен кредит рәсімделмеуі үшін қосыңыз.")) +
    "</p>" +
    (!lock?.enabled || lock.disable_at
      ? button("credit-lock-on", T("Включить запрет", "Тыйымды қосу"))
      : button("credit-lock-off", T("Отключить через " + hours + " ч", hours + " сағаттан кейін өшіру"), "secondary")) +
    "</section><p class=\"screen-foot\">" + T("Учебный стенд · кредиты синтетические", "Оқу стенді · кредиттер жасанды") + "</p>";
}
