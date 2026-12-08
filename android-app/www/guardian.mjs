export const eventNames = {
  evaluated:["Запрос проверен","Сұрау тексерілді"], call_marked:["Клиент отметил звонок","Клиент қоңырауды белгіледі"],
  pause_started:["Началась защитная пауза","Қорғаныс кідірісі басталды"], resolved:["Обновлён итог операции","Операция нәтижесі жаңартылды"],
  call_ended:["Клиент закончил разговор","Клиент сөйлесуді аяқтады"], my_choice:["Клиент подтвердил свой выбор","Клиент өз таңдауын растады"],
  pressure:["Клиент сообщил о давлении","Клиент қысым туралы хабарлады"], contact_queued:["Уведомление поставлено в очередь","Хабарлама кезекке қойылды"],
  family_approved:["Доверенный человек подтвердил сумму и получателя","Сенімді адам сома мен алушыны растады"],
  report_created:["Создано обращение в демо-SOC","Демо-SOC өтініші жасалды"]
};
const icons = {
  "call-transfer":'<path d="M4 4l3-1 3 5-2 2c1 3 3 5 6 6l2-2 5 3-1 3c-1 4-9 0-13-4S1 5 4 4z"/>',
  family:'<path d="M12 21s8-4 8-12V5l-8-3-8 3v4c0 8 8 12 8 12z"/><path d="m8 11 3 3 5-6"/>'
};
const navPaths = {
  home:'<path d="m3 10 9-7 9 7v10h-6v-6H9v6H3z"/>',
  transfer:'<path d="M4 8h15m-4-4 4 4-4 4M20 16H5m4-4-4 4 4 4"/>',
  safety:icons.family, history:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  cases:'<path d="M3 7h18v13H3zM8 7V4h8v3"/>',system:'<path d="M2 12h5l3-7 4 14 3-7h5"/>',
  settings:'<circle cx="12" cy="8" r="3.5"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>'
};
export const navIcon=(key,fallback)=>navPaths[key]?'<svg viewBox="0 0 24 24">'+navPaths[key]+'</svg>':fallback;
export function shortcuts(T) {
  return '<div class="guard-actions">'+[["call-transfer",T("Идёт звонок","Қазір қоңырау жүріп жатыр")],["family",T("Семейный щит","Отбасы қорғанысы")]].map(([key,label])=>
    '<button data-action="'+key+'"><svg viewBox="0 0 24 24" aria-hidden="true">'+icons[key]+'</svg>'+label+'</button>').join("")+'</div>';
}
export function familyView(d,T,button,when) {
  if (!d) return "";
  const state = d.enabled ? (d.disable_at ? T("Выключится","Өшіріледі")+" · "+when(d.disable_at) : T("Щит включён","Қорғаныс қосулы")) : T("Щит выключен","Қорғаныс өшірулі");
  return '<h1>'+T("Семейный щит","Отбасы қорғанысы")+'</h1><section class="paper family-panel"><h2>'+state+'</h2><p>'+T("Асию торопят перевести деньги. На защитной паузе она может попросить Армана перезвонить по знакомому номеру. Он получает объяснение, а её ответ после звонка сохраняется отдельно.","Асияны ақша аударуға асықтыруда. Қорғаныс кідірісінде ол Арманнан таныс нөміріне хабарласуды сұрай алады. Арман себебін көреді, Асияның жауабы бөлек сақталады.")+'</p>'+button(d.enabled && !d.disable_at ? "family-off":"family-on",d.enabled ? (d.disable_at ? T("Оставить щит включённым","Қорғанысты қосулы қалдыру"):T("Запланировать отключение","Өшіруді жоспарлау")):T("Включить защиту","Қорғанысты қосу"))+'<p class="hint">'+T("Отключение щита занимает 24 часа. Каждый участник может сразу отозвать согласие на сообщения.","Қорғаныс 24 сағаттан соң өшеді. Әр қатысушы хабарламаларға келісімін бірден қайтара алады.")+'</p>'+button("contacts",T("Управлять контактами","Контактілерді басқару"),"secondary")+'</section>';
}
export function checkView(d,T,B,when,label) {
  if(!d) return "";
  const on=d.state==="on_call", wait=d.state==="waiting", ready=d.state==="ready", answered=d.state==="answered";
  const heading=on?T("Перевод в обработке","Аударым өңделуде"):wait?T("Разговор завершён","Әңгіме аяқталды"):ready?T("Это были вы?","Бұл сіз бе едіңіз?"):T("Проверка после звонка","Қоңыраудан кейінгі тексеру");
  const body=on?T("Деньги остаются на учебном счёте. Вернитесь сюда, когда закончите разговор.","Ақша оқу шотында қалады. Әңгіме аяқталғанда осы жерге оралыңыз."):wait?T("Пять минут тишины. Вернитесь после","Бес минут тыныштық. Мына уақыттан кейін оралыңыз")+" "+when(d.ready_at):ready?T("Вы сами решили сделать перевод или вас торопили?","Аударым жасауды өзіңіз шештіңіз бе, әлде сізді асықтырды ма?"):answered?T(...eventNames[d.answer]):T("Для этой операции отдельный опрос после звонка не назначен.","Бұл операцияға қоңыраудан кейінгі жеке сауалнама тағайындалмады.");
  return '<section class="paper guard-state"><h1>'+heading+'</h1><p>'+body+'</p>'+
   (on?B("call-end",T("Разговор закончился","Әңгіме аяқталды")):ready?B("choice",T("Это мой выбор","Бұл менің таңдауым")):wait?B("guard-refresh",T("Проверить время","Уақытты тексеру"),"secondary"):"")+((wait||ready)?B("pressure",T("Меня обманывают — отменить перевод","Мені алдап жатыр — аударымды тоқтату"),"secondary"):"")+'</section>'+
   (!on?'<section class="paper"><h2>'+T("Ответ доверенного лица","Сенімді адамның жауабы")+'</h2><p>'+ (d.contact_state?label(d.contact_state):T("Ответа пока нет","Әзірге жауап жоқ"))+'</p>'+(!d.contact_state && d.family_enabled && d.state!=="none"?B("notify-family",T("Попросить перезвонить","Қайта қоңырау шалуды сұрау"),"secondary"):"")+'</section>':"")+B("refresh-detail",T("Открыть квитанцию","Түбіртекті ашу"),"secondary");
}

