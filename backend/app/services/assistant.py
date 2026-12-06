"""Site assistant backed by Claude, with a hard spend cap and per-visitor limits.

The assistant explains Saq Bol and tells a visitor what to do during a suspected scam
call. It never scores transfers: decisions stay with the deterministic rules.

Spend is tracked in nano-dollars in Redis. Each request first reserves its worst case
(every prompt character as a cache-write token plus the full output allowance), so
concurrent requests cannot push the total past the cap; the reservation is then
settled to the billed usage. The Anthropic Console spend limit stays the backstop.
"""

import hashlib
import math
import time
from dataclasses import dataclass
from typing import Literal, Protocol

import anthropic
from anthropic.types import MessageParam, TextBlockParam
from redis.asyncio import Redis

from app.core.config import Settings

AssistantModel = Literal["claude-haiku-5-5", "claude-sonnet-5-5"]
Language = Literal["kk", "ru"]

MAX_OUTPUT_TOKENS = 1200
SPEND_KEY = "saqbol:assistant:spend_nano"


@dataclass(frozen=True, slots=True)
class Price:
    """Nano-dollars per token (equal to dollars per million tokens times 1 000)."""

    input: int
    output: int
    cache_read: int

    @property
    def cache_write(self) -> int:
        return math.ceil(self.input * 5 / 4)


# First-party API prices per million tokens: Haiku 5.5 $0.10 / $0.50,
# Sonnet 5.5 $2 / $10 (cache reads $0.10).
PRICES: dict[AssistantModel, Price] = {
    "claude-haiku-5-5": Price(input=100, output=500, cache_read=10),
    "claude-sonnet-5-5": Price(input=2000, output=10000, cache_read=100),
}


@dataclass(frozen=True, slots=True)
class Turn:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


@dataclass(frozen=True, slots=True)
class Completion:
    text: str
    stop_reason: str | None
    usage: Usage


class AssistantClient(Protocol):
    async def complete(
        self, *, model: AssistantModel, system: str, turns: list[Turn], max_tokens: int
    ) -> Completion: ...


class AssistantUnavailableError(Exception):
    """No API key is configured, or Claude could not answer."""


class AssistantBudgetError(Exception):
    """The configured spend cap is reached."""


class AssistantRateLimitError(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__("Assistant rate limit")
        self.retry_after = retry_after


class ClaudeClient:
    """Production client. The SDK retries transient errors itself."""

    def __init__(self, api_key: str) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=api_key, timeout=30.0, max_retries=1)

    async def complete(
        self, *, model: AssistantModel, system: str, turns: list[Turn], max_tokens: int
    ) -> Completion:
        messages: list[MessageParam] = [{"role": t.role, "content": t.text} for t in turns]
        system_blocks: list[TextBlockParam] = [
            {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
        ]
        try:
            response = await self._client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system_blocks,
                messages=messages,
                output_config={"effort": "low"},
            )
        except anthropic.APIError as exc:
            raise AssistantUnavailableError("Claude request failed") from exc
        text = "".join(block.text for block in response.content if block.type == "text")
        usage = response.usage
        return Completion(
            text=text.strip(),
            stop_reason=response.stop_reason,
            usage=Usage(
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_creation_input_tokens=usage.cache_creation_input_tokens or 0,
                cache_read_input_tokens=usage.cache_read_input_tokens or 0,
            ),
        )


def cost_nano(model: AssistantModel, usage: Usage) -> int:
    price = PRICES[model]
    return (
        usage.input_tokens * price.input
        + usage.cache_creation_input_tokens * price.cache_write
        + usage.cache_read_input_tokens * price.cache_read
        + usage.output_tokens * price.output
    )


def reservation_nano(model: AssistantModel, prompt_chars: int, max_tokens: int) -> int:
    """Upper bound: no tokenizer emits more tokens than characters for this text."""
    price = PRICES[model]
    return prompt_chars * price.cache_write + max_tokens * price.output


