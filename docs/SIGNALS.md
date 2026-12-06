# Risk signals: credit, remote access and the client's own rules

Three behavioural signals and two client controls. All numbers live in
`backend/app/services/antifraud.py`; this page says why they are what they are.

Scale: a score of **40** or more holds the transfer (cooling-off), **75** or more
blocks it. Behavioural signals alone are capped at **74**, so none of the signals
below can block a transfer by itself. They can only hold it, and only a recipient-side
mule signal can take it to a block.

## Signals

| Code | Weight | When it fires |
| --- | --- | --- |
| `LOAN_LAST_24H` | 25 | The client took a consumer loan or a card limit increase in the 24 h before this transfer, and the transfer is ≥ 100 000 ₸. |
| `REMOTE_ACCESS_APP` | 30 / 40 | The app reports AnyDesk, RustDesk, TeamViewer or QuickSupport installed (30), or a screen share / remote session is active right now (40). |
| `CLIENT_RULE_BREACH` | 40 | The transfer breaks a rule the client set: more than their limit to a new recipient, or a transfer at night while night transfers are off. |

### Why these weights

- **`LOAN_LAST_24H` = 25.** A fresh loan is common and innocent (a purchase, a renovation).
  It is also the core of the "take a loan, send it to the caller" script. On its own it
  must not hold anyone, so it stays under 40. Together with a new recipient (+10) it
  reaches 35, and with any further signal (night, new device, a call) the transfer is held.
  The 100 000 ₸ floor keeps small everyday payments after a loan out of the signal.
- **`REMOTE_ACCESS_APP` = 30 installed, 40 live.** Banks do not ask clients to install a
  remote-control app, and a scammer who operates the banking app through one does not need
  the client to type anything. An installed app can be old and harmless, so it weighs
  less than the hold line (30 + new recipient 10 = 40, which holds). A live screen share
  during a transfer is direct evidence of a second person watching, so it reaches the
  hold line alone (40).
- **`CLIENT_RULE_BREACH` = 40.** The client asked for this protection themselves. A
  transfer that breaks the rule is held without any other evidence: the client's word
  outranks a model, and the hold costs them one confirmation. It does not block, because
  the client may be doing something legitimate and can finish the transfer.

All three are `behavioral` layer, so each is covered by the 74-point cap and by the
hold-never-blocks rule above. Every reason has Kazakh and Russian text in
`backend/app/services/explain.py`.

### Inputs

- `context.remote_access_apps`: list of `anydesk`, `rustdesk`, `teamviewer`,
  `quicksupport` (at most 4). Any other value is rejected with 422, so a typo cannot
  silently switch the signal off.
- `context.screen_share_active`: strict boolean.
- Loans and rules are **server evidence**: they are read from the database under the
  sender lock and are not accepted from the request. A client cannot send "no loan".
- On release of a hold the engine re-evaluates with the app's original answers, loans as
  of the original transfer time, and the client's rules as they are now.

## Client controls (for the app)

Tightening a protection takes effect **at once**. Relaxing it takes effect after
**24 hours**. Someone holding an unlocked phone for a few minutes cannot switch the
protection off and use it. Asking for a looser value again overrides the pending one;
tightening cancels a pending relaxation.

### Rules

`GET /mobile/v1/protection/rules`

```json
{
  "max_new_recipient_kzt": "50000.00",
  "night_transfers_off": true,
  "relax_delay_hours": 24,
  "pending": [
    {"field": "night_transfers_off", "value": false, "effective_at": "2026-12-07T10:00:00+00:00"}
  ]
}
```

`POST /mobile/v1/protection/rules`. Send only the fields to change.

- `max_new_recipient_kzt`: a positive amount with at most 2 decimals; `null` removes the
  limit (a relaxation, so it waits 24 h).
- `night_transfers_off`: `true` is instant, `false` waits 24 h.
- An empty body is 422 `no_change`.

### Credit lock

`GET /mobile/v1/protection/credit-lock` returns `{"enabled": bool, "disable_at": iso|null}`.

`POST /mobile/v1/protection/credit-lock` with `{"action": "enable" | "disable"}`.
Enabling is instant. Disabling sets `disable_at` to now + 24 h; the lock **still holds**
until then. Enabling again cancels the pending turn-off.

### Loan simulator

There is no real lender. These endpoints only record a synthetic loan so the signal can
be demonstrated; no money moves.

- `GET /mobile/v1/credit/loans` returns `{"credit_lock": {...}, "loans": [...]}`.
- `POST /mobile/v1/credit/loans` with `{"kind": "consumer_loan" | "limit_increase",
  "amount_kzt": "500000"}` returns 201. While the credit lock holds it returns
  **409 `credit_locked`**.

All endpoints need a client session; other roles get 403.

## Tests

`backend/tests/test_client_rules.py`: each signal and its weight; a loan older than 24 h
and a small transfer do not fire; unknown remote-app names are refused; both rule kinds;
tightening is instant, relaxing waits (checked at 23 h and 25 h); tightening cancels a
pending relaxation; the credit lock refuses loans, keeps holding during the turn-off
delay, releases after 24 h and is restored by enabling again.

## Not covered

- The Android app does not send `remote_access_apps` or `screen_share_active` yet; the
  fields are optional and default to "none". Detecting installed apps needs a package
  query permission on the phone, which is an app change.
- The loan simulator is synthetic. A real lender integration would have to report loans
  into the same table.