// "Family protection" (Senim's idea for older clients). Profile → Safety.
export const FAMILY_LIMITS = ["100000", "200000", "500000"];
export function secondSettingsView(settings, T, button, when, amount, escape, webWallet, chosenLimit) {
  if (!settings) return "";
  const on = Boolean(settings.contact_id);
  const contacts = settings.contacts || [];
  const names = contacts.map((contact, index) => [
    contact.id, contact.alias || T("Контакт ", "Сенімді адам ") + (index + 1)
  ]);
  const current = names.find(([id]) => id === settings.contact_id);
  const jury = settings.channel === "jury";
  const delivery = jury ? T("в учебном кабинете", "оқу кабинетінде") :
    settings.channel === "telegram" ? T("в Telegram", "Telegram-да") :
    T("в симуляторе уведомлений", "хабарлама симуляторында");
  const limit = chosenLimit || settings.default_limit_kzt || settings.threshold_kzt;
  const why = '<p class="family-why">' + T(
    "Мошенники торопят. Крупный перевод новому получателю ждёт подтверждения близкого ",
    "Алаяқтар асықтырады. Жаңа алушыға ірі аударым жақыныңыздың растауын ") + delivery +
    T(" — или 24 часа.", " күтеді — немесе 24 сағат.") + '</p>';
  const control = on
    ? '<dl class="family-facts"><dt>' + T("Подтверждает", "Растайды") + '</dt><dd>' + (current ? escape(current[1]) : T("Контакт недоступен", "Сенімді адам қолжетімсіз")) + '</dd>' +
      '<dt>' + T("Лимит", "Шек") + '</dt><dd>' + T("от ", "") + escape(amount(settings.threshold_kzt)) + T("", " бастап") + '</dd></dl>' +
      (settings.disable_at ? '<p class="family-off">' + T("Выключится ", "Өшіріледі: ") + escape(when(settings.disable_at)) + '</p>' +
          (current ? button("second-on", T("Оставить защиту включённой", "Қорғанысты қосулы қалдыру"), "secondary") : "") :
        button("second-off", T("Выключить (через 24 часа)", "Өшіру (24 сағаттан кейін)"), "secondary") +
        '<p class="fine">' + T("Выключение вступает в силу через 24 часа, чтобы мошенник не уговорил вас сделать это во время звонка.", "Алаяқ қоңырау кезінде көндіре алмауы үшін өшіру 24 сағаттан кейін күшіне енеді.") + '</p>')
    : names.length ? '<label>' + T("Кто подтвердит перевод?", "Аударымды кім растайды?") + '<select name="approval-contact">' +
        names.map(([id, name]) => '<option value="' + escape(id) + '">' + escape(name) + '</option>').join("") + '</select></label>' +
        '<fieldset class="family-limits"><legend>' + T("Перевод новому получателю от", "Жаңа алушыға аударым") + '</legend>' +
        FAMILY_LIMITS.map(v => '<label><input type="radio" name="family-limit" value="' + v + '"' + (Number(v) === Number(limit) ? " checked" : "") + '><span>' + escape(amount(v)) + '</span></label>').join("") + '</fieldset>' +
        button("second-on", T("Включить семейную защиту", "Отбасылық қорғанысты қосу")) :
      settings.owner_channel_ready === false
        ? '<p>' + T("Для подключения оператор стенда должен привязать ваш собственный Telegram. Затем выберите близкого.", "Қосу үшін стенд операторы сіздің Telegram аккаунтыңызды байланыстыруы керек. Содан кейін жақыныңызды таңдаңыз.") + '</p>'
        : '<p>' + T("Сначала добавьте доверенного человека и дождитесь его согласия в Telegram.", "Алдымен сенімді адамды қосып, оның Telegram-дағы келісімін күтіңіз.") + '</p>' +
          button("contacts", T("Открыть доверенные контакты", "Сенімді адамдарды ашу"), "secondary");
  return '<section class="paper family-panel"><h2>' + T("Семейная защита", "Отбасылық қорғаныс") + (on ? ' <span class="family-badge">' + T("включена", "қосулы") + '</span>' : "") + '</h2>' +
    why + control + (jury && webWallet ? '<p><a href="/jury">' + T("Приглашение доверенному лицу", "Сенімді адамға шақыру") + '</a></p>' : "") + '</section>';
}