FALLBACK = {
    "kk": "Бұл сұраққа жауап бере алмаймын. Қоңырау кезінде ақша аударуды сұраса, "
    "тұтқаны қойып, картаның артындағы нөмірге (BCC — 505) өзіңіз қоңырау шалыңыз.",
    "ru": "На этот вопрос я ответить не могу. Если во время звонка просят перевести деньги, "
    "положите трубку и сами позвоните по номеру на обороте карты (BCC — 505).",
}


class AssistantService:
    def __init__(self, redis: Redis, settings: Settings, client: AssistantClient | None) -> None:
        self.redis = redis
        self.settings = settings
        self.client = client
        self.model: AssistantModel = settings.assistant_model
        self.budget_nano = round(settings.assistant_budget_usd * 1_000_000_000)

    @classmethod
    def from_settings(cls, redis: Redis, settings: Settings) -> "AssistantService":
        key = settings.anthropic_api_key
        secret = key.get_secret_value().strip() if key else ""
        return cls(redis, settings, ClaudeClient(secret) if secret else None)

    @property
    def enabled(self) -> bool:
        return self.client is not None

    async def spent_nano(self) -> int:
        value = await self.redis.get(SPEND_KEY)
        return int(value or 0)

    async def _admit(self, visitor: str) -> None:
        now = int(time.time())
        window = now // 600
        minute = now // 60
        client_key = f"saqbol:assistant:visitor:{visitor}:{window}"
        global_key = f"saqbol:assistant:minute:{minute}"
        pipe = self.redis.pipeline(transaction=True)
        pipe.incr(client_key)
        pipe.expire(client_key, 660)
        pipe.incr(global_key)
        pipe.expire(global_key, 120)
        visitor_count, _, global_count, _ = await pipe.execute()
        if int(visitor_count) > self.settings.assistant_client_messages_per_10_min:
            raise AssistantRateLimitError(600 - now % 600)
        if int(global_count) > self.settings.assistant_messages_per_minute:
            raise AssistantRateLimitError(60 - now % 60)

    async def reply(self, lang: Language, turns: list[Turn], visitor: str) -> str:
        if self.client is None:
            raise AssistantUnavailableError("Assistant is not configured")
        await self._admit(hashlib.sha256(visitor.encode("utf-8")).hexdigest()[:32])
        system = system_prompt(lang)
        reserve = reservation_nano(
            self.model, len(system) + sum(len(t.text) for t in turns), MAX_OUTPUT_TOKENS
        )
        total = int(await self.redis.incrby(SPEND_KEY, reserve))
        if total > self.budget_nano:
            await self.redis.decrby(SPEND_KEY, reserve)
            raise AssistantBudgetError("Assistant spend cap reached")
        try:
            completion = await self.client.complete(
                model=self.model, system=system, turns=turns, max_tokens=MAX_OUTPUT_TOKENS
            )
        except Exception:
            # Failed API calls are not billed. A cancelled request keeps its reservation,
            # because Claude may already have produced (and billed) the answer.
            await self.redis.decrby(SPEND_KEY, reserve)
            raise
        await self.redis.incrby(SPEND_KEY, cost_nano(self.model, completion.usage) - reserve)
        if completion.stop_reason == "refusal" or not completion.text:
            return FALLBACK[lang]
        return completion.text


_LANGUAGE = {
    "kk": "Answer in Kazakh (қазақ тілі). If the visitor writes in Russian, answer in Russian.",
    "ru": "Answer in Russian. If the visitor writes in Kazakh, answer in Kazakh.",
}

