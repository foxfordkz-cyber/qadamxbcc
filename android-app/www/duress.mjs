// Client side of the duress PIN (Bekzat's silent alarm). The app never shows anything that
// differs between the two PINs: the server answers both alike. Only after a sign-in with the
// normal PIN does History offer "I'm safe now" for silently held transfers.

export const PIN_PATTERN = /^\d{4,8}$/;

export function pinProblem(pin, duress) {
  if (!PIN_PATTERN.test(pin) || !PIN_PATTERN.test(duress)) return "format";
  if (pin === duress) return "same";
  return "";
}

const pinInput = (name, label, extra = "") =>
  '<label class="pin-field"><span>' + label + '</span><input type="password" name="' + name + '" inputmode="numeric" pattern="[0-9]*" minlength="4" maxlength="8" autocomplete="off" required ' + extra + '></label>';

export function pinSetupView(state, { T, E, button }) {
  const configured = state?.configured === true;
  return '<header class="pin-head"><h1 tabindex="-1">' + T("PIN под принуждением", "Мәжбүрлеу PIN-коды") + '</h1></header>' +
    '<section class="paper pin-explain"><p>' + T(
      "Если вас заставляют сделать перевод, введите этот PIN: приложение будет выглядеть как обычно, банк задержит деньги и позвонит вам.",
      "Егер сізді аударым жасауға мәжбүрлесе, осы PIN-ді енгізіңіз: қолданба әдеттегідей көрінеді, банк ақшаны ұстап, сізге қоңырау шалады.") + '</p>' +
    '<p class="fine">' + T("Перевод всегда подтверждается PIN-кодом. Обычный PIN отправляет деньги, второй — нет. Никто рядом не увидит разницы.",
      "Аударым әрдайым PIN-кодпен расталады. Қалыпты PIN ақшаны жібереді, екіншісі — жоқ. Жаныңыздағы ешкім айырмашылықты көрмейді.") + '</p>' +
    (configured ? '<p class="pin-on" role="status">' + T("PIN-коды заданы. Можно задать новые.", "PIN-кодтар орнатылған. Жаңасын қоюға болады.") + '</p>' : "") + '</section>' +
    '<form id="pin-form" class="paper form-stack" autocomplete="off">' +
    pinInput("pin", T("Обычный PIN (4–8 цифр)", "Қалыпты PIN (4–8 сан)")) +
    pinInput("duress_pin", T("PIN под принуждением", "Мәжбүрлеу PIN-коды")) +
    '<p class="fine">' + T("Он должен отличаться от обычного. Запомните оба и никому не называйте.", "Ол қалыптысынан өзгеше болуы керек. Екеуін де есте сақтап, ешкімге айтпаңыз.") + '</p>' +
    '<button class="primary" type="submit">' + (configured ? T("Сохранить новые PIN", "Жаңа PIN-ді сақтау") : T("Сохранить PIN", "PIN-ді сақтау")) + '</button></form>';
}

export function transferPinField(T) {
  return '<div class="transfer-pin">' + pinInput("transfer-pin", T("PIN-код для подтверждения", "Растауға арналған PIN-код")) + '</div>';
}

export function unlockView({ T, button }) {
  return '<section class="unlock"><h1 tabindex="-1">' + T("Введите PIN", "PIN енгізіңіз") + '</h1>' +
    '<p>' + T("Для входа в кошелёк.", "Әмиянға кіру үшін.") + '</p>' +
    '<form id="unlock-form" class="form-stack" autocomplete="off">' + pinInput("unlock-pin", "PIN", "autofocus") +
    '<button class="primary" type="submit">' + T("Войти", "Кіру") + '</button></form>' +
    button("logout", T("Выйти", "Шығу"), "text-button") + '</section>';
}

export function safeView(items, operations, { T, E, amount, when }) {
  if (!items?.length) return "";
  const rows = items.map((id) => {
    const op = (operations || []).find((o) => o.transaction_id === id) || {};
    return '<form class="safe-row" data-safe="' + E(id) + '"><div><strong>' + E(op.counterparty || T("Перевод", "Аударым")) + '</strong>' +
      '<small>' + (op.amount ? amount(op.amount) + " · " : "") + (op.created_at ? E(when(op.created_at)) : "") + '</small></div>' +
      pinInput("safe-pin", T("PIN", "PIN")) +
      '<button class="primary" type="submit">' + T("Я в безопасности", "Мен қауіпсіздемін") + '</button></form>';
  }).join("");
  return '<section class="paper safe-now"><h2>' + T("Вы в безопасности?", "Сіз қауіпсіздесіз бе?") + '</h2>' +
    '<p>' + T("Если опасность миновала, сообщите банку. Сотрудник свяжется с вами.", "Қауіп өтсе, банкке хабарлаңыз. Қызметкер сізбен хабарласады.") + '</p>' + rows + '</section>';
}
