<p align="center">
  <img src="frontend/public/saq-bol-mark.svg" width="64" height="64" alt="">
</p>

<h1 align="center">Saq Bol</h1>

<p align="center"><a href="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/integrations.yml?query=branch%3Amain"><img src="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/integrations.yml/badge.svg?branch=main" alt="Integration verification"></a> <a href="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/cloudflare.yml?query=branch%3Amain"><img src="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/cloudflare.yml/badge.svg?branch=main" alt="Cloudflare frontend"></a> <a href="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/android-apk.yml?query=branch%3Amain"><img src="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/android-apk.yml/badge.svg?branch=main" alt="Android APK"></a> <a href="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/android-gateway.yml?query=branch%3Amain"><img src="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/android-gateway.yml/badge.svg?branch=main" alt="Android gateway E2E"></a> <a href="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/jury-wallet.yml?query=branch%3Amain"><img src="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/jury-wallet.yml/badge.svg?branch=main" alt="Jury wallet"></a> <a href="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/persistent-deployment.yml?query=branch%3Amain"><img src="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/persistent-deployment.yml/badge.svg?branch=main" alt="Persistent deployment"></a> <a href="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/pages.yml?query=branch%3Amain"><img src="https://github.com/foxfordkz-cyber/qadamxbcc/actions/workflows/pages.yml/badge.svg?branch=main" alt="GitHub Pages demo"></a></p>

<p align="center">
  <b>Алаяққа аударымды ақша шотта тұрғанда тоқтатамыз.</b><br>
  Останавливаем перевод мошеннику, пока деньги ещё на счёте.
</p>

<p align="center">
  <a href="https://saq-bol-bcc.zerdeliportald.workers.dev/pitch"><b>Питч · 5 мин</b></a> ·
  <a href="https://saq-bol-bcc.zerdeliportald.workers.dev/mobile?tour=1"><b>Демо · 2 мин</b></a> ·
  <a href="https://saq-bol-bcc.zerdeliportald.workers.dev/"><b>Сайт</b></a> ·
  <a href="https://saq-bol-jury.up.railway.app/"><b>Стенд жюри</b></a> ·
  <a href="https://saq-bol-bcc.zerdeliportald.workers.dev/download/android/"><b>Android 2.9</b></a>
</p>

<p align="center">
  <a href="https://saq-bol-bcc.zerdeliportald.workers.dev/pitch"><img src="docs/screenshots/readme/pitch-hero-kk.png" width="900" alt="Первый слайд питча Saq Bol на казахском: 3D-карта замерзает, перевод на паузе 15 минут"></a>
</p>

Антифрод для клиентов Банка ЦентрКредит, кейс ITU Hackathon 2026. Когда человек под диктовку «службы безопасности» переводит деньги, Saq Bol **держит перевод 15 минут на сервере**, объясняет причины на казахском и русском, **сверяет звонок с журналом банка**, зовёт **близкого человека в Telegram** и показывает сотруднику SOC **всю сеть дропов** за получателем.

На стенде учебные счета и виртуальные тенге. Реальные платежи не проводятся.

---

## Один перевод, пять экранов · Бір аударым, бес экран

<table>
  <tr>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-1-ru.png" width="150" alt="Перевод 450 000 ₸ новому получателю во время звонка"></td>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-2-ru.png" width="150" alt="Перевод на паузе 15 минут, четыре причины"></td>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-3-ru.png" width="150" alt="Банк вам сейчас не звонит"></td>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-4-ru.png" width="150" alt="Сын отвечает в Telegram: это мошенники"></td>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-5-ru.png" width="150" alt="450 000 ₸ остались на счёте, дело в SOC"></td>
  </tr>
  <tr>
    <td valign="top"><b>1. Звонок.</b> «Сотрудник банка» на линии, реквизиты вставлены из буфера, получатель новый.</td>
    <td valign="top"><b>2. Пауза 15 минут.</b> Деньги на счёте. Четыре причины простыми словами, отмена в один тап.</td>
    <td valign="top"><b>3. «Банк мне звонит?»</b> Журнал банка: исходящего звонка не было. Звонок на 505.</td>
    <td valign="top"><b>4. Близкий.</b> Сын получает сумму и признаки риска и отвечает «Это мошенники».</td>
    <td valign="top"><b>5. Деньги на месте.</b> Перевод отменён, дело с графом и справкой для полиции ушло в SOC.</td>
  </tr>