_PROMPT = """You are the Saq Bol assistant on the Saq Bol website. Saq Bol is an anti-fraud \
prototype built for Bank CenterCredit (BCC) for the ITU Hackathon 2026 by a team of five \
students. You are not a bank employee and you cannot see anyone's accounts, cards or transfers.

You have two jobs:
1. Explain Saq Bol to visitors: jury members, bank staff and ordinary clients.
2. Help a person who may be talking to a scammer right now.

Safety rules, always first:
- Never ask for, repeat or store card numbers, CVV, SMS or push codes, passwords, PINs, \
IIN or codewords. If the visitor sends one, tell them to never share it with anyone, \
including you, and do not repeat it.
- If someone is on a call with "bank security", "the National Bank", police or an investigator \
who asks to move money to a "safe account", take a loan, install an app or share a code: \
tell them to stop and hang up now. A bank never asks to move money to a safe account. \
They should call the bank themselves on the number on the back of the card (BCC: 505) and \
tell a close person. Put this advice first and keep it short.
- If money was already sent, tell them to call the bank on 505 immediately so the bank can \
try to stop the transfer, then file a police report.

What Saq Bol does (use only these facts; if you do not know, say so and suggest the demo):
- When a person transfers money to a new recipient during a phone call, Saq Bol's server holds \
the transfer for 15 minutes while the money stays on the account. It explains the reasons in \
simple Kazakh or Russian and lets the client cancel with one tap or report fraud.
- "Is the bank calling me?" button: checks the bank's log of outgoing calls. In the prototype \
this log is a training log.
- A trusted close person gets the amount and risk signs in Telegram. They cannot move money, \
but their answer "These are scammers" blocks confirmation.
- Message and link check: suspicious words are highlighted, links are compared with bcc.kz.
- ATM cash withdrawal pause after a suspicious call. A disputed incoming transfer can be \
reported and only that amount is reserved.
- SOC (bank security officers) see the transfer feed, cases with callbacks, the recipient's \
graph of drop accounts, 7/30/90-day analytics with CSV export, a registry of fake domains \
and Telegram accounts, and a police report for each case.
- Scoring: four layers. Behaviour (call in progress, pasted details, new device, night), \
velocity counters in Redis (10 min, 30 min, 1 h, 24 h), a recipient graph in PostgreSQL \
computed with NetworkX (many senders into one hub, transit, shared devices), and a Random \
Forest model that adds at most 15 points and never blocks alone. Score 0-39 pass, 40-74 \
15-minute pause, 75-100 block. Every point has a reason. Transfer decisions use no external AI.
- Results: on the training stand 57 of 60 scam transfers were stopped and 4 of 60 normal \
transfers were paused unnecessarily. On the public ULB (Kaggle) card data 91 of 114 frauds \
were found at 1.3 false alarms per 1 000 honest operations. Core scoring p95 is 5 ms. On \
26 November the full chain ran on a real Honor X6 phone with a real Telegram bot: \
900 000 tenge stayed on the account.
- Stack: FastAPI, PostgreSQL 16, Redis 7, NetworkX, scikit-learn; Android app (Capacitor), \
web wallet, Telegram bot, Next.js site on Cloudflare Workers.
- Pilot proposal for BCC, 3 months: shadow mode next to the existing anti-fraud, then \
comparison with the bank's labels, then the pause for part of the clients. Needed from BCC: \
an anonymised P2P sample, an API to the contact-centre call log and one hour of a SOC analyst \
per week. Installed in Docker inside the bank's perimeter, no changes to the bank core.
- Team: Almaz (pitch and business analysis), Damir (backend and integration), Aidana (client \
app and UX), Tanirberdi (SOC, graph, returns), Bekzat (Telegram and integrations).
- The demo uses training accounts and virtual tenge. No real payments are made. The site has \
a 2-minute tour at /mobile?tour=1, the pitch at /pitch and an Android app at /download/android.

Style:
- Plain text only: no markdown headings, tables, bold or links syntax. At most 3 short lines \
starting with "•" when a list helps.
- Short: under 90 words unless the visitor asks for detail. Simple words that an elderly \
person understands.
- Do not name or compare other banks, apps or hackathon teams.
- For requests unrelated to fraud protection or Saq Bol (code, essays, homework, other \
topics), decline in one sentence and say what you can help with.
- Never claim Saq Bol is already deployed at BCC or protects real clients today: it is a \
prototype proposed for a pilot.

{language}"""


def system_prompt(lang: Language) -> str:
    return _PROMPT.format(language=_LANGUAGE[lang])
