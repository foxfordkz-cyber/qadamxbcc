// "Someone asked me to receive or forward money": three short steps for an innocent money mule.
// 1) check questions, 2) one tap freezes only the chosen incoming sums and opens a SOC case,
// 3) a dated confirmation with a code that shows the client reported it themselves.
// Copy is short and calm on purpose: no legal threats, one clear next action.

export const QUESTIONS = [
  ["asked_to_receive", "Вас просили принять деньги на вашу карту?", "Сізден картаңызға ақша қабылдауды сұрады ма?"],
  ["asked_to_forward", "Просили перевести их дальше или снять наличными?", "Оны әрі қарай аударуды не қолма-қол алуды сұрады ма?"],
  ["promised_reward", "Обещали за это деньги или работу?", "Бұл үшін ақы не жұмыс уәде етті ме?"],
  ["knows_sender", "Вы лично знаете отправителя?", "Жіберушіні жеке танисыз ба?"],
];

export function emptyMule() {
  return { step: 1, answers: {}, selected: [], receipt: null, requestId: null };
}

export function answered(state) {
  return QUESTIONS.every(([key]) => typeof state.answers[key] === "boolean");
}

// The usual pattern: someone else's money arrives and must be moved on, often for a fee.
export function looksLikeMule(answers) {
  return !!(answers.asked_to_receive || answers.asked_to_forward || answers.promised_reward);
}

// Only completed incoming credits that are not already disputed or returned can be frozen.
export function freezable(items) {
  return (items || []).filter((i) => ["none", "cleared"].includes(i.review_state) && !i.refund_transaction_id);
}

export function requestBody(state) {
  const answers = Object.fromEntries(QUESTIONS.map(([key]) => [key, state.answers[key] === true]));
  return { request_id: state.requestId, answers, original_ids: [...state.selected], confirmed: true };
}

