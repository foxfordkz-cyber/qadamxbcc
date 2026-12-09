# Финальный стек · Соңғы стек

Какой backend использует каждая часть Saq Bol. К финалу все строки должны вести в один стек Railway. Состояние на 9 декабря 2026, до заморозки main в 20:00.

| Часть | Где задан адрес | На main сейчас | В ветке `feat/railway-final` | Готово для финала |
|---|---|---|---|---|
| Сайт → core API | `frontend/wrangler.jsonc`, `BCC_API_URL` | `saq-bol-api.onrender.com` | `saq-bol-production.up.railway.app` | Нет: ветка не влита, Cloudflare не передеплоен |
| Кошелёк и SOC с сайта | `frontend/src/lib/connected-wallet.json` | `saq-bol-mobile.onrender.com` | `saq-bol-wallet-production.up.railway.app` | Нет: сервису кошелька на Railway нужны секреты |
| Стенд жюри | `connected-wallet.json`, `juryUrl` | `saq-bol-jury.up.railway.app` | то же | Да, по адресу; живой ответ отсюда не проверен (прокси) |
| Telegram-воркер | режим `all` в контейнере кошелька (#62, влит в `feat/railway-final`) | Render | внутри `saq-bol-wallet` | Нет: включится вместе с кошельком; токен бота читает ровно один воркер, Render-воркер остановить в тот же момент |
| Android APK | `api_origin` в `frontend/public/downloads/current.json` | build 26 → `saq-bol-mobile-staging.onrender.com` | — | Нет: #68 (build 30) тоже указывает на Render; финальный APK нужен с доменом Railway |

## Порядок включения

1. Railway Variables сервиса `saq-bol-wallet`: три хэша паролей, signing key, `BCC_BOOTSTRAP_DEMO=true`. Секреты только в Railway.
2. Деплой `saq-bol-wallet`; `/health` и `/ready` отвечают `ok`.
3. Остановить Telegram-воркер на Render, затем убедиться, что воркер в кошельке Railway взял блокировку.
4. Влить `feat/railway-final` в main и передеплоить Cloudflare: сайт, кошелёк и SOC переходят на Railway.
5. Собрать APK с `api_origin` Railway и опубликовать его вместо build 26/30.
6. Дважды прогнать цепочку на Honor: 900 000 ₸ во время звонка → пауза → уведомление близкому в Telegram → «есть подозрение» → одно дело SOC → решение → клиент отменяет, баланс не изменился.

Render остаётся запасным до финала.

## Заморозка main, 9 декабря, 20:00

- После 20:00 в main только исправления падающих проверок.
- GitHub Actions сейчас не запускаются: «recent account payments have failed or your spending limit needs to be increased». Пока владелец аккаунта не поднимет лимит в Billing & plans, проверка возможна только локально через `./verify.sh`, а бейджи в README красные.
