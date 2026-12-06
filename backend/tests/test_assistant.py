from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import fakeredis
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.resources import Resources
from app.main import create_app
from app.services.assistant import (
    MAX_OUTPUT_TOKENS,
    SPEND_KEY,
    AssistantModel,
    AssistantService,
    AssistantUnavailableError,
    Completion,
    Turn,
    Usage,
    cost_nano,
    reservation_nano,
    system_prompt,
)

USAGE = Usage(
    input_tokens=40, output_tokens=120, cache_creation_input_tokens=0, cache_read_input_tokens=900
)


@dataclass
class FakeClaude:
    text: str = "Тұтқаны қойыңыз."
    stop_reason: str | None = "end_turn"
    fail: bool = False
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def complete(
        self, *, model: AssistantModel, system: str, turns: list[Turn], max_tokens: int
    ) -> Completion:
        self.calls.append({"model": model, "system": system, "turns": turns, "max": max_tokens})
        if self.fail:
            raise AssistantUnavailableError("upstream")
        return Completion(text=self.text, stop_reason=self.stop_reason, usage=USAGE)


@dataclass
class Stand:
    client: AsyncClient
    redis: fakeredis.FakeAsyncRedis
    claude: FakeClaude | None


async def stand(
    session_factory: async_sessionmaker[AsyncSession],
    claude: FakeClaude | None,
    **overrides: Any,
) -> AsyncIterator[Stand]:
    redis = fakeredis.FakeAsyncRedis()
    settings = Settings(database_url="sqlite+aiosqlite:///:memory:", **overrides)
    resources = Resources.build(settings, session_factory=session_factory, redis=redis)
    app = create_app(settings, resources)
    app.state.assistant = AssistantService(redis, settings, claude)
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        yield Stand(client, redis, claude)
    await redis.aclose()


