<p align="center">
  <img src="frontend/public/saq-bol-mark.svg" width="64" height="64" alt="">
</p>

<h1 align="center">Saq Bol</h1>

<p align="center">
  Server-side anti-fraud hold layer for P2P bank transfers that pauses suspected phone-scam payments for 15 minutes before settlement.<br>
  Combines deterministic rules, Redis sliding-window velocity, NetworkX recipient-graph metrics, and a bounded scikit-learn model behind PostgreSQL advisory locks and a transactional outbox.<br>
  Hackathon prototype for the Bank CenterCredit (BCC) case (ITU Hackathon 2026); all accounts and balances are synthetic.
</p>

<p align="center">
  <a href="https://saq-bol-bcc.zerdeliportald.workers.dev/"><b>Live demo</b></a> ·
  <a href="https://saq-bol-bcc.zerdeliportald.workers.dev/mobile?tour=1">2-minute product tour</a> ·
  <a href="https://saq-bol-jury.up.railway.app/">Jury stand (real API, synthetic data)</a> ·
  <a href="https://saq-bol-bcc.zerdeliportald.workers.dev/download/android/">Android APK 2.9</a> ·
  <a href="docs/README.ru.md">README на русском / қазақша</a>
</p>

## Architecture (at a glance)

```mermaid
flowchart LR
  subgraph Clients
    Site["Website (Next.js / CF Workers)"]
    Wallet["Web & Android Wallet (Capacitor)"]
    Relative["Trusted Contact (Telegram)"]
  end

  Site -->|"BFF allowlisted routes"| Core
  Wallet --> Gateway["Wallet Gateway (FastAPI)"]
  Gateway -->|"in-process ASGI"| Core["Core Anti-Fraud API (FastAPI)"]
  Core --> Engine["4-Layer Scoring Engine<br/>Rules · Velocity · Graph · ML (<=15 pts)"]
  Engine <--> Redis[("Redis 7<br/>10m / 30m / 1h / 24h windows")]
  Core <--> PG[("PostgreSQL 16<br/>transfers, graph_edges, outbox, cases, audit")]
  Worker["Telegram Notification Worker"] <--> PG
  Worker <--> Relative
```

## Key Invariants & Proving Tests

| Invariant | Enforcement | Test(s) |
| --- | --- | --- |
| **Idempotent transfer evaluation & conflict detection** | `pg_advisory_xact_lock` on `request_id` + SHA-256 `request_hash` + `UNIQUE(request_id)`; same body replays snapshot, different body returns `409`, abandoned IDs can never execute | `backend/tests/test_postgres_concurrency.py`, `backend/tests/test_api.py` |
| **Single active hold & cancel/release race safety** | Per-sender advisory lock + per-transaction lifecycle lock; concurrent `cancel` vs `resolve-cooling` has exactly one winner | `backend/tests/test_active_hold_guard.py`, `backend/tests/test_active_hold_postgres.py`, `backend/tests/test_postgres_concurrency.py` |
| **Behavioural signals never hard-block alone** | Client-side signals capped at 74 (`cooling_off`), below block threshold (75); hard block requires velocity or graph evidence | `backend/tests/test_antifraud.py` |
| **Mule vs family-collection separation** | High fan-in alone is not flagged as a mule; requires transit forwarding (`transit_ratio`) or an explicit SOC review flag | `backend/tests/test_graph.py` |
| **SQL-to-Redis/graph consistency & Redis-down degradation** | Transactional `projection_events` outbox + Redis epoch rebuild; replays/cancellations still work when Redis is down | `backend/tests/test_dependency_recovery.py` |
| **Multi-replica decision parity** | `BCC_SHARED_GRAPH_READS=true` reads recipient neighbourhood from shared `graph_edges`; two replicas match one | `backend/tests/test_replicas.py` |
| **Versioned recipient flags & four-eyes stop-list** | `SELECT ... FOR SHARE` on recipient during scoring; optimistic locking (`expected_version`) + dual-officer approval | `backend/tests/test_recipient_flag_postgres.py`, `backend/tests/test_four_eyes.py` |
| **Silent duress PIN & OpenAPI contract parity** | Duress PIN shows completion to client while holding funds and alerting SOC; OpenAPI doc fails CI on drift | `backend/tests/test_duress.py`, `backend/tests/test_duress_pin.py`, `backend/tests/test_api_contracts_doc.py` |

## Quickstart (3 commands, no Docker required)

```bash
git clone https://github.com/foxfordkz-cyber/qadamxbcc.git && cd qadamxbcc/backend
uv sync --python 3.12
uv run python -m scripts.run_local_demo --port 8000
```

