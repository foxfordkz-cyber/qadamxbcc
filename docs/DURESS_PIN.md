# Duress PIN (silent alarm)

The client sets two PINs: a normal confirmation PIN and a duress PIN. Typing the duress
PIN confirms the transfer **exactly like a normal success** on the client's screen, while
the server quietly keeps the money.

## What the server does on a duress confirmation

1. **Same client view.** `POST /transfers/evaluate` returns the shape of an ordinary
   approved transfer: `status: "approved"`, no reasons, the normal headline, `context.duress: false`.
   The retry replay, `GET /transfers/{id}`, the wallet operation list and the balance
   all show a normal spent payment.
2. **Money is held, not paid.** Internally the transfer is `blocked` with `duress_state = held`.
   The recipient receives nothing and sees nothing.
3. **SOC incident.** A case with `category: "duress"` and `priority: "urgent"` opens
   (one per transfer, deterministic id). Officers can also read `GET /soc/duress`.
4. **Quiet Telegram alert** to the first consented trusted contact: no buttons, no amount,
   no recipient, asks them to be discreet. No contact means no alert, the case still opens.
5. **Automatic return after 60 minutes** if nobody resolves it. The transfer becomes
   `cancelled` and the balance comes back. An officer can return it earlier with
   `POST /soc/duress/{transaction_id}/return` (header `X-SOC-Officer`).
6. **Audit.** Events `DURESS_INCIDENT_OPENED`, `DURESS_ALERT_QUEUED` and
   `DURESS_AUTO_RETURNED` / `DURESS_OFFICER_RETURNED` are written to the hash-chained audit ledger.

## Endpoints for the app (Aidana)

| Call | Purpose |
| --- | --- |
| `GET /mobile/v1/protection/pin` | `{"configured": bool}`. Never says which PIN is which. |
| `PUT /mobile/v1/protection/pin` | Body `{"pin": "4821", "duress_pin": "1357"}`. 4 to 8 digits each, must differ (422 otherwise). Replaces both. |
| `POST /mobile/v1/api/transfers/evaluate` | Add `"pin": "<digits>"` next to `amount`. |

Once the client has PINs, `pin` is required on every transfer. Status codes through the gateway:

- `422` PIN missing or malformed.
- `403` wrong PIN. Five wrong PINs in a row give `429` for 15 minutes.
- `200` normal PIN or duress PIN. **The two cannot be told apart.**

The app must not show different UI for the two PINs, must not log the PIN, and must
treat a returned transfer like any other cancelled one. After the return the client sees
a normal cancellation; the alarm itself is never shown to the client.

## Properties

- PINs are stored as salted scrypt hashes, never in plain text, logs, request hashes or
  the transaction context. Validation errors do not echo the value.
- The check derives one hash and compares it with **both** stored hashes in constant time,
  whichever PIN was typed. A duress PIN never counts as a failed attempt.
- A client cannot release a duress hold: `resolve-cooling` and `cancel` answer exactly like
  they do for an ordinary approved transfer.

## Known limits

- Work done after a duress confirmation (SOC case, alert queue) happens in the same request
  as the normal flow; an observer with precise timing could in theory see a few extra
  milliseconds. It is not hidden by artificial delay.
- Client-visible surfaces that read transfers directly were masked: transfer detail,
  replay, wallet operations, activity counts, balance, protection check. Any new screen that
  reads `transactions.status` directly must use the same masking.
- A SOC officer's list of cases is not re-sorted by priority (cursor pagination is by
  time); filter on `priority == "urgent"` or use `GET /soc/duress`.
- The Android app sets the PINs under Защита and asks for one on the transfer review screen; it is not stored on the phone.
