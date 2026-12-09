# Checking a message, link or number in the Telegram bot

Forward a suspicious message to the Saq Bol bot, or send one link or phone number on its own,
and it answers in Kazakh or Russian: verdict, the words that triggered it, one action and the
bank number 505. Free text typed by hand is checked only after `/scan`.

![Offline render of the replies](screenshots/final/telegram-scam-check.gif)

The GIF is drawn by `backend/scripts/render_bot_scan_demo.py` from the real checker output.
It is **not** a Telegram screen recording: the live bot has not been exercised with this change.

## Verdicts

| Verdict | When |
|---|---|
| `danger` | A scam rule fired (`scam_check.py`), or a link or handle imitates the bank or is in the SOC registry |
| `unverified` | An unknown link, handle or phone number |
| `official` | Only bank domains, handles or 505 |
| `no_known_signals` | Plain text with no rule match. This does not mean it is safe |
| `insufficient_context` | Too short or ambiguous |

## Links and numbers

Nothing is opened or resolved. A link is official only if its host is a bank domain or a
subdomain of one. It counts as an imitation if it carries `user@` before the host, uses
non-Latin look-alike letters (punycode), contains `bcc` / `centercredit` / `bankcenter`
without being official, or is in the SOC brand inventory (Redis, 30 days). If the bot and the
mobile gateway use different Redis instances, the registry part does not match anything.

The only phone number the bot can confirm is 505. There is no registry of other numbers, so
every other number is `unverified`.

## Privacy and limits

- Test mode only: chats outside `BCC_INTEGRATIONS_TELEGRAM_ALLOWED_CHAT_IDS` get no answer.
- `bot_scan_checks` stores HMAC-SHA256 of the content and of the chat id, the verdict and the
  time. No text, number, link or chat id. Rows older than 30 days are removed.
- 5 checks per minute and 30 per hour per chat, on top of the bot's general update limit.
- Attached files are never downloaded; only their caption is read.
- Telegram keeps its own copy of the chat.

## Deployment

Migration `0025_bot_scan_checks`. The hash key is the existing
`BCC_INTEGRATIONS_SIGNING_KEY`; no new variables.