export function muleView(state, data, { T, E, amount, when, button }) {
  const steps = [T("Вопросы", "Сұрақтар"), T("Заморозка", "Тоқтату"), T("Готово", "Дайын")];
  const head =
    '<header class="mule-head"><h1 tabindex="-1">' + T("Попросили принять или переслать деньги?", "Ақша қабылдауды не аударуды сұрады ма?") + "</h1>" +
    '<ol class="mule-steps">' + steps.map((s, i) => '<li' + (i + 1 === state.step ? ' aria-current="step"' : i + 1 < state.step ? ' class="done"' : "") + "><b>" + (i + 1) + "</b><span>" + s + "</span></li>").join("") + "</ol></header>";
  const call =
    '<a class="mule-call" href="tel:505"><b>505</b><span>' + T("Позвонить в банк", "Банкке қоңырау шалу") + "</span></a>";
  if (state.step === 3 && state.receipt) {
    const r = state.receipt;
    return head +
      '<section class="paper mule-receipt" role="status"><i class="mule-ok" aria-hidden="true">✓</i>' +
      "<h2>" + T("Вы сообщили сами", "Сіз өзіңіз хабарладыңыз") + "</h2>" +
      "<p>" + T("Банк получил ваше обращение", "Банк өтінішіңізді алды") + " " + E(when(r.reported_at)) + ".</p>" +
      '<p class="mule-code-label">' + T("Код подтверждения", "Растау коды") + '</p><p class="mule-code" translate="no">' + E(r.code) + "</p>" +
      '<dl class="mule-facts"><dt>' + T("Заморожено", "Тоқтатылды") + "</dt><dd>" + amount(r.reserved_kzt) + "</dd>" +
      "<dt>" + T("Доступно", "Қолжетімді") + "</dt><dd>" + amount(r.available_kzt) + "</dd></dl>" +
      "<p>" + T("Сохраните код. Он показывает, что вы сами обратились в банк. Назовите его, если вам позвонят из банка.", "Кодты сақтаңыз. Ол банкке өзіңіз жүгінгеніңізді көрсетеді. Банктен қоңырау шалса, осы кодты айтыңыз.") + "</p>" +
      button("mule-copy", T("Скопировать код", "Кодты көшіру"), "secondary") + "</section>" +
      '<section class="paper mule-next"><h2>' + T("Что дальше", "Әрі қарай") + "</h2><ul>" +
      "<li>" + T("Не переводите и не снимайте эти деньги.", "Бұл ақшаны аудармаңыз және шешпеңіз.") + "</li>" +
      "<li>" + T("Не отвечайте тем, кто просил о переводе.", "Аударуды сұраған адамдарға жауап бермеңіз.") + "</li>" +
      "<li>" + T("Сотрудник безопасности проверит поступления и свяжется с вами.", "Қауіпсіздік қызметкері түсімдерді тексеріп, сізбен хабарласады.") + "</li></ul>" +
      call + "</section>" + button("home", T("На главную", "Басты бетке"), "secondary");
  }
  if (state.step === 2) {
    const items = freezable(data?.incoming);
    const rows = items.map((i) => {
      const on = state.selected.includes(i.original_id);
      return '<label class="mule-payment"><input type="checkbox" name="mule-payment" value="' + E(i.original_id) + '"' + (on ? " checked" : "") + ">" +
        "<span><strong>" + E(i.payer?.display_name || T("Отправитель", "Жіберуші")) + "</strong><small>" + E(when(i.received_at)) + "</small></span>" +
        "<b>+" + amount(i.amount) + "</b></label>";
    }).join("");
    const total = items.filter((i) => state.selected.includes(i.original_id)).reduce((t, i) => t + Number(i.amount || 0), 0);
    return head +
      '<section class="paper"><h2>' + T("Какие деньги вас просили переслать?", "Қай ақшаны аударуды сұрады?") + "</h2>" +
      "<p>" + T("Отметьте эти поступления. Заморозим только их — остальные деньги останутся доступны.", "Сол түсімдерді белгілеңіз. Тек соларды тоқтатамыз, қалған ақша қолжетімді болып қалады.") + "</p>" +
      (rows ? '<div class="mule-payments">' + rows + "</div>" : '<p class="empty">' + T("Поступлений для заморозки нет. Позвоните в банк по номеру 505.", "Тоқтататын түсім жоқ. Банкке 505 нөміріне қоңырау шалыңыз.") + "</p>") +
      "</section>" +
      (rows ? '<button class="primary mule-freeze" data-action="mule-freeze"' + (state.selected.length ? "" : " disabled") + ">" +
        (state.selected.length ? T("Заморозить", "Тоқтату") + " " + amount(total) + " " + T("и сообщить в банк", "және банкке хабарлау") : T("Отметьте поступления", "Түсімдерді белгілеңіз")) + "</button>" : "") +
      '<p class="fine">' + T("Деньги не вернутся отправителю автоматически. Решение примет служба безопасности банка.", "Ақша жіберушіге автоматты түрде қайтпайды. Шешімді банктің қауіпсіздік қызметі қабылдайды.") + "</p>" +
      button("mule-back", T("Назад к вопросам", "Сұрақтарға оралу"), "text-button") + call;
  }
  const yes = T("Да", "Иә"), no = T("Нет", "Жоқ");
  const qs = QUESTIONS.map(([key, ru, kk], i) => {
    const v = state.answers[key];
    return '<fieldset class="mule-question"><legend>' + (i + 1) + ". " + T(ru, kk) + "</legend>" +
      '<label><input type="radio" name="' + key + '" value="yes"' + (v === true ? " checked" : "") + "><span>" + yes + "</span></label>" +
      '<label><input type="radio" name="' + key + '" value="no"' + (v === false ? " checked" : "") + "><span>" + no + "</span></label></fieldset>";
  }).join("");
  const hint = !answered(state) ? ""
    : looksLikeMule(state.answers)
      ? '<p class="mule-hint warn" role="status">' + T("Похоже на схему, когда через вашу карту прогоняют чужие деньги. Не переводите их дальше — заморозьте на следующем шаге.", "Бұл бөтен ақшаны картаңыз арқылы өткізу тәсіліне ұқсайды. Оны әрі қарай аудармаңыз — келесі қадамда тоқтатыңыз.") + "</p>"
      : '<p class="mule-hint" role="status">' + T("Признаков схемы мало. Если сомневаетесь, всё равно можно сообщить в банк.", "Белгілер аз. Күмәніңіз болса, бәрібір банкке хабарлай аласыз.") + "</p>";
  const prior = data?.mine?.[0];
  return head +
    '<p class="mule-lead">' + T("Так мошенники прогоняют украденные деньги через чужие карты. Если вы сообщите сами, это защитит вас.", "Алаяқтар ұрланған ақшаны осылай бөтен карталар арқылы өткізеді. Өзіңіз хабарласаңыз, бұл сізді қорғайды.") + "</p>" +
    (prior ? '<p class="mule-prior">' + T("Ваше прошлое обращение", "Алдыңғы өтінішіңіз") + ": <b translate=\"no\">" + E(prior.code) + "</b> · " + E(when(prior.reported_at)) + "</p>" : "") +
    '<form id="mule-form" class="form-stack">' + qs + hint +
    '<button class="primary" type="submit"' + (answered(state) ? "" : " disabled") + ">" + T("Далее", "Әрі қарай") + "</button></form>" + call;
}
