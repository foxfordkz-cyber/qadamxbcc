# Client app · before / after at 390 px

Browser build of the Android client (`android-app/www`, the same code serves the web wallet), mocked gateway, synthetic data. Regenerate:

```sh
cd android-app
npm run preview &                      # port 4173
node scripts/capture-client-screens.mjs ../docs/screenshots/final/after
node scripts/record-client-flows.mjs ../docs/screenshots/final
```

`before/` was captured from `main` at `da6ebec` with the same script.

| Screen | Before | After |
|---|---|---|
| Home | `before/01-home-{ru,kk}.png` | `after/01-home-{ru,kk}.png` |
| Transfer | `before/02-transfer-*.png` | `after/02-transfer-*.png` |
| Pause, "Почему пауза?" | `before/03-pause-*.png` | `after/03-pause-*.png` |
| History | `before/04-history-*.png` | `after/04-history-*.png` |
| Safety | `before/05-safety-*.png` | `after/05-safety-*.png` |
| Profile | `before/06-profile-*.png` | `after/06-profile-*.png` |
| Asked to receive money, step 1–3 (new) | — | `after/07…09-mule-*.png` |
| Message check opened from Share (new) | — | `after/10-share-check-*.png` |
| Sign-in: "Try the demo" first, password one tap away | `before/11-sign-in-demo-*.png` | `after/11-sign-in-demo-*.png` |
| Profile → Safety (family protection, duress PIN, my rules) | `before/12-profile-safety-*.png` | `after/12-profile-safety-*.png` |
| Family protection: limit and the trusted person | `before/13-family-protection-*.png` | `after/13-family-protection-*.png` |
| Transfer waiting for the trusted person · 24-hour countdown (new) | — | `after/14-family-waiting-*.png` |
| My rules and the credit lock (new) | — | `after/15-my-rules-*.png` |
| Duress PIN setup (new) | — | `after/16-duress-pin-*.png` |
| PIN at sign-in (new) | — | `after/17-pin-unlock-*.png` |
| History: "I'm safe now" after the normal PIN (new) | — | `after/18-im-safe-now-*.png` |
| Remote-control app found, transfer screen (new) | — | `after/19-remote-control-banner-*.png` |

`before/11–13` were captured from `main` at `748e0d5` (8 Dec 2026); the remote-control banner is shown with the plugin's answer stood in by the capture script, because a browser cannot see installed apps.

## Recordings

- `share-check-ru.mp4`: text shared to Saq Bol opens the message check with the verdict and marked phrases; then a shared screenshot is read on the device and checked.
- `mule-self-report-ru.mp4`: "Someone asked me to receive or forward money": four questions, one-tap freeze of the chosen credit, dated confirmation code.

Both videos come from the browser build at 390 px: the share is injected with the same `qadam-share` event the native plugin feeds. **They are not a recording from the Honor.** The share sheet itself (WhatsApp/Telegram → "Saq Bol · Проверить на обман") must be recorded on the phone after building the APK:

Run on the Windows machine with the phone on USB (USB debugging on). The script clones `main`, builds the debug APK, installs it, records the screen while you share a WhatsApp and a Telegram message to "Saq Bol · Проверить на обман", saves `honor-share-whatsapp-telegram.mp4` here and offers to push it:

```powershell
android-app\scripts\honor-share-record.cmd
```