export function countdown(until, now = Date.now()) {
  const left = Math.max(0, Math.floor((Date.parse(until) - now) / 1000));
  const pad = (n) => String(n).padStart(2, "0");
  return pad(Math.floor(left / 3600)) + ":" + pad(Math.floor(left % 3600 / 60)) + ":" + pad(left % 60);
}

export function secondConfirmationView(approval, T, when, escape = String, offline = false) {
  if (!approval) return "";
  const who = approval.contact_alias ? escape(approval.contact_alias) : T("близкого", "жақыныңыздың");
  const timer = approval.expires_at ? '<b class="family-timer" data-countdown="' + escape(approval.expires_at) + '">' + countdown(approval.expires_at) + '</b>' : "";
  const statuses = {
    pending: [T("Ждём подтверждения ", "Растауын күтеміз: ") + who + (timer ? ' · ' + T("или ", "немесе ") + timer : ""),
      T("Без подтверждения перевод можно будет отправить, когда время выйдет. Отменить можно в любой момент.", "Растаусыз аударымды уақыт біткенде жіберуге болады. Кез келген сәтте тоқтатуға болады.")],
    confirmed: [who + T(" подтвердил(а) перевод", " аударымды растады"), T("Сумма и получатель подтверждены. Отправку подтверждаете вы.", "Сома мен алушы расталды. Жіберуді өзіңіз растайсыз.")],
    closed: [T("Запрос закрыт", "Сұрау жабылды"), T("Перевод завершён. Запрос доверенному человеку закрыт.", "Аударым аяқталды. Сенімді адамға жіберілген сұрау жабылды.")],
    suspicious: [who + T(" сомневается", " күмәнданады"), T("Доверенный человек сообщил о подозрении. Отмените перевод или позвоните в банк: 505.", "Сенімді адам күдіктенетінін хабарлады. Аударымды тоқтатыңыз немесе банкке қоңырау шалыңыз: 505.")],
    expired: [T("24 часа прошли", "24 сағат өтті"), T("Подтверждения не было. Теперь перевод можно отправить или отменить.", "Растау болмады. Енді аударымды жіберуге не тоқтатуға болады.")],
    unavailable: [T("Подтверждение недоступно", "Растау қолжетімсіз"), T("Можно отменить перевод или отправить обращение.", "Аударымды тоқтатуға немесе өтініш жіберуге болады.")]
  };
  const handedOff = approval.state === "unavailable" && approval.handed_to_officer === true;
  const [head, body] = handedOff
    ? [T("Дело у сотрудника банка", "Іс банк қызметкерінде"), T("Второе подтверждение недоступно, дело передано сотруднику банка. Перевод удержан, деньги остаются на вашем счёте.", "Екінші растау қолжетімсіз, іс банк қызметкеріне берілді. Аударым ұсталды, ақша шотыңызда қалады.")]
    : statuses[approval.state] || statuses.unavailable;
  const why = approval.state === "pending" ? '<p class="family-why">' + T("Это семейная защита: крупный перевод новому получателю ждёт подтверждения близкого или 24 часа.", "Бұл — отбасылық қорғаныс: жаңа алушыға ірі аударым жақыныңыздың растауын не 24 сағат күтеді.") + '</p>' : "";
  const net = offline ? '<p class="family-offline" role="status">' + T("Нет сети. Показан последний известный статус; он обновится, когда телефон подключится.", "Желі жоқ. Соңғы белгілі күй көрсетілген; телефон қосылғанда жаңарады.") + '</p>' : "";
  return '<div class="callout family-state ' + escape(approval.state) + '" role="status"><strong>' + head + '</strong><p>' + body + '</p>' + why + net + '</div>';
}
export function packetContent(d,T,when,status) {
  const heading=T("Qadam Shield · Пакет инцидента","Qadam Shield · Оқиға құжаттары");
  const lines=[heading, d.transaction_id, when(d.created_at)+" · "+new Intl.NumberFormat(undefined,{maximumFractionDigits:2}).format(Number(d.amount))+" "+(d.currency==="KZT"?"₸ (KZT)":d.currency)+" · "+status(d.status),
    T("Хронология","Оқиғалар реті"),...d.events.map(e=>when(e.at)+" — "+T(...(eventNames[e.kind] ?? ["Обновление проверки","Тексеру жаңартылды"]))),
    ...(d.recipient_reference ? [T("Получатель","Алушы")+" · •••• "+d.recipient_reference] : []),
    ...(d.reports ?? []).map(r => T("Обращение","Өтініш")+" "+r.id+" · "+r.state),
    ...(d.soc_messages ?? []).map(m => when(m.at)+" · "+({
      CASE_INFORMATION_REQUIRED:T("SOC запросил информацию","SOC ақпарат сұрады"),
      CASE_REVIEW_CLOSED:T("SOC закрыл проверку","SOC тексеруді жапты"),
      CASE_REVIEW_REOPENED:T("SOC возобновил проверку","SOC тексеруді қайта ашты")
    }[m.kind] ?? T("Обновление SOC","SOC жаңартуы"))),
    ...(d.generated_at ? [T("Сформирован","Қалыптастырылған уақыты")+" · "+when(d.generated_at)] : []),
    T("Черновик заявления","Өтініш жобасы"),T("Прошу проверить обстоятельства учебной операции с указанным номером. Моё описание разговора и сведения о потерях я добавлю самостоятельно.","Көрсетілген нөмірлі оқу операциясының мән-жайын тексеруді сұраймын. Әңгіме сипаттамасы мен шығын туралы мәліметтерді өзім қосамын."),
    T("Учебный документ. При подозрении на обман завершите разговор и свяжитесь с банком по номеру из приложения. Черновик остаётся у вас.","Оқу құжаты. Алаяқтыққа күмәндансаңыз, әңгімені аяқтап, қолданбадағы нөмір арқылы банкке хабарласыңыз. Жоба өзіңізде қалады.")];
  return lines;
}
