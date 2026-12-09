# Kaspi, Halyk, BCC: what their sites do that we don't (9 Dec 2026)

Public home pages captured at 390×844 and 1440×900 (ru locale) on 9 Dec 2026. Their screenshots are not committed because they're the banks' material. The comparison covers public web pages, not their mobile apps.

## What they do

| | Kaspi.kz | Halyk | BCC (centercredit) |
|---|---|---|---|
| Palette | White, black text, one red (#F14635); no gradients | One green (#238E7A), mint button, photos | Green #00AB75 / dark #00553A, photos, 3D icons |
| Hero | Huge wordmark and a phone showing the real app | Photo of a real person, one offer, one button | Photo carousel, one offer, one button |
| Product blocks | One-line benefit with a concrete number ("1 минутта", "0%", "1 000 ₸"), icon tile, small link | Icon grid of services, then calculators | 3D-icon category row, then calculators |
| Proof | Numbers in every card; QR "scan to open the app" | Live currency rates; deposit/credit calculators with sliders | Calculators, rates, official number 505 in the header |
| Phone header | Not responsive on the public site (desktop layout cropped) | Logo · accessibility (glasses) · Қаз ▾ · "Кіру" as text; bottom tab bar | Logo · search · accessibility (glasses) · Қаз; "Кіру →" as text |
| Language | "Қаз / Рус", small | "Қаз ▾" dropdown | "Қаз", text |

## Where we already match
- One header row with a compact language switch, a large-text control (our "Aa", their glasses icon) and a quiet "Кіру". Done on `/mobile` in this branch.
- A bottom tab bar on the phone, like Halyk's.
- The 505 call-back advice on the pause screen, like BCC's header number.
- BCC's own green. Our `--emerald` (#00875C) is a darker shade of BCC's #00AB75, because white text on #00AB75 is only about 2.9:1 and fails AA.
- The SOC's 3D shield and magnifier sit close to BCC's 3D icon set.

## What to borrow before the final (cheap first)
1. **Kaspi's numeric claims.** *Done 9 Dec, see DECISIONS.md and `docs/screenshots/bank-borrow/`.* Every feature card leads with one number and one short sentence: "15 минут — ақша шотта қалады", "2 тап — сценарийден кідіріске дейін", "505 — банкке өзіңіз қоңырау шалыңыз". Our landing has paragraphs where Kaspi has a number. Copy only, no layout change.
2. **Kaspi's real-app hero.** *Done 9 Dec, see DECISIONS.md and `docs/screenshots/bank-borrow/`.* Kaspi shows the app inside a phone. Our landing hero shows a card in a grey box. Put the pause screen (15:00 timer) inside a phone there. The `/mobile` desktop frame from this branch can be screenshotted for it.
3. **Halyk's interactive proof.** *Done 9 Dec, see DECISIONS.md and `docs/screenshots/bank-borrow/`.* Halyk and BCC let you move a slider and watch the result. Our equivalent is the "Дайын сценарий" buttons; link the landing's main button straight to them (`/mobile`, transfer screen).
4. **One photo or 3D object instead of the card everywhere.** *Done 9 Dec, see DECISIONS.md and `docs/screenshots/shield-3d/`.* All three banks use people or 3D objects; we reuse one card image on four pages. A single 3D shield, which the SOC already has, would tie the site to the SOC.
5. **Don't copy the noise.** Carousels with 12 dots, cookie banners covering the button, long footers: our lean pages are an advantage for a 5-minute jury.
