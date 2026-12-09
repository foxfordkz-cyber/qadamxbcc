# Every page, checked (9 Dec 2026)

The landing was fine; most other pages were not. This pass opened every route of the site and of the Railway wallet at 390 and 1440 px, in kk and ru. The site ran as a production build, with the backend running on SQLite and seeded demo data. Each page was fixed or noted below. Screenshots: `docs/screenshots/page-pass/before/` and `after/`.

## Fixed in this pass

| Page | What was wrong | Now |
|---|---|---|
| `/connect` (shown after "Вход для жюри" while Railway wakes up) | Unstyled: black text in the top-left corner, links that didn't look like links | Centred card with the brand, the 3D shield, a moving progress bar, a main button "Open the stand directly", the simulator as second button; same card for "not answering" and "unknown stand" |
| 404 | Next.js default, English only ("This page could not be found.") | Branded kk/ru page with "На главную" and "Попробовать сценарий" |
| `/mobile` → Близкие | A lone "Обновить" button, a raw bot handle, a red error as the only content | Intro "Близкие рядом" with one sentence on what the circle does; "Доверенные · n / 3" with a refresh icon; a calm retry card; the bot as a Telegram chip |
| `/mobile` → Проверка | "Вопросы Guardian · Интеграция временно недоступна" wrapped around a button | "Вопросы для самопроверки"; a failure is one tidy row with a text "Обновить" |
| `/mobile?screen=returns` | Opened an error in demo mode | Opens only where the home screen offers returns (live test accounts) |
| `/pitch/web` | The presenter bar (slide counter, 5:00 clock) floated over cards and phones for every visitor; test count still 829 / 214 / 55 | The bar appears with `?present=1` or once the arrow keys drive the slides; tests 1 162 backend, 239 frontend, 81 Android (also on the `/pitch` test slide) |
| `/pitch` on an upright phone | The 16:9 deck shrank to a strip between black bars | A note: turn the phone or open the web version (link to `/pitch/web`) |
| `/download/android` | Four blank white circles in the phone mock-up | The wallet's four actions with icons and labels |
| Railway root `/` (`release.html`) | Old name "Qadam Shield", system font, ru and kk printed together | Brand hero with the 3D shield, ҚАЗ/РУС switcher (`qadam.language`), three number cards, the same links and the APK placeholder |
| `counterparty.html` | Stretched across the full desktop width | Centred card, 560 px wide, pill language button |

## Checked, fine as is

- `/`: the landing, from the earlier passes.
- `/mobile` home and transfer: the card, the balance and the scenario chips.
- The wallet's offline view, and its sign-in on a phone.
- The `/pitch` deck on a projector.
- `/pitch/web` sections; earlier "54 / 60" readings were count-up animations caught mid-way, and the source says 57 / 60 everywhere.

## Fixed in the follow-up (the three open items)

| Page | What was wrong | Now |
|---|---|---|
| Wallet sign-in at 1440 px | The left column under the title was empty, with the "other ways" buttons stuck under a gap | Left: title, then a green panel with the 3D shield and three points (pause before a risky transfer, return a mistaken one, check calls and messages). Right: the form. Underneath, "Другие способы" and the three buttons in one row. The phone layout is unchanged |
| `/pitch/console` on a phone | The tabs wrapped onto two ragged rows; "Saq / Bol" and "01 / 08" broke across lines; "ҚАЗ / РУС" wrapped in the slide footer; on slide 7 the Saq Bol column was hidden off-screen with nothing showing the table scrolls | Tabs are an even 2×2 segmented control; brand and counter stay on one line and the eyebrow is cut with "…"; the footer hint is hidden on a phone; the table keeps the feature column pinned, with a shadow at the scroll edge |
| `/mobile` → Близкие when the site has no circle integration | "Тізім қазір жүктелмеді · Интеграция временно недоступна" with a retry button, which could never help | The site's answer (404 `unavailable`) now shows a calm card: "На этом сайте доверенный круг не подключён. Добавить близкого можно в приложении Saq Bol…", with no count row and no retry. A real outage (503, network) keeps the amber card with "Обновить" |

The circle on the site needs, in the frontend's environment, either `BCC_CIRCLE_WEB_LOGIN=true` (sign-in by code) or `BCC_INTEGRATIONS_SIGNING_KEY` (at least 32 characters, same as the backend) with `BCC_INTEGRATIONS_TELEGRAM_MODE=fake`. Without them the new card is what visitors see.

Screenshots: `after/wallet-signin-*`, `after/pitch-console-390-*`, `after/mobile-circle-not-connected-*` (before: `before/wallet-signin-*`, `before/pitch-console-390-*`).

## Still open

- **`/soc` on localhost:** this is the Next.js officer page. In production `/soc` redirects to the Railway SOC, which was fixed in an earlier pass.
