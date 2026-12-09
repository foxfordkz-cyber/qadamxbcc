# Site and web wallet · layout pass before the final (9 Dec)

Every public page × 375×812 and 1320×900 × ҚАЗ and РУС, full-page.
File name: `<page>-<width>-<lang>.jpg`.

| Page | URL |
|---|---|
| `home` | `/` |
| `pitch` | `/pitch` (`?lang=ru` for Russian) |
| `mobile`, `mobile-tour` | `/mobile`, `/mobile?tour=1` |
| `soc` | `/soc` |
| `download-android` | `/download/android` |
| `wallet-signin`, `wallet-soc` | Railway `saq-bol-wallet` `/wallet/`, `/soc/` (sign-in screens; the signed-in client screens are in `../before`, `../after`) |

`before/` is `main` at `b133a43`, `after/` is this branch. Before shots of `/pitch` in Russian are missing:
the first run stored the language in localStorage, but `/pitch` reads only `?lang=ru`, so those shots
came out in Kazakh and were dropped. `after/pitch-slides/` holds all 14 slides at 1320 px in both languages.

Regenerate (the script also reports horizontal scroll, elements outside the viewport, clipped text
and text below WCAG AA contrast into `report.json`):

```sh
cd frontend
npm run build && npx next start -p 3100 &
node scripts/qa-layout-audit.cjs ../docs/screenshots/final/site/after http://127.0.0.1:3100
```

Result on this branch: 0 findings on all 32 page × width × language combinations (before: 197).