Opens Swagger UI at `http://127.0.0.1:8000/docs` with seeded synthetic accounts on local SQLite + in-process fake Redis (see [Quickstart details](#quickstart) for Docker Compose with PostgreSQL 16 + Redis 7).

## Known Limitations (summary)

- **No real banking core integration**: all balances are virtual tenge; bank call logs and NBK gateway (`backend/app/integrations/nbk_mock/`) are simulated.
- **Synthetic ML training/evaluation**: random forests are trained on generated data (not real bank fraud prevalence); scores are not calibrated real-world probabilities.
- **Per-process limits & pooling**: rate limiting is in-process (`backend/app/api/limits.py`); multi-process deployments need PostgreSQL + `BCC_SHARED_GRAPH_READS=true` and an external pooler (e.g. PgBouncer) beyond ~3 workers.
- **No exactly-once Telegram delivery & non-persistent demo Redis**: uncertain Telegram sends fail rather than retry blindly; demo Redis rebuilds projections from SQL on restart.

See [Limitations / not implemented](#limitations--not-implemented) for the full list.

---

Saq Bol is an anti-fraud layer for person-to-person transfers, built by a five-person team for the BCC case at ITU Hackathon 2026 (commits from 13 November to 11 December 2026). The case was about phone scams: a caller pretending to be the bank or the police talks a client into sending money to a "safe account". Instead of silently blocking the payment, Saq Bol scores each transfer and, if it looks risky, holds it on the server for 15 minutes. The client sees the reasons in Kazakh or Russian, can check whether the bank is really calling them, and can cancel. A trusted relative is notified in Telegram, and a SOC analyst gets a case with the recipient's account graph. Everything runs on synthetic accounts and virtual tenge. No real payments are made.

<table>
  <tr>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-1-ru.png" width="150" alt="Transfer of 450,000 KZT to a new recipient during a phone call"></td>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-2-ru.png" width="150" alt="Transfer paused for 15 minutes, four reasons listed"></td>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-3-ru.png" width="150" alt="The bank's call log shows no outgoing call to this client"></td>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-4-ru.png" width="150" alt="A relative answers in Telegram that this is a scam"></td>
    <td align="center" width="20%"><img src="docs/screenshots/readme/step-5-ru.png" width="150" alt="The money is still on the account and a SOC case is open"></td>
  </tr>
  <tr>
    <td valign="top"><b>1. Transfer during a call.</b> New recipient, details pasted from the clipboard.</td>
    <td valign="top"><b>2. 15-minute hold.</b> Reasons in plain language, one-tap cancel.</td>
    <td valign="top"><b>3. "Is the bank calling me?"</b> Checked against the bank's call log (simulated).</td>
    <td valign="top"><b>4. Trusted contact.</b> Gets the amount and risk signals in Telegram.</td>
    <td valign="top"><b>5. Money stays.</b> Transfer cancelled, case goes to the SOC.</td>
  </tr>
</table>

The UI is in Kazakh and Russian; the screenshots above are the Russian version.

## Contents

- [Features](#features)
- [Tech stack](#tech-stack)
- [Architecture](#architecture)
- [Quickstart](#quickstart)
- [API examples](#api-examples)
- [Concurrency and idempotency](#concurrency-and-idempotency)
- [Evaluation and benchmarks](#evaluation-and-benchmarks)
- [Testing](#testing)
- [Limitations / not implemented](#limitations--not-implemented)
- [My contribution](#my-contribution)
- [Further documentation](#further-documentation)

## Features

**Client (web wallet, Android app, website demo)**

- Every transfer is scored before it settles. Score 0–39 is approved, 40–74 is held for 15 minutes (`cooling_off`), 75–100 is blocked (`backend/app/services/antifraud.py`).
- A held transfer shows its reasons in Kazakh and Russian. The client can cancel it, report it as a scam after the call, postpone it by one hour, or answer a short anti-scam questionnaire. The timer running out does not send the money by itself: release needs the questionnaire, and the recipient is checked again at that moment.
- "Is the bank calling me?" checks the client's number against a simulated log of the bank's outgoing calls.
- Message and link check: suspicious phrases are highlighted, links are compared with the bank's real domains.
- Disputed incoming credit: the client can report a payment they did not expect and reserve exactly that amount; the rest of the balance stays usable.
- Duress PIN: the screen shows the transfer as completed while the server holds the money and raises an alert (`docs/DURESS_PIN.md`).
- Personal rules (own limit, no night transfers, no new loans) and a warning when remote-access apps (AnyDesk, RustDesk, TeamViewer) are reported by the device.
- On Android, a case summary can be printed as an A4 "evidence packet" through the system print dialog, which can save it as a PDF (`android-app/android/.../PacketPrinter.java`).

**Trusted contact (Telegram)**

- The client chooses a relative who gets the amount and risk signals. The relative cannot move money, but an answer of "this is a scam" stops the client from confirming the transfer and opens a SOC case.
- The bot also accepts forwarded messages, links or phone numbers and answers in Kazakh or Russian (`docs/TELEGRAM_SCAM_CHECK.md`).

**SOC analyst**

- Live transfer feed with search and filters, including ordering by ML risk (`GET /api/v1/soc/feed?order=risk`).
- Cases with versioned actions: assign, call the client back, close with an outcome. Case history, evidence and export.
- Recipient graph (React Flow): incoming velocity, transit, shared devices, funds trace.
- Hold-outcome analytics for 7, 30 or 90 days with CSV export.
- Stop-list with four-eyes approval (one officer proposes, another approves) and a hash-chained audit log that can be verified (`GET /api/v1/audit/verify`).

**Platform admin**

- The wallet's platform-admin role shows API traffic, 429 and 5xx errors, and manages staff access.

**For a bank evaluating the idea**

- `scripts.pilot_replay` replays a bank's own transfer history (CSV) through the engine and reports what would have been paused or blocked (`docs/PILOT_KIT.md`).

## Tech stack

| Layer | What is used |
| --- | --- |
| Core API | Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2 (async) with asyncpg, Alembic (34 migration files) |
| Storage | PostgreSQL 16 (transactions, graph edges, outbox, cases, audit), Redis 7 (velocity windows, limits) |
| Scoring | Rule layer, Redis sliding windows, NetworkX graph metrics, scikit-learn random forests (`backend/app/ml/`) |
| Telegram | aiogram 3 |
| Website and SOC UI | Next.js 16, React 19, TypeScript, Tailwind CSS, React Flow (`@xyflow/react`), built with vinext and deployed to Cloudflare Workers |
| Wallet and Android | Plain ES modules (`android-app/www`) served by a FastAPI gateway at `/wallet/`, packaged for Android with Capacitor 8 plus small Java plugins |
| Tooling | uv, Ruff, mypy `--strict`, pytest, `node --test`, `tsx --test`, Playwright, Docker Compose, GitHub Actions |
| Hosting used for the demo | Cloudflare Workers (site), Railway (API, wallet, jury stand, PostgreSQL, Redis) |

The site also has an optional help assistant backed by the Claude API (`backend/app/services/assistant.py`). It never scores transfers; decisions come only from the engine above.

## Architecture

```mermaid
flowchart LR
  subgraph Clients
    Site["Website<br/>Next.js on Cloudflare Workers<br/>/mobile, /soc, /pitch"]
    Wallet["Web wallet and SOC console<br/>android-app/www"]
    Android["Android app<br/>Capacitor wrapper of the same bundle"]
    Relative["Trusted contact<br/>Telegram"]
  end

  Site -->|"BFF route, allowlisted paths,<br/>API keys added server-side"| Core
  Wallet --> Gateway
  Android --> Gateway
  Gateway["Wallet gateway<br/>FastAPI, app/mobile_gateway<br/>accounts, sessions, jury rooms"] -->|"in-process ASGI call,<br/>allowlisted role/method/path"| Core

  Core["Core API<br/>FastAPI, app/main.py"] --> Engine["Scoring engine<br/>rules, velocity, graph, ML"]
  Engine <--> Redis[("Redis 7<br/>10m / 30m / 1h / 24h windows")]
  Core <--> PG[("PostgreSQL 16<br/>transactions, graph_edges,<br/>projection outbox, cases, audit")]
  Worker["Telegram bot and<br/>notification worker"] <--> PG
  Worker <--> Relative
```

The engine has four layers (`backend/app/services/antifraud.py`):

1. **Behaviour and context:** active phone call, money just taken from a deposit, pasted recipient details, typing speed and pauses, new device, new recipient, amount compared with the sender's average, night hours (Asia/Almaty).
2. **Velocity:** Redis sorted sets for 10 minutes, 30 minutes, 1 hour and 24 hours, read and written in one `MULTI/EXEC` pipeline (`services/velocity.py`).
3. **Graph:** NetworkX metrics over the transfer graph: distinct senders into the recipient, transit ratio (money in and straight out), shared devices, SOC flags (`services/graph.py`).
4. **ML:** random forests trained on synthetic data with 12 features (no age, gender, city, nationality or income). The model adds at most 15 points and cannot block on its own; a separate forest can ask for a questionnaire on a first transfer to a new recipient (`backend/app/ml/`).

By design, client-side behaviour alone is capped below the block threshold, so a real client under pressure gets a pause and questions, not a rejection. A hard block needs network evidence (velocity or graph) that the money is moving into or out of a mule account.

### A suspicious transfer, step by step

This is the sequence the jury stand's autopilot runs (`backend/app/mobile_gateway/jury_autopilot.py`). In jury rooms the Telegram contact is simulated; the persistent wallet stack on Railway uses a real test bot.

```mermaid
sequenceDiagram
  autonumber
  actor C as Client (wallet)
  participant API as Core API
  participant E as Scoring engine
  participant DB as PostgreSQL
  participant R as Redis
  actor T as Trusted contact (Telegram)
  actor S as SOC analyst

  C->>API: POST /api/v1/transfers/evaluate {request_id, amount, context: active_call...}
  API->>DB: advisory lock on request_id, look up earlier result
  API->>DB: advisory lock on sender, read recipient row FOR SHARE
  API->>E: score(transfer)
  E->>R: record attempt and read 10m/30m/1h/24h windows (MULTI/EXEC)
  E-->>API: score 74, reasons ACTIVE_CALL, AMOUNT_SPIKE, NEW_RECIPIENT, ...
  API->>DB: save transaction (cooling_off, cooling_off_until = now + 15 min), reasons, snapshot
  API-->>C: status cooling_off, reasons in kk/ru
  C->>API: POST /api/v1/call-check
  API-->>C: verified: false (no outgoing bank call in the log)
  API->>DB: queue notification for trusted contact
  DB-->>T: worker delivers message
  T->>API: "This is a scam"
  API->>DB: open SOC case (source: guardian_signal)
  S->>API: case action with Idempotency-Key and expected_version
  API->>DB: case CLOSED, reason confirmed_fraud
  C->>API: POST /api/v1/transfers/{id}/cancel
  API->>DB: status cancelled, balance unchanged
```

## Quickstart

The commands below were run for this README on Windows 11 with Python 3.12.10, uv 0.13 and Node.js 24 (see [Testing](#testing) for results). Docker was not available on that machine, so the Docker Compose path is described from the repository's compose files and scripts and was not re-run.

**Prerequisites:** Git, Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 22.12 or newer. Docker Engine with Compose v2 for the full stack.

```bash
git clone https://github.com/foxfordkz-cyber/qadamxbcc.git
cd qadamxbcc
```

**1. Core API without Docker (SQLite and in-process fake Redis, synthetic data)**

```bash
cd backend
uv sync --python 3.12
uv run python -m scripts.run_local_demo --port 8000
```

This runs the real rules, graph and ML pipeline on a local SQLite file in `.local-checks/` and seeds synthetic accounts on first start. Open <http://127.0.0.1:8000/docs> for Swagger UI. In this local mode the API keys are not required. It is a single-process demo runner, not a deployment.

**2. Full stack with Docker (PostgreSQL 16, Redis 7, FastAPI, Next.js)** (not re-run for this README)

```bash
bash scripts/start-demo.sh        # Linux, macOS, Git Bash
.\scripts\start-demo.ps1          # Windows PowerShell
```

Site at <http://localhost:3000>, Swagger at <http://localhost:8000/docs>. The script runs `docker compose up -d --build --wait` with `docker-compose.yml`.

**3. Wallet and SOC console only, offline (Docker)** (not re-run for this README)

```bash
docker compose -f docker-compose.jury.yml up -d --build --wait
```

Opens the wallet at <http://127.0.0.1:18002/wallet/> with the demo accounts listed below.

### Учебные входы / Demo accounts

These are intentionally public fixtures. They open only synthetic data. On the [jury stand](https://saq-bol-jury.up.railway.app/) the button "Открыть с историей" ("Open with history") logs in without a password.

| Role | Login | Password | What you can do |
| --- | --- | --- | --- |
| Client | `client_demo` | `SaqBol-Client-2026` | Wallet: transfers, hold, call check, message and link check, disputed credits |
| SOC officer | `admin_demo` | `SaqBol-Officer-2026` | Cases, feed, recipient graph, 7/30/90-day analytics and CSV, client callback |
| Platform admin | `platform_demo` | `SaqBol-Platform-2026` | API load, 429 and 5xx errors, staff access |

## API examples

Full endpoint list: [`docs/API_CONTRACTS.md`](docs/API_CONTRACTS.md) (Russian, generated from the backend's OpenAPI schema; a test fails if it drifts) and [`docs/integrations/openapi.json`](docs/integrations/openapi.json). Core routes need `X-BCC-API-Key` (client routes) or `X-BCC-SOC-Key` (SOC routes) when keys are configured; the local demo runner leaves them open.

The examples in this section were executed on 12 December 2026 against the local demo runner (`uv run python -m scripts.run_local_demo`, seeded synthetic accounts, no API keys). The server was started with `--port 8765`; the commands below use the default port 8000. Responses are trimmed to the relevant fields; IDs and timestamps will differ on your machine. The seeded sender `…0001` and recipients `+77010000002` (a friend the sender has paid before), `+77010000003` (a stranger) and `+77010000004` (a mule hub) come from `backend/scripts/seed_bcc.py`.

**Score a transfer during a phone call** (executed)

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/transfers/evaluate \
  -H 'Content-Type: application/json' \
  -d '{
        "request_id": "3f6d8a10-5b7e-4c21-a9d4-6e2f1c0b9a87",
        "sender_id": "00000000-0000-4000-8000-000000000001",
        "recipient_phone": "+77010000003",
        "amount": "450000.00",
        "context": {"active_call": true, "pasted_recipient": true, "from_deposit": true}
      }'
```

```json
{
  "transaction_id": "3f6d8a10-5b7e-4c21-a9d4-6e2f1c0b9a87",
  "status": "cooling_off",
  "risk_score": 74,
  "ml_score": 82.45,
  "ml_model_version": "bcc-synthetic-rf-v4",
  "cooling_off_until": "2026-12-12T16:20:07.227522Z",
  "is_new_recipient": true,
  "latency_ms": 2.502,
  "layer_latency_ms": {"behavioral": 0.067, "velocity": 1.944, "graph": 0.08, "ml": 0.316, "decision": 0.095},
  "reasons": [
    {"code": "ACTIVE_CALL", "layer": "behavioral", "score_delta": 25,
     "reason_ru": "Во время перевода обнаружен активный телефонный звонок — мошенники часто представляются сотрудниками банка или полиции."},
    {"code": "AMOUNT_SPIKE", "layer": "behavioral", "score_delta": 20},
    {"code": "DEPOSIT_WITHDRAWAL", "layer": "behavioral", "score_delta": 15},
    {"code": "PASTED_DURING_CALL", "layer": "behavioral", "score_delta": 15},
    {"code": "NEW_RECIPIENT", "layer": "behavioral", "score_delta": 10},
    {"code": "SOCIAL_ENGINEERING_PATTERN", "layer": "behavioral", "score_delta": 10},
    {"code": "NEW_PAYEE_DAILY_LIMIT", "layer": "velocity", "score_delta": 0}
  ]
}
```

The behavioural reasons add up to more than 74, but behaviour alone is capped at 74, one point below the block threshold. Every reason also has `reason_kk`. An ordinary 5,000 KZT transfer to `+77010000002` in the same session returned `"status": "approved", "risk_score": 0`.

**Retry with the same `request_id`** (executed)

- Sending exactly the same body again returned `200` with an identical response body (same `transaction_id`, nothing re-scored).
- Sending the same `request_id` with `"amount": "460000.00"` returned:

```json
HTTP 409
{"detail": "request_id was already used with a different payload"}
```

**Transfer into a mule hub** (executed): the same sender, `"recipient_phone": "+77010000004"`, `"amount": "300000.00"`, `"context": {"active_call": true}`:

```json
{
  "status": "blocked",
  "risk_score": 100,
  "reasons": [
    {"code": "DROP_HUB_FAN_IN", "layer": "velocity", "score_delta": 35, "evidence": {"n": 13},
     "reason_ru": "Получатель принял переводы от 13 разных отправителей за 30 минут — признак дроп-хаба."},
    "… ACTIVE_CALL, AMOUNT_SPIKE, RECIPIENT_INSTANT_CASHOUT, RECIPIENT_MANY_SENDERS, RECIPIENT_TRANSIT_RATIO, NEW_RECIPIENT, SOCIAL_ENGINEERING_PATTERN, NEW_PAYEE_DAILY_LIMIT"
  ],
  "recipient_graph": {"in_degree": 12, "out_degree": 2, "transit_ratio": 0.85, "shared_device_accounts": 1, "suspected_mule": true}
}
```

**Hold lifecycle** (executed)

```bash
# Questionnaire before the 15 minutes are over: answers are saved, the transfer stays on hold
curl -s -X POST http://127.0.0.1:8000/api/v1/transfers/$TX/resolve-cooling \
  -H 'Content-Type: application/json' \
  -d '{"answers": {"caller_claims_bank_or_police": false, "asked_to_move_to_safe_account": false,
                   "asked_to_keep_secret_or_install_app": false, "initiated_by_customer": true,
                   "knows_recipient_personally": true}}'
# -> 200, "status": "cooling_off", "verification_answers": {...}

# Cancel; calling it twice returns 200 both times with the same resolved_at
curl -s -X POST http://127.0.0.1:8000/api/v1/transfers/$TX/cancel
# -> 200, "status": "cancelled"

# Questionnaire on a transfer that was blocked
# -> 409 {"detail": "transaction is blocked, not cooling_off"}
```

**Abandon a request whose response was lost** (executed)

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/transfers/requests/0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a/abandon
# -> 200 {"request_id": "0d9e8f7a-…", "status": "abandoned", "evaluation": null, ...}
# A later POST /transfers/evaluate with that request_id
# -> 409 {"detail": "request_id was abandoned and cannot execute"}
```

**"Is the bank calling me?"** (executed)

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/call-check \
  -H 'Content-Type: application/json' \
  -d '{"customer_id": "00000000-0000-4000-8000-000000000001"}'
```

```json
{"check_id": "545a474c-…", "verified": false, "employee_name": null,
 "message_ru": "В журнале нет активного исходящего звонка на ваш номер.", "simulated_log": true}
```

**SOC feed ordered by ML risk, alerts only** (executed)

```bash
curl -s "http://127.0.0.1:8000/api/v1/soc/feed?alerts_only=true&order=risk&limit=3"
```

Returns `{server_time, items, stats, pagination}`. Each item has the transaction, sender and recipient, status, score and reasons. `stats` in this run: `{"total": 138, "approved": 135, "cooling_off": 1, "blocked": 1, "cancelled": 1, "p95_latency_ms": 7.622, ...}`. The recipient graph for the SOC view is `GET /api/v1/soc/graph/{account_id}` (`{center, depth, nodes, edges}` in React Flow format; 36 nodes and 81 edges for the seeded hub).

**Jury stand autopilot** (executed against the public stand on 12 December 2026; 8 of 8 steps returned `done`)

```bash
JURY=https://saq-bol-jury.up.railway.app
ROOM=$(curl -s -X POST $JURY/api/v1/demo/autopilot | jq -r .room)
for s in 1 2 3 4 5 6 7 8; do
  curl -s -X POST "$JURY/api/v1/demo/autopilot/$ROOM/next?step=$s" \
    | jq -c ".steps[$((s-1))] | {key, status, latency_ms}"
done
```

The steps are `transfer` (cooling_off), `hold` (score 74 and reasons), `call_check` (verified: false), `guardian_notice` (simulated channel), `guardian_scam` (SUSPICION_REPORTED), `soc_case` (source guardian_signal), `officer_decision` (CLOSED, confirmed_fraud) and `client_cancel` (cancelled, balance unchanged). Server-side step latency in that run was 40–348 ms.

Not executed for this README: Telegram trusted-contact routes, integration routes with Bearer capability tokens, and the case action endpoint (`POST /api/v1/integrations/guardian/soc/cases/{case_id}/actions`); their contracts are in `docs/API_CONTRACTS.md`.

## Concurrency and idempotency

What follows is what the code does today, with file references. Items that are not implemented are listed under [Limitations](#limitations--not-implemented).

**Transfer submission (`POST /api/v1/transfers/evaluate`, `backend/app/services/transfers.py`)**

- The client may send a `request_id` (UUID). The server hashes the canonical request (sorted-key JSON without `request_id` and PIN, amount rounded to 0.01) with SHA-256 and stores it as `request_hash` next to a full `evaluation_snapshot`.
- The whole evaluation runs inside a PostgreSQL transaction-scoped advisory lock keyed on the `request_id` (`pg_advisory_xact_lock`, `backend/app/db/locks.py`). Two concurrent requests with the same id are therefore serialized.
- A repeat with the same id and the same body returns the stored snapshot without scoring again. The same id with a different body returns `409`. `transactions.request_id` also has a `UNIQUE` constraint.
- `POST /api/v1/transfers/requests/{request_id}/abandon` lets a client that lost the response mark the id as abandoned, so a delayed retry can never execute later. If the request had already been processed, the existing decision is returned instead.
- After that, a second advisory lock in a separate two-integer namespace serializes all new decisions for the same sender. This keeps per-sender checks such as daily new-recipient limits and "is there already an active hold" consistent under parallel requests. A client-chosen `request_id` cannot collide with another sender's lock because the namespaces differ.
- The recipient row is read with `SELECT ... FOR SHARE`, so a SOC flag on that recipient cannot commit between the read and the saved decision.
- Lifecycle actions (`resolve-cooling`, `cancel`, `postpone`, `post-call`) take the transaction's advisory lock and check the current state; a wrong state returns `409`. Repeating `cancel` or `postpone` is safe and changes nothing.
- Under SQLite (local demo and tests) the advisory locks are replaced with one `asyncio.Lock` per database engine inside the process, which is only correct for a single process.

**Keeping Redis and the in-memory graph consistent with SQL (`backend/app/services/projections.py`)**

- An approved transfer's graph edge and a `projection_events` outbox row are committed in the same SQL transaction. Redis velocity writes and graph additions are idempotent until that outbox row is drained and deleted.
- A Redis "epoch" key detects that Redis lost its state; the projections are then rebuilt from SQL before the service reports ready.
- If Redis is down, already-saved decisions, replays of a known `request_id`, and cancellations still work (covered by `tests/test_dependency_recovery.py`). New transfers are not scored without velocity data; that request fails.
- For several API processes, `BCC_SHARED_GRAPH_READS=true` makes each evaluation re-read the recipient's neighbourhood from the shared `graph_edges` table. `tests/test_replicas.py` checks that two replicas give the same 21 decisions as one. Without this setting each process uses its own in-memory graph.
- Scoring capacity is bounded: accounts whose history exceeds the limits (for example more than 4096 graph neighbours) get `503` with `Retry-After` instead of slowing everyone else down.

**SOC cases, recipient flags and integrations** (the case service, the notification worker and the integration endpoints were written mainly by teammates; see [My contribution](#my-contribution))

- A held transfer gets at most one SOC case: the case id is derived from the transaction id (UUIDv5), so every trigger (relative reports a scam, client appeal, expired wait, duress) resolves to the same case (`hold_case.py`).
- Case actions require `expected_version` and an `Idempotency-Key`. The case row is locked `FOR UPDATE`; a stale version returns `409 case_version_conflict`; the same key with the same body returns the stored result; the same key with a different body returns `409 case_idempotency_conflict`. `UNIQUE (case_id, version)` and `UNIQUE (case_id, key)` back this up at the database level (`backend/app/integrations/cases/`).
- Recipient flags use the same pattern with `request_id` and `expected_version` (`UNIQUE (account_id, request_id)`, `UNIQUE (account_id, version)`).
- Integration endpoints that create things (orchestration runs, external checks, guardian reports, case actions, information answers) require an `Idempotency-Key` header. For orchestration runs, a unique-constraint race between two identical requests is caught and the existing run is returned (`integrations/orchestrator.py`).

**Telegram notifications (`backend/app/integrations/telegram/worker.py`)**

- Deliveries are claimed with `SELECT ... FOR UPDATE SKIP LOCKED` and a 30-second lease, so several workers do not send the same message.
- Only an explicit rate-limit rejection from Telegram (with `Retry-After` up to 24 hours) is retried, at most 3 attempts in total. Any other failure, or a claim whose outcome is unknown, is marked failed instead of being sent again blindly.
- One bot runner per database is enforced with `pg_try_advisory_xact_lock`.

**Request limits (`backend/app/api/limits.py`)**

- Body size limit (16 KB by default) and a token bucket per client address (120 requests per minute by default), answered with `429` and `Retry-After`. This is an in-process limiter.

## Evaluation and benchmarks

There is a benchmark, and its data are synthetic. All numbers below come from files committed in `docs/evidence/`; the detailed write-up is in [`docs/MODEL_EVALUATION.md`](docs/MODEL_EVALUATION.md) (Russian and Kazakh).

**Dataset and method (`backend/scripts/benchmark_final.py`)**

- One deterministic synthetic bank (seed 2026): 3,000 clients, 53,664 transfers over 45 days, generated by the team's own generator. It contains ordinary payments and about 120 scenarios of each of six scam types: "safe account" call, relative in trouble, investment, marketplace prepayment, counter-loan, mule forwarding.
- The SHA-256 of all transfers and labels (`c1df7e4c…`) is fixed before any variant is scored.
- Each variant replays the whole stream in time order through the real engine (rules, velocity on fakeredis, graph, ML).
- Days 31–45 are never used for training or for choosing thresholds; metrics are computed on those days only: 17,889 transfers, 17,424 of them honest, 242 scam scenarios. (The shipped v4 model reuses an earlier call-scenario forest trained on a different synthetic set, plus a forest trained on days 1–30 of this stream.)
- "Money stopped" counts scam money that was paused or blocked before it settled. "False pause" is the share of honest transfers that were held (the client answers questions and continues). "False block" is the share of honest transfers that were rejected.

**Results on days 31–45 at the production thresholds (pause at 40, block at 75)** (`docs/evidence/final-benchmark.json`)

| Variant | Scam money stopped | Scam transfers stopped | Honest transfers paused | Honest transfers blocked |
| --- | --- | --- | --- | --- |
| Rules only | 84.4 % | 66.7 % | 2.72 % | 0.086 % |
| Rules + previous model v3 | 87.0 % | 69.7 % | 2.76 % | 0.086 % |
| Rules + shipped model v4 | 89.5 % | 75.3 % | 2.76 % | 0.086 % |

Other measurements in the repository:

- **Leave-one-scheme-out** (model trained without one scam type): weakest on marketplace prepayment (25 % of scenarios found) and relative in trouble (41 %).
- **Latency** (`docs/PERFORMANCE.md`, `docs/evidence/performance-active-hold-20261120.json`): p95 of the scoring core 5.00 ms over 500 warm calls with real Redis; full HTTP request with PostgreSQL p95 98.9 ms with one client and 505.6 ms with eight concurrent clients, single Uvicorn process on a laptop (Ryzen 5 7535HS, Docker Desktop with 2 vCPU for PostgreSQL and Redis).
- **Load** (`docs/SCALABILITY.md`, `backend/scripts/load/transfer_load.py`, open-loop generator): on a 4-vCPU Linux machine with PostgreSQL and Redis on the same host, two API processes served 50 requests/s with p95 66 ms; one process saturated at about 40 requests/s. The first bottleneck was Python CPU (about half in SQLAlchemy ORM), not the database. A planned measurement on Railway with 1 and 2 replicas has an empty results table.
- **Real public data** (`docs/REAL_DATA_ULB_RU.md`): a separate classifier on the ULB/Worldline credit-card dataset found 91 of 114 fraud cases. That dataset has no phone-call signal, so it says little about phone scams.

**How to reproduce** (from `backend/`):

```bash
uv run python -m scripts.train_fraud_model
uv run python -m scripts.select_ml_step_up
uv run python -m scripts.benchmark_final --out ../final-benchmark.json
uv run pytest tests/test_benchmark_final.py   # small, fast version used in CI
```

The full benchmark was not re-run for this README; the small version runs as part of the backend test suite.

**Caveats, stated in the evaluation docs themselves**

- The data come from the team's generator, and the rules were written with the same scam types in mind, so rule results are an upper bound.
- Scam types appear in equal numbers; this is not a real fraud rate. With an assumed 0.05 % fraud prevalence, precision of the earlier v3 model at its alert threshold drops to about 1.2 % (`docs/evidence/p2p-frozen-calibration.json`).
- Model scores are not calibrated probabilities for real banking data. The docs list what a bank would need to check first: labelled time-split data, confirmed losses, cost of a false hold, drift and missing signals.

## Testing

| Suite | Command | Result on this branch's base (`main` at `1ec6b32`), run locally on 12 Dec 2026 |
| --- | --- | --- |
| Backend (pytest) | `cd backend && uv sync --python 3.12 && uv run pytest` | 1,176 passed, 40 skipped, 0 failed (19.5 min); run as the main suite plus `tests/test_rehearsal.py` separately (3 passed), as `verify.ps1` does on Windows |
| Backend lint and types | `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy --strict` | all clean (mypy: 399 source files) |
| Frontend unit tests | `cd frontend && npm ci && npm test` | 266 passed, 0 failed |
| Android web bundle tests | `cd android-app && npm ci && npm test` | 94 passed, 0 failed |

- `bash verify.sh` (or `.\verify.ps1` on Windows) is the project's full gate: Ruff, `mypy --strict`, pytest, frontend typecheck, tests and production build, and Compose config validation. The steps in the table were run individually; the frontend typecheck and production build and the Compose validation were not run for this README.
- The 40 skipped backend tests need services the local run did not have: a disposable PostgreSQL (22), a real Redis server (9, some over Unix sockets), both PostgreSQL and Redis (6), or POSIX signals (3, not available on Windows).
- PostgreSQL-specific concurrency tests (`tests/test_postgres_concurrency.py`, `test_active_hold_postgres.py`, `test_recipient_flag_postgres.py` and others) are skipped unless `BCC_TEST_POSTGRES_URL` points to a disposable PostgreSQL. They cover concurrent replays, a cancel/release race with exactly one winner, and an abandon/evaluate race. CI runs them against a PostgreSQL service container; they were not run locally for this README.
- Browser end-to-end tests use Playwright (`frontend/e2e`, `android-app/tests/browser`) and need running services.
- GitHub Actions workflows in `.github/workflows/` run these checks. On `main` at `a2f8e89` (17 December 2026), "Integration verification", "Cloudflare frontend", and "GitHub Pages demo" all completed with `success`.

## Limitations / not implemented

- **No real banking integration.** Balances are virtual tenge in a demo wallet. The hold / cancel / release / lookup adapter for a bank's core system is specified in `docs/API_CONTRACTS.md` but is not implemented as routes.
- **Simulated external signals.** The bank call log behind "Is the bank calling me?" is simulated, the National Bank gateway is a mock (`app/integrations/nbk_mock`), and in jury rooms the Telegram contact is simulated.
- **Synthetic model.** The ML models were trained and evaluated on generated data only; see the caveats above.
- **No distributed rate limiting.** The request limiter is per process. The jury stand keeps rooms in process memory and runs as one process.
- **No automatic server-side retries of transfers.** After a lost response, the client must retry with the same `request_id` or abandon it.
- **Multi-process limits.** SQLite mode is single-process only. Multiple API processes need PostgreSQL and `BCC_SHARED_GRAPH_READS=true`. Each process opens up to 30 database connections (pool 10 + overflow 20), so more than three processes exceed PostgreSQL's default `max_connections` without a pooler such as PgBouncer; none is configured.
- **Redis has no persistence** in `docker-compose.yml` (`--appendonly no --save ""`); after a Redis restart the projections are rebuilt from SQL.
- **Telegram delivery is not exactly-once.** Messages with an uncertain outcome are marked failed rather than resent.
- **No production security review.** Demo credentials are public on purpose, and the API-key and capability-token scheme is not a replacement for a bank's SSO and role model (`docs/API_CONTRACTS.md` says the same).

## My contribution

I am Damir Karabek (GitHub [foxfordkz-cyber](https://github.com/foxfordkz-cyber)), 20, an AI student at L.N. Gumilyov Eurasian National University in Astana and a full-stack developer at Zerdeli Group. On this team my role was the backend and integrating everyone's work into one product. The other four team members covered Telegram and integrations; the SOC console, graph and returns; the client app and UX; and the pitch and business analysis.

Numbers below come from `git shortlog -sne` and `git log` on `main` at `1ec6b32` (575 commits, 13 Nov – 11 Dec 2026). My commits use three identities: `Damir <foxfordkz@gmail.com>`, `Damir Karabek <foxfordkz@gmail.com>` and `Damir Karabek <…+foxfordkz-cyber@users.noreply.github.com>`.

| Author | All commits | Without merge commits |
| --- | --- | --- |
| Damir (me) | 306 (53 %) | 204 (49 %) |
| Teammate (Telegram, integrations) | 187 | 148 |
| Teammate (SOC, graph, returns) | 31 | 30 |
| Teammate (client app, UX) | 20 | 10 |
| Commits authored by AI coding agents (Claude, Codex identities) | 31 | 27 |
| Total | 575 | 419 |

About 100 of my commits carry a `Co-Authored-By: Claude` trailer (I used Claude Code as a coding assistant), and 20 carry a co-author trailer for the teammate working on the client app.

By surviving lines in the current code (`git blame -w`, same identities), my share is about 57 % of `backend/app`, 59 % of `backend/tests`, 83 % of `frontend/src` and 62 % of `android-app/www`. Blame counts the last person to touch a line, so it is only a rough measure.

Areas where I created the files and made most of the commits (from `git log --diff-filter=A` and per-file history):

- Project scaffold: backend layout, Docker Compose, `verify.sh`, SQLAlchemy models and the first Alembic migrations.
- Scoring engine: `services/antifraud.py`, `velocity.py`, `graph.py`, `explain.py`, and the ML code in `app/ml/` (features, training, model).
- Transfer lifecycle and its concurrency handling: `services/transfers.py`, `db/locks.py`, `services/projections.py` (outbox), payment returns and disputed credits.
- Wallet gateway and jury stand: most of `app/mobile_gateway/` (wallet, jury rooms, autopilot), most of the web wallet in `android-app/www`, and the Android print plugin.
- Website: most of `frontend/src`.
- Evaluation: `scripts/benchmark_final.py`, the load generator `scripts/load/transfer_load.py`, `services/pilot_replay.py`, and most of the evidence files in `docs/evidence/`.

Teammates created and mainly own the Telegram bot and notification worker, the SOC case service, the four-eyes stop-list, the audit hash chain and the SOC console script `android-app/www/soc-ui.mjs`. Some of these files also have commits from me.

## Further documentation

Most project documents are in Russian and Kazakh.

- [docs/README.ru.md](docs/README.ru.md): the original README (Russian and Kazakh), with demo links, results and deployment notes
- [docs/PRODUCT_GUIDE.md](docs/PRODUCT_GUIDE.md): product guide, run instructions, deployment
- [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md): API contracts and error codes
- [docs/MODEL_EVALUATION.md](docs/MODEL_EVALUATION.md): model evaluation in detail
- [docs/PERFORMANCE.md](docs/PERFORMANCE.md), [docs/SCALABILITY.md](docs/SCALABILITY.md): latency and load measurements
- [docs/AUTOPILOT.md](docs/AUTOPILOT.md): the eight-step jury autopilot
- [docs/SIGNALS.md](docs/SIGNALS.md): risk signals
- [DECISIONS.md](DECISIONS.md): design decisions log
