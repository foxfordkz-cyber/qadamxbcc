# Warning everyone who paid a blocked hub

When SOC marks a mule hub, one call finds every client who paid it (or a collector drop linked
to it) in the last 72 hours. Each client gets one callback task, an in-app warning and, if a
trusted contact agreed to alerts, one Telegram message to that contact.

## SOC endpoints (core API, `/api/v1/soc`)

| Call | What it does |
|---|---|
| `POST /hubs/{account_id}/outreach` | The button. The account must already be flagged (`409 hub_not_flagged` otherwise, `404 account_not_found`). Returns `found`, `created`, `existing`, `telegram_queued`, `without_trusted_contact`, `not_processed`. |
| `GET /hubs/{account_id}/outreach/preview` | Dry run for the confirm screen: masked sender (`Айгерім Н.`), `via`, masked `drop`, `amount_kzt`, `last_paid_at`, `priority`, `trusted_contact`. Creates nothing. Same 404/409 as the button. |
| `GET /outreach/tasks?state=open&hub_id=&limit=` | Callback queue, highest `priority` first. `state=done` lists closed ones. Each row carries the masked `client` and `drop`. |
| `POST /outreach/tasks/{id}/close` | Body `{"outcome": "reached" \| "no_answer" \| "not_victim" \| "declined" \| "money_returned"}`. Needs the `X-SOC-Officer` header. Closing twice keeps the first outcome, except that `no_answer` can still be replaced by a later call's result. |

Pressing the button again is safe: a task is unique per (hub, client), so nothing is duplicated
and no Telegram message is sent twice. Open tasks are refreshed with the latest amounts.

## Who is found

- Clients with an approved KZT payment to the hub in the last 72 hours (`via: "hub"`).
- Clients who paid a **drop** in that window (`via: "drop"`). A drop is an account that paid the
  hub or was paid by it, and was paid by at least 2 different other senders. One ordinary payer
  of the hub is not a drop.
- Accounts of the hub and its drops are never warned. Pending, blocked and older payments are ignored.

## Priority (0–100)

Up to 60 points for the amount (300 000 ₸ and more is the maximum) plus up to 40 for how
recent the last payment is (72 h → 0). The queue sorts by it, so the largest and freshest
cases are called first.

## Messages

- Client, in the app: `GET /mobile/v1/protection/warnings` (own warnings only) returns
  `text_kk`, `text_ru`, `amount_kzt`, `call: "505"`. The same event shows up in
  `GET /mobile/v1/inbox` as `kind: "warning"`, `state: "HUB_PAYMENT_WARNING"`.
- Trusted contact, Telegram: a short warning in the contact's language (kk/ru) and the call
  centre number 505. It never contains the amount, the recipient or the client's name.

## Opt-out and limits

- A contact receives a message only if it is verified, the contact agreed, alerts are on and a
  Telegram chat is known. Switching alerts off or withdrawing consent before sending cancels
  the message (`contact_unavailable`). The callback task is still created for SOC.
- At most 20 Telegram messages per minute (worker), at most 200 clients per button press;
  the rest is reported as `not_processed` and the next press picks them up.
- A failed delivery is stored as `delivery_failed` without any provider text.

## Audit

`HUB_OUTREACH_TASK_CREATED` and `HUB_OUTREACH_TASK_CLOSED` go to the hash-chained audit log
with the client as owner and the task id as the resource.

## Deployment

Migration `0022_hub_outreach` adds `outreach_tasks` and `outreach_notices` (no changes to
existing tables). Telegram delivery runs in the existing Telegram worker, so it needs the same
`BCC_INTEGRATIONS_*` settings as the other contact alerts. Without them the tasks and in-app
warnings still work and no message is sent.
