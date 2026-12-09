# Family rules for the trusted circle

| Rule | Behaviour |
|---|---|
| Up to 5 people | The sixth invitation returns `409 contact_limit_reached` |
| Approval chain | The client approves the first person in the app. A later one stays `CONTACT_PENDING_CONSENT` after their own consent until a verified person taps «Одобряю» in Telegram (24 h). «Отказать» removes the newcomer. A chat that is already trusted needs no second approval |
| Phone match | If the invitation was created with `phone`, the bot asks the invitee to share their own Telegram contact. A forwarded card is ignored; a different number cancels the invitation. Only a keyed hash of the number is stored |
| Removal | `DELETE /api/v1/trusted-contacts/{id}` by the client sets `revoke_at` 24 h ahead (the shared guardian delay, `POST .../{id}/keep` cancels it); that person and the others are warned. A person withdrawing their own consent is removed at once |
| One «scam» is enough | For a second-confirmation hold the other trusted people also get an alert. Any «suspicion» answer makes the confirmation `suspicious` and the transfer cannot be confirmed |
| Code word | `GET/PUT/DELETE /mobile/v1/protection/code-word` stores only a hint. The word is never sent to us. `/codeword` in the bot reminds to ask the caller for it, and the message check adds the reminder when a «relative» asks for money |

## What the app still has to do

- Send `phone` when inviting. Without it there is no phone check.
- Show `revoke_at` («will be removed at …») and the code-word setting.

## Limits

- The hint is shown by the bot only in a chat listed for the client in
  `BCC_INTEGRATIONS_FAMILY_OWNER_CHATS`; elsewhere the reminder is generic.
- Turning a person's notifications off is still immediate: the 24 h delay covers removal only.
- There is no button to cancel a scheduled removal.
- Not exercised against the live Telegram API.

Migration: `0026_family_rules`.
