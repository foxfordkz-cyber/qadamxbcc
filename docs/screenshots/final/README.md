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

## Recordings

- `share-check-ru.mp4`: text shared to Saq Bol opens the message check with the verdict and marked phrases; then a shared screenshot is read on the device and checked.
- `mule-self-report-ru.mp4`: "Someone asked me to receive or forward money": four questions, one-tap freeze of the chosen credit, dated confirmation code.

Both videos come from the browser build at 390 px: the share is injected with the same `qadam-share` event the native plugin feeds. **They are not a recording from the Honor.** The share sheet itself (WhatsApp/Telegram → "Saq Bol · Проверить на обман") must be recorded on the phone after building the APK:

```powershell
cd android-app; npm run sync; cd android; .\gradlew.bat assembleDebug
adb install -r app\build\outputs\apk\debug\app-debug.apk
adb shell screenrecord --time-limit 30 /sdcard/share.mp4   # share a WhatsApp message, then a Telegram one
adb pull /sdcard/share.mp4 ..\..\docs\screenshots\final\honor-share-whatsapp-telegram.mp4
```
