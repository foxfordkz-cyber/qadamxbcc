# UI/UX audit before the final (9 Dec 2026)

Checked on production builds at 390×844 and 1440×900 in kk and ru: `/`, `/mobile`, `/soc`, `/pitch`, `/download/android/`, and the Android/web wallet sign-in (`android-app/www`). `/mobile` is fixed in this branch (see `docs/screenshots/mobile-first-screen/`). Everything below is still open.

## P0: the jury will notice in the first minute

1. ~~**The main feature is hidden.**~~ **Done.** The transfer screen now has three "Дайын сценарий / Готовый сценарий" chips (friend, call "from the bank", drop account). One tap fills the form and opens the confirmation, so the pause is two taps from the transfer screen.
2. ~~**The client form shows a raw UUID field.**~~ **Done.** On `/mobile` the sender UUID shows only with `?debug=1` (or when the configuration left it empty).
3. **Correction: the Next.js `/soc` page is not what the jury sees.** In production `/soc` redirects to the Railway wallet's SOC (`android-app/www`, `walletEntry("soc")`). The empty dashboard and the green jury button I first reported exist only on localhost. The real SOC is in better shape: its chips already scroll on phones and it has no competing jury button. Still open there: its numbers depend on what the jury room has sent, so check it is not empty before going on stage.
4. ~~**Real SOC layout bugs.**~~ **Done.**
   - At 1440 the magnifier illustration covered "2 клиента".
   - At 1080–1279 px (common laptops) the feed table's arrow column spilled past the screen and the page scrolled sideways.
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

11. **The localhost-only Next.js SOC at 390 px** (low priority; the jury doesn't see it):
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
| Frontend (site) | ~~P0-1, P0-2, P0-4~~ done in this branch |
| Before the show | P0-3: open the real SOC after a jury-room run and check it is not empty |
| Android/wallet | P0-5 sign-in (cherry-pick from `client-safety-suite`), decide `design/inner-pages` |
| Copy owner | P1-7 one word per concept, P1-9 cut the disclaimers |
| Lead | P1-8 the jury path map, branch clean-up |

## Skills audit (make-interfaces-feel-better, Vercel Web Interface Guidelines), 9 Dec 2026

Checked in code (`frontend/src`, `android-app/www`) and in the browser at 390 px with touch emulation on `/mobile` (home and transfer), `/`, `/download/android/` and the wallet sign-in.

Already fine:
- No `transition: all`.
- Font smoothing is on.
- `:focus-visible` rules exist (32).
- Reduced-motion handling exists in 17 stylesheets.
- Tabular numbers are used on amounts (115 places).
- The viewport allows zoom.
- No contrast failures on the wallet sign-in.

Fixed in this branch:

| Severity | Where | Before | After |
|---|---|---|---|
| HIGH | Every page, unselected ҚАЗ/РУС | `--muted` on `--surface-3`, 4.37:1 (fails AA) | `--ink-3`, about 6.4:1 (`globals.css`, `landing.css`) |
| MEDIUM | `/mobile` header: Aa 36 px, language 34 px, "Кіру" 38 px | under the 44 px touch minimum | invisible hit-area extension on touch screens, same look |
| MEDIUM | `/mobile` transfer: Phone/Card/IBAN 32 px, amount pills 34 px | small tap targets | 36 px and 40 px, plus the extension on touch screens |
| MEDIUM | Amount field "₸" | 2.57:1 | `--muted` |
| LOW | All headings and paragraphs | one-word last lines | `text-wrap: balance` on h1–h3, `pretty` on paragraphs |

Still open:
- The phone tab labels are 10 px; Halyk uses about 11 px. Going larger needs shorter kk labels.
- The wallet sign-in checkbox is 21 px; its label is the tap target, so it is acceptable.
- Two placeholders don't follow the "example…" pattern.

Bank comparison: `docs/BANK_DESIGN_COMPARISON.md`.
