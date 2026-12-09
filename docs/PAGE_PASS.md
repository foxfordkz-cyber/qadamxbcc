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
| `/pitch/web` | The presenter bar (slide counter, 5:00 clock) floated over cards and phones for every visitor; test count still 829 / 214 / 55 | The bar appears with `?present=1` or once the arrow keys drive the slides; tests 1 144 backend, 239 frontend, 81 Android (also on the `/pitch` test slide) |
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

## Still open (not done in this pass)

- **Wallet sign-in at 1440 px:** the left column under the title is empty. It needs a picture or a short "what you can try" list.
- **`/pitch/console` on a phone:** "Saq Bol" and "01 / 08" wrap. It's a presenter tool and is used on a laptop.
- **`/soc` on localhost:** this is the Next.js officer page. In production `/soc` redirects to the Railway SOC, which was fixed in an earlier pass.
- **Circle and check error text:** "Интеграция временно недоступна" appears when the site has no integration key; on the deployed site the circle loads. The text is now inside a designed state, but the cause is in the deployment environment.
