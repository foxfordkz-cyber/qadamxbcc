// "Квитанция / Түбіртек" for a transfer the bank paused, cancelled, blocked or released
// after a pause. It repeats only what the transfer detail already shows, adds the code of
// the bank's journal record and a QR code for the public check (no sign-in, no names).
import { qrSvg } from "./qr.mjs";
import { ledgerInstant } from "./wallet-date.mjs";

const DECISIONS = {
  hold: ["Пауза для проверки", "Тексеруге арналған кідіріс"],
  block: ["Перевод остановлен", "Аударым тоқтатылды"],
};
const OUTCOMES = {
  held: ["На паузе, деньги на счёте", "Кідірісте, ақша шотта"],
  released: ["Отправлен после паузы", "Кідірістен кейін жіберілді"],
  cancelled: ["Отменён, деньги на счёте", "Тоқтатылды, ақша шотта"],
  blocked: ["Остановлен, деньги на счёте", "Тоқтатылды, ақша шотта"],
};
const ACTORS = {
  client: ["Вы", "Сіз"],
  bank: ["Банк, автоматическая проверка", "Банк, автоматты тексеру"],
  trusted_contact: ["Доверенный контакт", "Сенімді адам"],
  officer: ["Сотрудник банка", "Банк қызметкері"],
  timer: ["Таймер паузы", "Кідіріс таймері"],
};
const BADGES = { held: "cooling_off", released: "approved", cancelled: "cancelled", blocked: "blocked" };

/** Transfers that may carry a receipt: every pause and block, and a release after a pause. */
export function hasReceipt(tx) {
  return ["cooling_off", "cancelled", "blocked"].includes(tx?.status) || (tx?.status === "approved" && Boolean(tx?.resolved_at));
}

export function fullTime(value) {
  const local = ledgerInstant(value);
  return local ? local.day.split("-").reverse().join(".") + " · " + local.time : "—";
}

export function groupCode(code) {
  return String(code ?? "").replace(/(.{4})(?=.)/g, "$1 ");
}

export function checkUrl(origin, data) {
  const path = String(data?.check_path ?? "");
  return /^\/r\/[A-Za-z0-9_-]{22}\.[0-9a-f]{12}$/.test(path) ? String(origin).replace(/\/+$/, "") + path : "";
}

const pick = (labels, T, fallback = "—") => (labels ? T(...labels) : fallback);

export function receiptView(data, { T, E, amount, lang, origin, button }) {
  const heading = `<div class="heading"><h1 tabindex="-1">${E(T("Квитанция", "Түбіртек"))}</h1><p>${E(T("Решение банка по переводу", "Аударым бойынша банк шешімі"))}</p></div>`;
  const back = button("refresh-detail", T("Вернуться к переводу", "Аударымға оралу"), "secondary");
  if (data?.unavailable) {
    return heading + `<section class="paper" role="status"><p>${E(T("Для этой операции квитанция не формируется: банк её не приостанавливал.", "Бұл операцияға түбіртек жасалмайды: банк оны кідіртпеген."))}</p></section>` + back;
  }
  if (data?.unverifiable) {
    return heading + `<section class="paper" role="alert"><p>${E(T("Не удалось подтвердить запись о решении. Не пересылайте квитанцию и позвоните в банк по номеру 505.", "Шешім туралы жазбаны растау мүмкін болмады. Түбіртекті жібермеңіз, банкке 505 нөміріне қоңырау шалыңыз."))}</p><a class="text-button" href="tel:505">${E(T("Позвонить в BCC · 505", "BCC-ге қоңырау шалу · 505"))}</a></section>` + back;
  }
  const r = data?.receipt;
  if (!r) return heading;
  const key = lang === "ru" ? "reason_ru" : "reason_kk";
  const url = checkUrl(origin, data);
  const rows = [
    [T("Номер операции", "Операция нөмірі"), `<span class="break-id">${E(r.operation)}</span>`],
    [T("Дата и время", "Күні мен уақыты"), E(fullTime(r.decided_at))],
    [T("Решение банка", "Банк шешімі"), E(pick(DECISIONS[r.decision], T))],
    [T("Итог", "Нәтиже"), E(pick(OUTCOMES[r.outcome], T))],
    ...(r.resolved_at ? [[T("Завершено", "Аяқталды"), E(fullTime(r.resolved_at))]] : []),
    [T("Кто действовал", "Кім әрекет етті"), E(pick(ACTORS[r.actor], T))],
  ];
  const reasons = (data.reasons ?? []).filter((x) => x?.[key]);
  const party = data.recipient ? `<p class="receipt-party-line">${E(data.recipient.display_name)} · ${E(data.recipient.iban_masked)}</p>` : "";
  return heading +
    `<section class="paper transfer-receipt" data-receipt-outcome="${E(r.outcome)}"><div class="receipt-top"><span class="wb ${E(BADGES[r.outcome] ?? "")}">${E(pick(OUTCOMES[r.outcome], T))}</span><strong class="amount">${amount(r.amount)}</strong>${party}</div>` +
    `<dl class="receipt-rows">${rows.map(([dt, dd]) => `<div><dt>${E(dt)}</dt><dd>${dd}</dd></div>`).join("")}</dl></section>` +
    `<section class="paper receipt-reasons"><h2>${E(T("Причины решения", "Шешім себептері"))}</h2>` +
    (reasons.length ? `<ul>${reasons.map((x) => `<li>${E(x[key])}</li>`).join("")}</ul>` : `<p>${E(T("Причины не указаны.", "Себептері көрсетілмеген."))}</p>`) +
    (data.resolution?.[key] ? `<p class="receipt-resolution"><strong>${E(T("Чем закончилось", "Немен аяқталды"))}</strong><br>${E(data.resolution[key])}</p>` : "") +
    `</section>` +
    `<section class="paper receipt-check"><h2>${E(T("Проверка подлинности", "Түпнұсқалығын тексеру"))}</h2>` +
    (url ? `<div class="qr-box">${qrSvg(url, T("QR-код проверки квитанции", "Түбіртекті тексеру QR-коды"))}</div>` : "") +
    `<p>${E(T("Наведите камеру телефона на код. Страница банка покажет, подлинная ли квитанция и не изменена ли она. Имена, счета и точная сумма там не показываются.", "Телефон камерасын кодқа бағыттаңыз. Банк беті түбіртектің түпнұсқа екенін және өзгертілмегенін көрсетеді. Онда есімдер, шоттар және нақты сома көрсетілмейді."))}</p>` +
    `<dl class="receipt-rows"><div><dt>${E(T("Код записи", "Жазба коды"))}</dt><dd><code class="record-code">${E(groupCode(data.record_short))}</code></dd></div></dl>` +
    (url ? `<a class="secondary receipt-link" href="${E(url)}" target="_blank" rel="noopener noreferrer">${E(T("Открыть страницу проверки", "Тексеру бетін ашу"))}</a>` : "") +
    `</section>` +
    `<p class="fine receipt-note">${E(T("Решение записано в журнал банка в момент паузы и подписано банком. Учебный режим.", "Шешім кідіріс сәтінде банк журналына жазылып, банк қол қойған. Оқу режимі."))}</p>` +
    back;
}