</table>

## Проверить за 5 минут · 5 минутта тексеру

1. **Автопилот, 1 минута.** Восемь настоящих шагов в отдельной комнате: перевод во время звонка, пауза, проверка звонка, близкий, дело SOC, решение сотрудника, отмена. У каждого шага время ответа сервера.
   ```sh
   JURY=https://saq-bol-jury.up.railway.app
   ROOM=$(curl -s -X POST $JURY/api/v1/demo/autopilot | jq -r .room)
   for s in 1 2 3 4 5 6 7 8; do
     curl -s -X POST "$JURY/api/v1/demo/autopilot/$ROOM/next?step=$s" \
       | jq -c ".steps[$((s-1))] | {key, latency_ms, caption_ru}"
   done
   ```
   Шаги и ответы описаны в [AUTOPILOT.md](docs/AUTOPILOT.md).
2. **Сотрудник SOC, 2 минуты.** [Стенд жюри](https://saq-bol-jury.up.railway.app/) → «Открыть с историей» → `admin_demo`. Откройте дело, граф получателя и справку для полиции.
3. **Клиент, 2 минуты.** Там же войдите как `client_demo`, переведите 450 000 ₸ новому получателю с отметкой звонка и нажмите «Банк мне звонит?».
4. **Без интернета.** `docker compose -f docker-compose.jury.yml up -d --build --wait` поднимает тот же кошелёк на [127.0.0.1:18002](http://127.0.0.1:18002/wallet/).

## Попробуйте сами · Өзіңіз байқап көріңіз

| Что | Где | Время |
| --- | --- | --- |
| Питч: 14 анимированных слайдов на казахском (→ / пробел, F — полный экран, T — таймер, N — заметки) | [/pitch](https://saq-bol-bcc.zerdeliportald.workers.dev/pitch) · [на русском](https://saq-bol-bcc.zerdeliportald.workers.dev/pitch?lang=ru) · PDF [ҚАЗ](docs/pitch/Saq-Bol-pitch-kk.pdf) / [РУС](docs/pitch/Saq-Bol-pitch-ru.pdf) · [текст выступления](docs/PITCH_5MIN_KK.md) | 5 мин |
| Тур по продукту прямо в браузере, без входа | [Смотреть демо](https://saq-bol-bcc.zerdeliportald.workers.dev/mobile?tour=1) | 2 мин |
| Настоящий сервер: роли, дела, граф, аналитика | [Стенд жюри](https://saq-bol-jury.up.railway.app/) → **«Открыть с историей»** | 5 мин |
| Android-кошелёк | [APK 2.9](https://saq-bol-bcc.zerdeliportald.workers.dev/download/android/), SHA-256 в [манифесте](https://saq-bol-bcc.zerdeliportald.workers.dev/downloads/current.json) | 3 мин |
| Экономика пилота и ответы на вопросы жюри | [/pitch/console](https://saq-bol-bcc.zerdeliportald.workers.dev/pitch/console) | — |

### Учебные входы · Оқу тіркелгілері

Это намеренно открытые учебные данные: они открывают только учебную комнату с синтетическими операциями.

| Роль | Логин | Пароль | Что внутри |
| --- | --- | --- | --- |
| Клиент | `client_demo` | `SaqBol-Client-2026` | Кошелёк: переводы, пауза, «Банк мне звонит?», проверка сообщений и ссылок, спорные зачисления |
| Сотрудник SOC | `admin_demo` | `SaqBol-Officer-2026` | Дела, лента, граф получателя, аналитика 7 / 30 / 90 дней и CSV, обратный звонок |
| Администратор платформы | `platform_demo` | `SaqBol-Platform-2026` | Нагрузка API, ошибки 429 и 5xx, доступ сотрудников |

В комнате 40 переводов, семь получателей и десять дел ([состав данных](docs/DEMO_DATA_RU.md)). Комната очищается через 30 минут без действий. Бесплатный сервер просыпается до минуты, поэтому откройте стенд заранее.

## Что получает BCC · BCC үшін не береді

<p align="center"><img src="docs/screenshots/readme/pitch-value-kk.png" width="900" alt="Раздел питча «BCC үшін не береді»: 15 минут до списания, проверка звонка, время SOC, крупный текст, без изменений в ядре, объяснимые решения"></p>

- **Деньги остаются на счёте.** Пауза срабатывает до списания, банку не нужно искать возврат.
- **Правило «банк не звонит» работает в нужный момент.** Клиент проверяет звонок одной кнопкой по журналу контакт-центра.
- **SOC тратит меньше времени.** Хронология, граф получателя и справка для полиции собираются сами.
- **Понятно пенсионерам.** Простой казахский и русский, одно действие на экран, близкий рядом. На сайте есть кнопка крупного текста «Aa».
- **Ядро банка не трогаем.** Shadow-режим, API-контракт, адаптер к ledger, запуск в Docker внутри периметра.
- **Каждое решение объяснимо.** У каждого балла есть причина, действия пишутся в журнал аудита.

## Что умеет · Мүмкіндіктер

**Клиент (Android, веб)**
- Пауза 15 минут на сервере для перевода новому получателю во время звонка, причины на ҚАЗ и РУС, отмена и «Сообщить об обмане».
- «Банк мне звонит?» по учебному журналу исходящих звонков банка.
- Проверка сообщения и ссылки: подозрительные слова подсвечиваются на телефоне, ссылка сверяется с bcc.kz.
- Пауза снятия наличных в банкомате после подозрительного звонка.
- Спорное зачисление: «Сообщить и зарезервировать эту сумму», остальным остатком можно пользоваться.
- Тёмная тема в профиле.

**Близкий человек (Telegram)**
- Получает сумму и признаки риска. Деньгами не распоряжается, но ответ «Это мошенники» блокирует подтверждение.

**Сотрудник SOC**
- Лента переводов, дела с очередью первого часа и обратным звонком клиенту.
- Граф получателя: скорость входящих, транзит, общие устройства, путь денег, квитанции зачислений.
- Аналитика за 7 / 30 / 90 дней: исходы удержаний, частота правил, время первой реакции, выгрузка CSV.
- Спорный перевод: отправитель и получатель отвечают по отдельной ссылке, SOC видит оба объяснения.
- Реестр поддельных доменов и Telegram-аккаунтов с черновиками заявок на блокировку.
- Справка для полиции по делу.

## Требования кейса · Кейс талаптары

| Что просил банк | Что сделали | Подтверждение |
| --- | --- | --- |
| Остановить мошеннический перевод до списания | Сервер держит перевод 15 минут, даёт отменить и заново проверяет получателя | 72,6 % денег мошенников на отложенных днях 31–45 |
| Защитить клиента во время перевода | Сигналы звонка и ввода, анкета, проверка звонка по журналу банка, близкий в Telegram | Android, веб, бот |
| Находить подозрительные операции и сети дропов | Граф получателя в PostgreSQL, окна 10 мин / 30 мин / 1 ч / 24 ч в Redis | 13 отправителей → 1 хаб |
| Объяснимое решение на казахском и русском | Балл 0–100, причины для клиента и SOC, вклад признаков модели | ҚАЗ / РУС на каждом экране |
| Реальный стек и оценка быстрее 50 мс | FastAPI, PostgreSQL 16, Redis 7, NetworkX, Random Forest | p95 ядра 5 мс |
| Полный путь от перевода до SOC | Приложение → решение → лента SOC, граф, дело, справка | Android 2.9, веб, SOC |

## Архитектура · Архитектура

<p align="center"><img src="docs/screenshots/readme/pitch-tech-kk.png" width="900" alt="Схема из питча: каналы, FastAPI с четырьмя слоями скоринга, три решения, результаты"></p>

```mermaid
flowchart LR
  C["Android 2.9 · веб-кошелёк<br/>Telegram-бот"] --> G["FastAPI<br/>один контракт скоринга"]
  G --> E["Скоринг<br/>поведение · скорость · граф · ML"]
  E <--> D[("PostgreSQL 16<br/>граф, дела, аудит")]
  E <--> R[("Redis 7<br/>окна скорости")]
  E --> X{"0–39 пропустить<br/>40–74 пауза 15 мин<br/>75–100 блок"}
  X --> K["Клиент<br/>причины ҚАЗ / РУС"]
  X --> T["Близкий<br/>Telegram"]
  X --> S["SOC<br/>лента · граф · дело"]
```

1. **Поведение.** Звонок, снятие с депозита, вставка реквизитов, пауза при вводе, новое устройство, ночь. IP и регион учитываются, только когда их подтвердил банк.
2. **Скорость.** Счётчики Redis за 10 минут, 30 минут, 1 час и 24 часа.
3. **Граф.** Агрегаты в PostgreSQL общие для всех процессов скоринга, расчёт на NetworkX: fan-in, транзит, общие устройства, мгновенный вывод.
4. **ML.** Random Forest на синтетике ([`model.py`](backend/app/ml/model.py), [`training.py`](backend/app/ml/training.py)) добавляет не больше 15 баллов и не блокирует в одиночку.

Решение принимают правила, поэтому у каждого балла есть причина. Внешние ИИ-сервисы не нужны. Сайт — Next.js на Cloudflare Workers, API — Railway (FastAPI, PostgreSQL, Redis), Android — Capacitor, локально — Docker Compose.

## Результаты · Нәтижелер

| Что измерено | Результат | Условия |
| --- | --- | --- |
| Итоговый прогон, отложенные дни 31–45 | Остановлено **72,6 %** денег мошенников, лишняя пауза у **2,76 %** честных переводов, лишняя блокировка у 0,086 % | Синтетический банк: 3 000 клиентов, 53 664 перевода за 45 дней, шесть схем. Хэш потока зафиксирован до оценки, модель видела только дни 1–30. `uv run python -m scripts.benchmark_final`, разбор по схемам и слабые места в [MODEL_EVALUATION.md](docs/MODEL_EVALUATION.md) |
| Учебный стенд, 120 переводов | Остановлено 57 из 60 мошеннических, лишняя пауза у 4 из 60 обычных | `python -m scripts.scenario_stand` повторяет [SCENARIO_STAND.md](docs/SCENARIO_STAND.md) |
| Скорость оценки | p95 ядра 5,00 мс, полный HTTP-запрос с PostgreSQL 98,86 мс | 500 вызовов, реальный Redis, Ryzen 5 7535HS ([PERFORMANCE.md](docs/PERFORMANCE.md)) |
| Живой сценарий на телефоне | 900 000 ₸ на паузе, близкий в Telegram ответил «есть подозрение», SOC закрыл дело, клиент отменил перевод, баланс не изменился | Honor X6, настоящий Telegram Bot API, PostgreSQL ([приёмка 26 ноября](docs/FINAL_RELEASE_ACCEPTANCE_2026_11_26_RU.md)) |
| Реальные данные ULB (Kaggle) | 91 из 114 мошеннических при 1,3 ложных тревоги на 1 000 честных | Открытый набор европейских карточных операций ([REAL_DATA_ULB_RU.md](docs/REAL_DATA_ULB_RU.md)) |
| Автотесты | Backend более 1 050, frontend 238, Android 75 | `./verify.sh` и CI на каждый коммит в main |

## Проверено вживую · Нақты тексерілді

- **Полный путь на настоящем телефоне.** Honor X6 → HTTPS-стенд → настоящее сообщение Telegram-бота близкому → его ответ «есть подозрение» → одно дело в SOC → решение сотрудника → отмена перевода на телефоне. Деньги не списаны. [Приёмка 26 ноября](docs/FINAL_RELEASE_ACCEPTANCE_2026_11_26_RU.md)
- **Telegram-бот работает.** Приглашение, согласие близкого и уведомление идут через настоящий Bot API, каждое действие пишется в журнал аудита.
- **Данные не теряются.** Полная копия PostgreSQL восстановлена и сверена: 25 таблиц, 8 373 строки. Перезапуски сервиса сохраняют переводы, баланс, историю и дела SOC.
- **Android 2.9** ставится по QR, версия и SHA-256 опубликованы в манифесте.

## Пилот за 3 месяца · Пилот

1. **Тень.** Saq Bol считает решения рядом с действующим антифродом и не влияет на клиентов.
2. **Сравнение.** Аналитики банка сверяют паузы и пропуски по своей разметке.
3. **Пауза.** Для части клиентов включаются 15 минут и сообщение близкому.

От BCC: обезличенная выборка P2P, API к журналу звонков контакт-центра, час аналитика SOC в неделю. От нас: установка в Docker внутри периметра банка, еженедельный отчёт и настройка правил вместе с банком. [Подробно](docs/PILOT.md)

## Запуск · Іске қосу

```sh
docker compose -f docker-compose.jury.yml up -d --build --wait
```

[Кошелёк](http://127.0.0.1:18002/wallet/) открывается под учебными ролями из таблицы выше. Полный сайт и API — `.\scripts\start-demo.ps1` (Windows) или `bash scripts/start-demo.sh`, проверка — `bash verify.sh`. [Сайт](http://localhost:3000) · [Swagger](http://localhost:8000/docs) · [Без Docker](docs/PRODUCT_GUIDE.md#run) · [Деплой](docs/PRODUCT_GUIDE.md#deploy)

<details>
<summary>Комнаты жюри локально и деплой</summary>

```sh
docker compose -f docker-compose.jury.yml run --rm --publish 127.0.0.1:18003:8000 wallet python -m scripts.jury_wallet
```

Затем откройте [локальные комнаты](http://localhost:18003/jury).

**Railway (финал).** Проект `angelic-clarity`: core API `saq-bol` (https://saq-bol-production.up.railway.app), комната жюри `qadamxbcc` (https://saq-bol-jury.up.railway.app), постоянный кошелёк и SOC `saq-bol-wallet` (https://saq-bol-wallet-production.up.railway.app), PostgreSQL `saq-bol-db` и Redis. Core API и жюри деплоятся из `main` автоматически. Схема сервисов, переменные и порядок переноса — в [`docs/DEPLOY.md`](docs/DEPLOY.md#перенос-постоянного-backend-с-render-на-railway-финал). После деплоя проверьте `/health` и `/ready`.

**Render (запасной).** Blueprint из [`deploy/render-api.yaml`](deploy/render-api.yaml) и [`deploy/render-persistent.yaml`](deploy/render-persistent.yaml). Кошелёк `saq-bol-mobile` и Telegram-воркер работают там до финала как резерв.

**Сайт · Cloudflare Workers.** Имя Worker и адреса — в [`frontend/wrangler.jsonc`](frontend/wrangler.jsonc), служебные ключи — в секретах Worker.
</details>

## Команда · Команда

**Алмаз** — питч, защита, бизнес-анализ · **Дамир** — backend, объединение · **Айдана** — клиентское приложение, UX · **Танирберді** — SOC, граф, возвраты · **Бекзат** — Telegram, интеграции

[Руководство](docs/PRODUCT_GUIDE.md) · [API](docs/API_CONTRACTS.md) · [Учебные данные](docs/DEMO_DATA_RU.md) · [Telegram](docs/integrations/TELEGRAM_BOT_SETUP.md) · [Пилот](docs/PILOT.md) · [Дизайн](docs/DESIGN_SYSTEM.md) · [Приёмка 26 ноября](docs/ACCEPTANCE_2026_11_26_RU.md)
