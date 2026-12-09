# Тұрақты әмиянды Railway-ге қосу (APK + Telegram)

Жюри бөлмелері (`saq-bol-jury`) уақытша: APK мен нақты бот оларға қосылмайды. Ол үшін екі жаңа
сервис керек. Бұл құжат дайындық, ештеңе әлі деплой жасалмаған.

## Сервистер (project `angelic-clarity`)

| Сервис | Start command | Pre-deploy |
|---|---|---|
| `saq-bol-wallet` (домен қосылады, healthcheck `/ready`) | `sh scripts/start-persistent.sh api` | `sh scripts/start-persistent.sh migrate` |
| `saq-bol-guardian` (доменсіз, 1 дана) | `sh scripts/start-persistent.sh worker` | — |

Екеуіне: repo `main`, variable `RAILWAY_DOCKERFILE_PATH=backend/Dockerfile.railway-persistent`.
Жаңа бос PostgreSQL және бөлек Redis қосыңыз (қазіргі `saq-bol-db` пен `Redis` core API-дікі).

## Variables (екі сервисте бірдей)

Мәндер [deploy/persistent.env.example](../deploy/persistent.env.example) ішіндегі аттармен.
Құпияларды тек Railway Variables ішіне адам өзі енгізеді, репоға да, чатқа да жазылмайды:

- `DATABASE_URL`, `BCC_REDIS_URL` (reference variables);
- `BCC_MOBILE_CLIENT_HASH`, `BCC_MOBILE_ADMIN_HASH`, `BCC_MOBILE_PLATFORM_HASH`;
- `BCC_MOBILE_OFFICER2_HASH` — екінші SOC қызметкері `officer2_demo` (төрт көз). Құпиясөзі басқалардан бөлек болуы тиіс;
- `BCC_INTEGRATIONS_SIGNING_KEY`;
- `BCC_INTEGRATIONS_TELEGRAM_TOKEN`, `BCC_INTEGRATIONS_TELEGRAM_ALLOWED_CHAT_IDS`,
  `BCC_INTEGRATIONS_TELEGRAM_MODE=test`, `BCC_MOBILE_TELEGRAM_USERNAME`.

Бір бот токенін бір ғана worker тыңдай алады: Railway-ге қоспас бұрын Render-дегі worker-ді тоқтатыңыз.

## Домен шыққаннан кейін

1. `QADAM_API_ORIGIN=<домен>` арқылы APK жиналады (қол қою кілті: сайттағы APK-мен бірдей болуы тиіс).
2. `android-app/scripts/release_tools.py` ішіндегі `API` және сайттағы release record жаңарады.
3. `frontend/src/lib/connected-wallet.json` жаңа доменге ауысады.
