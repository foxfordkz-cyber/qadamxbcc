# UI/UX audit before the final (9 Dec 2026)

Checked on production builds at 390×844 and 1440×900 in kk and ru: `/`, `/mobile`, `/soc`, `/pitch`, `/download/android/`, and the Android/web wallet sign-in (`android-app/www`). `/mobile` is fixed in this branch (see `docs/screenshots/mobile-first-screen/`). Everything below is still open.

## P0: the jury will notice in the first minute

1. **The main feature is hidden.** The pause (15 minutes plus questions) is why we exist, but on `/mobile` you reach it only by opening "Көрсетуге арналған белгілер / Сигналы для показа", switching on three toggles (call, deposit, new device) and typing a new recipient. Nobody on the jury will find it alone. Fix: add three scenario chips on the transfer screen ("Кәдімгі / Обычный", "Қоңырау кезінде / Во время звонка", "Дроп / Дроп") that fill the form, the same as the presets on the full layout. Owner: frontend.
2. **The client form shows a raw UUID field:** "Жіберуші шоты (UUID)" with `00000000-0000-4000-8000-…` inside the client's transfer screen. It's a developer field in a banking UI. Hide it behind `?debug=1`, or drop it from the phone layout. Owner: frontend.
3. **The SOC opens empty.** At 1440 every KPI reads "—" or "0 ₸" and the feed says "Аударымдар жоқ" until someone presses "Тікелей ағын". The first impression is a dead dashboard. Seed 20–30 sample transfers on first open, or start the stream automatically in demo mode. Owner: frontend + backend.
4. **SOC repeats the /mobile mistake.** A full-width green "Қазылар кабинеті" sits above the page, and on desktop it is the same colour and size as the real primary action "Тікелей ағын". Use the same thin strip as `/mobile`. Owner: frontend (reuse `.demo-strip`).
5. **Wallet sign-in (`android-app/www`).**
   - At 1440 the left half of the card is about 250 px of empty space.
   - Three equal-weight grey buttons ("Веб-клиент", "Офлайн шолу", "Қазылар кабинеті") mean nothing to a juror.
   - The language control is a lone "РУС" button, not the ҚАЗ/РУС switch AGENTS.md requires.
   - `feature/client-safety-suite` already has "Try the demo" as the main action; it never reached main.

   Owner: Android/wallet.

## P1: it looks like five products, not one

6. **Two design systems.** The Next.js site (Onest/Roboto Flex, light, rounded cards) and the wallet (`android-app/www`: 12 stylesheets, about 9 000 lines, `theme.css` alone 3 466) look like different companies. Inside one file you can see the history in override layers ("2026 refresh", "bcc.kz layer 26 November", now "9 December"). Freeze the tokens (colour, radius, type) and don't add another layer before the final.
7. **Names drift.**
   - Brand: "Saq Bol" on the site, "Saq Bol × BCC" in the wallet, "BCC Shield" in AGENTS.md and SPEC.md.
   - Trusted person: "Сенімді адамдар", "Доверенный круг", "Жақын адам", "Близкие".
   - Mode: "Оқу режимі / Учебный режим" next to "Сынақ шоты / Тестовый счёт".
   - Card: "Saq Bol" on the card image, "#картакарта" in the source row.

   Pick one word per concept and grep-replace. Owner: whoever owns copy.
8. **Too many doors.** `/`, `/mobile`, `/soc`, `/pitch`, `/download`, `/connect`, the Railway wallet, the jury room and the team wallet, each with its own header. The landing's "Кіру" goes to a different place from the wallet's "Кіру". Write one map ("the jury starts here → then here") and make every header point there.
9. **Disclaimers read like a legal document.** Example: "Скорердің p95 уақыты. Соңғы 500-ге дейінгі өлшенген бағалау. HTTP пен SQL уақыты есептелмейді; банк жүктемесіндегі SLO емес." Keep one honest footnote per screen; move the rest into a tooltip or the README.
10. **The landing is 13 256 px tall on a phone** (about 16 screens; 8 539 px on desktop). The hero's right half is a grey box with the same card image as `/mobile`, `/pitch` and `/download`. The card is our only visual idea. The hero should show the real product moment: the pause screen with its 15:00 timer.

## P2: polish

11. **SOC at 390 px:**
    - The filter chips wrap to four rows.
    - The table's "Сома" column is clipped at the right edge.
    - The page is 4 161 px tall.

    Make the chips scroll horizontally and the table a card list on phones.
12. **Scroll-reveal on the landing.** Sections are invisible until they scroll into view. On a slow projector or with a fast scroll the jury sees black gaps. Reveal earlier (`rootMargin`), or skip the animation when `prefers-reduced-motion` is set.
13. **The download page is our best page.** Clear hero, QR, three steps. Use it as the reference for the others.

## Branches

- **`feature/client-safety-suite`** (6 commits, 8 Dec): not merged. It conflicts with main in `android-app/www/connected.mjs`, `rules.mjs` and `capture-client-screens.mjs`, because family rules and my-rules already landed through other PRs. Decide: cherry-pick only "Try the demo as the main sign-in action" and the WebView 83 fix, close the rest.
- **`design/inner-pages`** (Bekzat, 3 commits, 9 Dec): not merged. It merges cleanly (`android-app/www/inner.css`, +271 lines, and one line in `index.html`). Review the screenshots, then merge it or close it. Don't leave it hanging on the final day.
- **`claude/final-stack-dec09`**: one docs commit (`docs/FINAL_STACK.md`). Merge or close.
- **`claude/pensive-hopper-z470ca`** (23 Nov "silver" redesign): superseded; close it.
- About 40 other branches from 13–26 Nov are 14–213 commits behind main. Archive them so nobody demos from a stale branch.

## Suggested split

| Who | Takes |
|---|---|
| Frontend (site) | P0-1 scenario chips, P0-2 UUID field, P0-4 SOC strip, P2-11 SOC on phones |
| Backend + frontend | P0-3 seeded SOC on first open |
| Android/wallet | P0-5 sign-in (cherry-pick from `client-safety-suite`), decide `design/inner-pages` |
| Copy owner | P1-7 one word per concept, P1-9 cut the disclaimers |
| Lead | P1-8 the jury path map, branch clean-up |
