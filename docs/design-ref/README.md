# Design references · BCC, Kaspi, Freedom

Screenshots from the public Google Play listings (6 December 2026), saved only as design references for the client app. They are not used in the product.

| File | App | What we looked at |
|---|---|---|
| `00-overview-bcc-kaspi-freedom.jpg` | all three | Side-by-side overview of the store screens |
| `bcc-1-home-cards.jpg` | bcc.kz (`kz.bcc.starbanking`) | Home: name, balance list grouped by product, quick actions, 5-tab bar |
| `bcc-2-payments-transfers.jpg` | bcc.kz | Payments grid, segmented "All / My payments", big tiles |
| `bcc-3-fx-invest.jpg` | bcc.kz | Rows with icon + title + one-line hint |
| `kaspi-1-transfer-mybank.jpg` | Kaspi.kz (`kz.kaspi.mobile`) | Transfer: one amount field, chips, one primary button; "My bank" product rows |
| `kaspi-2-payments-promo.jpg` | Kaspi.kz | Payments tiles, search on top |
| `freedom-1-home-cards.jpg` | Freedom SuperApp (`ffinbank.MyFreedom`) | Card list rows: name, masked number, amount right-aligned |
| `freedom-2-loyalty-services.jpg` | Freedom SuperApp | List rows with info icons, 5-tab bar |

## What we took, what we kept

Same in all three: a white card on a light grey background, the amount large and right-aligned, one primary green or blue button per screen, five bottom tabs, list rows with an icon, a title and one short hint. Saq Bol already uses this language (bcc.kz green, Onest/Roboto Flex, flat cards), so we kept it and fixed the details.

| Area | References | Saq Bol before | Saq Bol after |
|---|---|---|---|
| Touch targets | ≥ 48 dp everywhere | language switch 40 px, "All" link 27×40, selects 32–45 px, segments 44 px | every client control ≥ 48 px, checked by `tests/browser/client-experience.spec.mjs` in kk and ru |
| Small print | 14 sp and up | 12.8 px captions in places | nothing under 14 px on client screens |
| Held transfer on home | one status row | two rows both saying "Перевод на проверке" | one action row "Перевод на паузе · Почему? Посмотрите и решите" |
| Quick actions | 4 actions, the most frequent | Telegram as a home action | "Проверить" (message check) instead; Telegram stays in Safety and Profile |
| Pause screen | reason first | reasons below the timer, raw UUID, "Стенд не передал статус" | "Почему пауза?" right under the amount, one calm line, one bank tip; operation number labelled |
| Transfer steps | short labels | Kazakh labels cut ("Деректе…") | number above label, nothing cut |
| Tone | polite "вы" / "сіз" | mix of "ты" and "вы" | polite forms in kk and ru on client screens |
