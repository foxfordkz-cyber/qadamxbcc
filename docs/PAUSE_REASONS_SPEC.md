# Pause screen: reasons in ҚАЗ/РУС and the «Aa» control

Goal: an older client who has never seen the app can say **why the transfer is paused** and **find «Aa»** within five seconds of the pause sheet opening. Screens: the pause sheet on `/mobile` (`cooling-modal.tsx`); the same texts drive the Android client through `i18n.tsx`.

## What the client sees, top to bottom (phone, 390–412 px)

1. Sheet toolbar: Saq Bol · **framed «Аа» button (44 px)** · ҚАЗ/РУС · ✕. On desktop the button also says «Увеличить текст / Мәтінді үлкейту».
2. Steps 1 Пауза · 2 Вопросы · 3 Проверка.
3. The frozen card, the amount, the recipient and the 15:00 timer.
4. Title: «Не спешите. Защитите свои деньги.» / «Асықпаңыз. Қаражатыңызды қорғаңыз.»
5. **«Почему пауза» / «Неге кідіріс»**: one bold one-line headline per reason (19 px), with the explaining sentence under it (14 px). This block used to come after the long description and sat at the very bottom of the first screen; it now comes straight after the title.
6. Description, advice and the «Начать проверку» button, unchanged.

«Аа» enlarges the transfer block, the step content and the buttons by 25 %. It is one setting: the copy in the page header and the copy in the pause sheet always show the same state, and the choice is kept on the device (`saqbol.a11y.large`).

## Final texts

| Reason (server code) | Headline РУС | Headline ҚАЗ | Explanation РУС | Explanation ҚАЗ |
|---|---|---|---|---|
| Call + from deposit (`ACTIVE_CALL` + `DEPOSIT_WITHDRAWAL`) | Перевод с депозита во время звонка | Қоңырау кезінде депозиттен аударым | Вы переводите деньги с депозита во время звонка. Просьба перевести их на «безопасный счёт» может быть признаком обмана. Завершите звонок и самостоятельно свяжитесь с банком. | Қоңырау кезінде депозиттен ақша аударылуда. «Қауіпсіз шот» туралы өтініш алаяқтық белгісі болуы мүмкін. Қоңырауды аяқтап, банкке өзіңіз хабарласыңыз. |
| Details pasted during a call (`PASTED_DURING_CALL`) | Реквизиты вставлены во время звонка | Реквизиттер қоңырау кезінде қойылды | Реквизиты вставлены во время звонка. Независимо проверьте данные, которые передал звонящий. | Реквизиттер қоңырау кезінде қойылды. Қоңырау шалушы берген деректерді тәуелсіз тексеріңіз. |
| New device (`NEW_DEVICE`) | Новое устройство | Жаңа құрылғы | Обнаружено новое устройство. Убедитесь, что вы сами начали перевод и контролируете устройство. | Жаңа құрылғы анықталды. Аударымды өзіңіз бастап, құрылғыны өзіңіз басқарып отырғаныңызды тексеріңіз. |
| Call only (`ACTIVE_CALL`) | Во время перевода идёт звонок | Аударым кезінде қоңырау жүріп жатыр | Во время перевода активен звонок. Не поддавайтесь давлению: завершите звонок и проверьте получателя. | Аударым кезінде қоңырау белсенді. Қысымға көнбеңіз: алдымен қоңырауды аяқтап, алушыны тексеріңіз. |
| Earlier transfer still held (`ACTIVE_HOLD_RETRY`) | Прошлый перевод ещё на проверке | Алдыңғы аударым әлі тексерілуде | Предыдущий перевод ещё проверяется. Повторная отправка или смена реквизитов не отменяет действующую паузу. Если вас торопят, прервите разговор. | Алдыңғы аударым әлі тексерілуде. Қайта жіберу немесе реквизиттерді өзгерту қолданыстағы кідірісті жоймайды. Біреу асықтырса, әңгімені тоқтатыңыз. |
| Money asked right after a call (`POST_CALL_PAYMENT_REQUEST`) | Деньги просят сразу после звонка | Қоңыраудан кейін бірден ақша сұралды | Звонок закончился. Перед переводом перезвоните тому, кто просил деньги, по номеру, который знали раньше. | Қоңырау аяқталса да, аударуға асықпаңыз. Ақша сұраған адамға өзіңіз білетін нөмірмен қайта қоңырау шалыңыз. |
| Night, new payee, ×3 amount (`NEW_PAYEE_NIGHT_SPIKE`) | Ночью, новому получателю, крупная сумма | Түнде, жаңа алушыға, үлкен сома | Это первый перевод получателю. Сейчас ночь, а сумма как минимум втрое выше вашей обычной. Перепроверьте сумму и получателя. | Осы алушыға алғаш рет түнде әдеттегіден кемінде үш есе көп сома аударып жатырсыз. Соманы және алушыны қайта тексеріңіз. |
| Anything else | Есть признаки риска | Тәуекел белгілері бар | Обнаружены сигналы риска. Изучите объяснения и проверьте получателя. | Тәуекел белгілері анықталды. Төмендегі түсіндірмелерді қарап, алушыны тексеріңіз. |

Rules for the headlines: at most six words, name the situation the client is in (not the rule), no scores, no "AI", no blame. The full sentence stays for anyone who reads on.

## For the presenter (≈15 seconds)

**РУС:** «Это экран паузы. Наверху крупно — почему: "Перевод с депозита во время звонка". Пожилому клиенту не нужно читать абзац — одна строка, на казахском или русском. Мелко? Кнопка "Аа" прямо здесь, в шапке, — и весь экран становится крупнее.»

**ҚАЗ:** «Бұл — кідіріс экраны. Жоғарыда ірі әріппен себебі: "Қоңырау кезінде депозиттен аударым". Қарт клиентке абзац оқудың қажеті жоқ — бір жол, қазақша не орысша. Ұсақ па? "Аа" батырмасы осында, жоғарыда — бүкіл экран ірілейді.»

## Self-check (automated)

`frontend/e2e/bank-call-scenario.spec.ts`, kk and ru, Pixel 7 viewport:

- the first reason's headline has the exact text above and is on the first screen;
- «Аа» is in the pause sheet's toolbar, at least 44 px high, toggles `aria-pressed`, and the header copy follows;
- screenshots `kk|ru-3-paused.png` (normal) and `kk|ru-4-paused-large.png` (large text).

Not checked: a person who has never seen the app, with a stopwatch. That is the one-minute hallway test to run before the final: open the pause screen, hand over the phone, ask «почему перевод остановлен?» and «как сделать крупнее?».

Screenshots: `docs/screenshots/final/pause-reasons/`.