@pytest.fixture
async def live(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[Stand]:
    async for item in stand(session_factory, FakeClaude()):
        yield item


def ask(text: str = "Маған банктен қоңырау шалып тұр", lang: str = "kk") -> dict[str, Any]:
    return {"lang": lang, "messages": [{"role": "user", "content": text}]}


async def spent(redis: fakeredis.FakeAsyncRedis) -> int:
    return int(await redis.get(SPEND_KEY) or 0)


async def test_answers_and_books_the_billed_cost(live: Stand) -> None:
    response = await live.client.post("/api/v1/assistant/chat", json=ask())

    assert response.status_code == 200
    assert response.json() == {"reply": "Тұтқаны қойыңыз."}
    assert await spent(live.redis) == cost_nano("claude-haiku-5-5", USAGE)
    assert live.claude is not None
    call = live.claude.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert call["max"] == MAX_OUTPUT_TOKENS
    assert "Answer in Kazakh" in call["system"]
    assert "505" in call["system"]


async def test_status_reports_the_configured_model(live: Stand) -> None:
    response = await live.client.get("/api/v1/assistant/status")

    assert response.json() == {"enabled": True, "model": "claude-haiku-5-5"}


async def test_without_a_key_the_assistant_is_off(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async for off in stand(session_factory, None):
        status = await off.client.get("/api/v1/assistant/status")
        chat = await off.client.post("/api/v1/assistant/chat", json=ask())

        assert status.json()["enabled"] is False
        assert chat.status_code == 503
        assert chat.json()["detail"] == "assistantUnavailable"


async def test_spend_cap_refuses_before_calling_claude(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    claude = FakeClaude()
    async for capped in stand(session_factory, claude, assistant_budget_usd=0.0001):
        response = await capped.client.post("/api/v1/assistant/chat", json=ask())

        assert response.status_code == 503
        assert response.json()["detail"] == "assistantBudgetReached"
        assert claude.calls == []
        assert await spent(capped.redis) == 0


async def test_spend_cap_counts_earlier_spend(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    claude = FakeClaude()
    async for capped in stand(session_factory, claude):
        await capped.redis.set(SPEND_KEY, 20_000_000_000 - 1000)
        response = await capped.client.post("/api/v1/assistant/chat", json=ask())

        assert response.status_code == 503
        assert claude.calls == []
        assert await spent(capped.redis) == 20_000_000_000 - 1000


async def test_failed_call_releases_the_reservation(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async for broken in stand(session_factory, FakeClaude(fail=True)):
        response = await broken.client.post("/api/v1/assistant/chat", json=ask())

        assert response.status_code == 503
        assert await spent(broken.redis) == 0


async def test_refusal_returns_safe_advice(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async for refusing in stand(session_factory, FakeClaude(text="", stop_reason="refusal")):
        response = await refusing.client.post("/api/v1/assistant/chat", json=ask(lang="ru"))

        assert response.status_code == 200
        assert "505" in response.json()["reply"]
        assert response.json()["reply"].startswith("На этот вопрос")


async def test_visitor_limit_returns_retry_after(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async for limited in stand(
        session_factory, FakeClaude(), assistant_client_messages_per_10_min=2
    ):
        headers = {"X-Saq-Visitor": "visitor-a"}
        codes = [
            (await limited.client.post("/api/v1/assistant/chat", json=ask(), headers=headers))
            for _ in range(3)
        ]
        other = await limited.client.post(
            "/api/v1/assistant/chat", json=ask(), headers={"X-Saq-Visitor": "visitor-b"}
        )

        assert [r.status_code for r in codes] == [200, 200, 429]
        assert 0 < int(codes[2].headers["Retry-After"]) <= 600
        assert other.status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {"lang": "en", "messages": [{"role": "user", "content": "hi"}]},
        {"lang": "kk", "messages": []},
        {"lang": "kk", "messages": [{"role": "assistant", "content": "hi"}]},
        {
            "lang": "kk",
            "messages": [{"role": "user", "content": "a"}, {"role": "user", "content": "b"}],
        },
        {"lang": "kk", "messages": [{"role": "user", "content": "x" * 1201}]},
        {"lang": "kk", "messages": [{"role": "user", "content": "hi", "model": "claude-x"}]},
        {"lang": "kk", "model": "claude-opus-5-5", "messages": [{"role": "user", "content": "hi"}]},
    ],
)
async def test_rejects_malformed_conversations(live: Stand, body: dict[str, Any]) -> None:
    response = await live.client.post("/api/v1/assistant/chat", json=body)

    assert response.status_code == 422
    assert await spent(live.redis) == 0


async def test_service_key_is_required_when_configured(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async for keyed in stand(session_factory, FakeClaude(), api_key="k" * 20 + "abcdefghijklmn"):
        response = await keyed.client.post("/api/v1/assistant/chat", json=ask())

        assert response.status_code == 401


def test_only_haiku_or_sonnet_and_at_most_twenty_dollars() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"assistant_model": "claude-opus-5-5"})
    with pytest.raises(ValidationError):
        Settings(assistant_budget_usd=20.01)
    assert Settings(assistant_model="claude-sonnet-5-5").assistant_model == "claude-sonnet-5-5"


def test_key_is_read_from_the_standard_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-value")
    settings = Settings()

    assert settings.anthropic_api_key is not None
    assert AssistantService.from_settings(fakeredis.FakeAsyncRedis(), settings).enabled


def test_reservation_covers_any_billed_cost() -> None:
    chars = len(system_prompt("kk")) + 1200
    for model in ("claude-haiku-5-5", "claude-sonnet-5-5"):
        worst = Usage(
            input_tokens=0, output_tokens=MAX_OUTPUT_TOKENS, cache_creation_input_tokens=chars
        )
        assert reservation_nano(model, chars, MAX_OUTPUT_TOKENS) >= cost_nano(model, worst)


def test_sonnet_costs_twenty_times_haiku() -> None:
    usage = Usage(input_tokens=1000, output_tokens=1000)

    assert cost_nano("claude-haiku-5-5", usage) == 600_000
    assert cost_nano("claude-sonnet-5-5", usage) == 12_000_000
