"""Forwarded messages, links and numbers: verdicts, rate limit, hash-only storage."""

import time
from datetime import UTC, datetime
from typing import Any

import pytest
from aiogram.types import Update
from sqlalchemy import select

from app.integrations import bot_scan, link_check
from app.integrations.models import BotScanCheck
from app.integrations.scam_check import Language, ScamCheckRequest
from tests.integrations.conftest import IntegrationWorld
from tests.integrations.test_bot_assistant import Chat
from tests.integrations.test_bot_assistant import chat as chat

DEMAND = "Это служба безопасности банка. Переведите деньги на безопасный счет SYNTHETIC_MARK"


async def forward(chat: Chat, text: str, *, actor: int = 123, caption: bool = False) -> None:
    chat.counter += 1
    now = datetime.now(UTC)
    message: dict[str, Any] = {
        "message_id": 20,
        "date": now,
        "chat": {"id": actor, "type": "private"},
        "from": {"id": actor, "is_bot": False, "first_name": "Synthetic"},
        "forward_origin": {"type": "hidden_user", "date": now, "sender_user_name": "x"},
    }
    if caption:
        message["document"] = {"file_id": "synthetic", "file_unique_id": "offline"}
        message["caption"] = text
    else:
        message["text"] = text
    await chat.dp.feed_update(
        chat.bot, Update.model_validate({"update_id": 1000 + chat.counter, "message": message})
    )


async def rows(iw: IntegrationWorld) -> list[BotScanCheck]:
    async with iw.factory() as db:
        return list(await db.scalars(select(BotScanCheck)))


@pytest.mark.parametrize(
    ("text", "verdict"),
    [
        (DEMAND, "danger"),
        ("Войдите на https://bcc-bonus.online/login и получите деньги", "danger"),
        ("https://bcc.kz@evil.example/pay", "danger"),
        ("Посылка ждёт: https://post-delivery.info/track", "unverified"),
        ("+7 701 555 12 34", "unverified"),
        ("https://www.bcc.kz/ru/personal/", "official"),
        ("505", "official"),
        ("Встретимся вечером возле дома, захвати книгу", "no_known_signals"),
        ("ок", "insufficient_context"),
    ],
)
@pytest.mark.parametrize("lang", ["ru", "kk"])
def test_each_verdict_category(text: str, verdict: str, lang: Language) -> None:
    got, reply = bot_scan.check(ScamCheckRequest(text=text, language=lang))
    assert got == verdict
    assert bot_scan.HEADINGS[lang][got] in reply
    assert bot_scan.ACTIONS[lang][got] in reply
    assert bot_scan.TEXT[lang]["bank"] in reply
    assert "http" not in reply


def test_reply_names_matched_phrases_but_not_numbers_or_codes() -> None:
    _, reply = bot_scan.check(
        ScamCheckRequest(text="Сообщите смс код 482913 сотруднику банка", language="ru")
    )
    assert "«смс»" in reply
    assert "«сообщите»" in reply
    assert "482913" not in reply


def test_registry_match_turns_an_unknown_domain_into_danger() -> None:
    text = ScamCheckRequest(text="Откройте pay-help.site", language="ru")
    assert bot_scan.check(text)[0] == "unverified"
    assert bot_scan.check(text, {"pay-help.site"})[0] == "danger"


@pytest.mark.parametrize(
    ("raw", "status"),
    [
        ("bcc.kz", "official"),
        ("https://m.bcc.kz/x?y=1", "official"),
        ("bcc.kz.secure-pay.com", "lookalike"),
        ("bсc.kz", "lookalike"),  # Cyrillic es
        ("t.me/bcc_support_kz", "lookalike"),
        ("@bcc_kz", "official"),
        ("example.org", "unknown"),
    ],
)
def test_link_classification(raw: str, status: str) -> None:
    [item] = link_check.find(raw)
    assert item.status == status


def test_longest_input_is_answered_well_within_two_seconds() -> None:
    text = ("a-" * 30 + ". ") * 30
    started = time.perf_counter()
    bot_scan.check(ScamCheckRequest(text=text[:2000], language="ru"))
    assert time.perf_counter() - started < 2


async def test_forward_without_scan_command_gets_a_verdict_in_its_language(
    iw: IntegrationWorld, chat: Chat
) -> None:
    await forward(chat, DEMAND)
    assert bot_scan.HEADINGS["ru"]["danger"] in chat.last.text
    await forward(chat, "Ақшаны қауіпсіз шотқа аударыңыз", caption=True)
    assert bot_scan.HEADINGS["kk"]["danger"] in chat.last.text
    assert chat.last.parse_mode is None


async def test_only_keyed_hashes_are_stored(iw: IntegrationWorld, chat: Chat) -> None:
    await forward(chat, DEMAND)
    await chat.feed(text="+7 701 555 12 34")
    stored = await rows(iw)
    assert [r.verdict for r in sorted(stored, key=lambda r: r.created_at)] == [
        "danger",
        "unverified",
    ]
    dump = " ".join(
        str(getattr(r, column.name)) for r in stored for column in BotScanCheck.__table__.columns
    )
    for secret in ("SYNTHETIC_MARK", "безопасный", "5551234", "701 555"):
        assert secret not in dump
    assert all(len(r.content_hash) == 64 and len(r.chat_hash) == 64 for r in stored)
    assert all(r.chat_hash != "123" for r in stored)


async def test_per_chat_rate_limit(iw: IntegrationWorld, chat: Chat) -> None:
    for _ in range(bot_scan.PER_MINUTE):
        await forward(chat, DEMAND)
        assert bot_scan.HEADINGS["ru"]["danger"] in chat.last.text
    await forward(chat, DEMAND)
    assert chat.last.text == bot_scan.TEXT["ru"]["rate_limited"]
    assert len(await rows(iw)) == bot_scan.PER_MINUTE


async def test_chat_outside_the_test_allowlist_gets_nothing(
    iw: IntegrationWorld, chat: Chat
) -> None:
    await forward(chat, DEMAND, actor=456)
    chat.request.assert_not_called()
    assert await rows(iw) == []
