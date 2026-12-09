// Confirmation PIN and duress PIN. The app cannot tell them apart and never stores them.
export const validPin = value => /^\d{4,8}$/.test(value);

// Returns the request body, or the reason it must not be sent.
export function pinSetup(pin, again, duress) {
  if (![pin, duress].every(validPin)) return {error: "format"};
  if (pin !== again) return {error: "repeat"};
  if (pin === duress) return {error: "same"};
  return {body: {pin, duress_pin: duress}};
}

export function pinInput(name, label, E) {
  return `<label>${E(label)}<input name="${name}" id="${name}" type="password" inputmode="numeric" pattern="[0-9]{4,8}" minlength="4" maxlength="8" autocomplete="off" required></label>`;
}

export function pinView(data, {T, E}) {
  if (!data) return "";
  const errors = {
    format: T("PIN — от 4 до 8 цифр.", "PIN 4-тен 8 санға дейін болуы керек."),
    repeat: T("Обычный PIN введён по-разному.", "Қалыпты PIN екі рет бірдей енгізілмеді."),
    same: T("Тревожный PIN должен отличаться от обычного.", "Дабыл PIN-і қалыпты PIN-нен бөлек болуы керек."),
  };
  const state = data.configured
    ? T("PIN уже задан. Новая пара заменит старую.", "PIN орнатылған. Жаңа жұп ескісін ауыстырады.")
    : T("PIN ещё не задан.", "PIN әлі орнатылмаған.");
  return `<div class="screen-title"><h1>${T("PIN и тревожный PIN", "PIN және дабыл PIN-і")}</h1><p>${state}</p></div>
  <section class="paper"><p>${T("Если вас заставляют перевести деньги, введите тревожный PIN. Экран будет выглядеть как обычный успех, а банк тихо задержит деньги и подключит сотрудника.", "Сізді ақша аударуға мәжбүрлесе, дабыл PIN-ін теріңіз. Экран кәдімгі сәтті аударымдай көрінеді, ал банк ақшаны үнсіз ұстап, қызметкерді қосады.")}</p>
  <form id="pin-form" class="form-stack">${pinInput("pin", T("Обычный PIN", "Қалыпты PIN"), E)}${pinInput("pin_again", T("Обычный PIN ещё раз", "Қалыпты PIN тағы бір рет"), E)}${pinInput("duress_pin", T("Тревожный PIN", "Дабыл PIN-і"), E)}
  ${data.error ? `<p role="alert" class="fine">${errors[data.error]}</p>` : ""}${data.saved ? `<p role="status" class="fine">${T("Сохранено.", "Сақталды.")}</p>` : ""}
  <button class="primary" type="submit">${T("Сохранить", "Сақтау")}</button></form></section>`;
}
