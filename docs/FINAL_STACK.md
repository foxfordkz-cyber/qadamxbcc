# Финальный стек / Финалдық стек

**ҚАЗ.** Финалда барлық бөлік бір Railway стегіне қарайды: сайт, APK, SOC, жюри стенді және Telegram-бот. Render-дегі `saq-bol-api` тоқтатылған, `saq-bol-mobile` ботсыз қосалқы ретінде қалды.

**РУС.** На финале все части смотрят на один стек Railway: сайт, APK, SOC, стенд жюри и Telegram-бот. На Render `saq-bol-api` на паузе, `saq-bol-mobile` оставлен запасным без бота.

Проверено 9 декабря 2026 запросами к живым адресам (время ответа в скобках).

## Кто куда смотрит

| Часть | Адрес | Куда ходит | Где это задано | Проверка 9.12 |
|---|---|---|---|---|
| Сайт (Cloudflare Worker `saq-bol-bcc`) | https://saq-bol-bcc.zerdeliportald.workers.dev | API `saq-bol-production.up.railway.app` | `frontend/wrangler.jsonc` → `BCC_API_URL` | `/` 200 (0,6 с) |
| Ссылки сайта на кошелёк и SOC | `/download/android`, `/mobile` | `saq-bol-wallet-production.up.railway.app/wallet/` и `/soc/` | `frontend/src/lib/connected-wallet.json` | — |
| Основной API (Railway `saq-bol`) | https://saq-bol-production.up.railway.app | PostgreSQL `saq-bol-db`, Redis DB 0 | Railway Variables | `/health` 200 (1,0 с) |
| Кошелёк, SOC и Telegram-бот (Railway `saq-bol-wallet`) | https://saq-bol-wallet-production.up.railway.app | БД `saq_bol_wallet` на `saq-bol-db`, Redis DB 3; бот `@bekzat_bcc_shield_test_bot` опрашивается здесь (`start-persistent.sh all`) | Railway Variables | `/ready` 200, `guardian: ready` (0,7 с) |
| Стенд жюри (Railway `qadamxbcc`) | https://saq-bol-jury.up.railway.app | Свои комнаты в памяти процесса, близкий смоделирован | Railway Variables | `/health` 200, `synthetic-jury` (0,9 с) |
| APK build 32 | `/download/android` на сайте | `https://saq-bol-wallet-production.up.railway.app` | `frontend/public/downloads/current.json` → `api_origin`; при сборке `QADAM_API_ORIGIN` | `current.json`: `versionCode` 32 |

## Что важно помнить

- **Пуш в `main` передеплоит** `saq-bol`, `qadamxbcc` и `saq-bol-wallet` на Railway. После 00:00 9 декабря в `main` только исправления.
- **Сайт сам не обновляется.** Выкладка: в `frontend/` выполнить `npm run build:cloudflare`, `npm run test:cloudflare`, `npm run deploy:cloudflare`. Секреты Worker `BCC_DEMO_UPSTREAM_API_KEY` и `BCC_DEMO_UPSTREAM_SOC_KEY` должны совпадать с `BCC_API_KEY` и `BCC_SOC_API_KEY` у Railway `saq-bol`, иначе API сайта отвечает 401.
- **Один бот — один опрашивающий процесс.** Если включить Render `saq-bol-api`, бот получит `TelegramConflictError`. Render не включать.
- **Лимит пробного тарифа Railway — 5 сервисов**, все 5 заняты. Отдельную среду для нагрузочного теста без смены тарифа не создать.
- **Секреты** (хэши демо-паролей, ключ подписи, токен бота) вводит владелец в Railway Variables. В репозитории и чате их нет.
- **Четыре глаза в SOC.** Раздел «Решения» (`/wallet/`, вход сотрудника) показывает очередь предложений в стоп-лист, историю решений и проверку журнала. Подтвердить своё предложение нельзя: шлюз сам ставит имя сотрудника из сессии, ядро отвечает `self_approval_refused`. Второй сотрудник входит как `officer2_demo`. Для него владелец задаёт в Railway `saq-bol-wallet` переменную `BCC_MOBILE_OFFICER2_HASH`: хэш отдельного пароля из `python -m scripts.mobile_accounts` и `app.mobile_gateway.passwords.encode`. Без неё раздел работает, но предложения ждут второго сотрудника бесконечно.
- **Получателя из демо-цепочки Honor в стоп-лист не вносить.** Иначе на сцене перевод будет заблокирован, а не поставлен на паузу. Для показа четырёх глаз предлагайте любой другой синтетический счёт из графа.

## Проверка за час до выхода

```bash
for u in https://saq-bol-production.up.railway.app/health \
         https://saq-bol-wallet-production.up.railway.app/ready \
         https://saq-bol-jury.up.railway.app/health \
         https://saq-bol-bcc.zerdeliportald.workers.dev/ ; do
  curl -s -o /dev/null -w "%{http_code} %{time_total}s  $u\n" --max-time 30 "$u"
done
```

Ожидаем четыре ответа `200`, а у кошелька `"guardian":"ready"`. Дальше — хронология из [DEMO_FALLBACK.md](DEMO_FALLBACK.md).
