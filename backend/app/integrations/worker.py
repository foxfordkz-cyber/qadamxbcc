"""Separate process for bounded advisory orchestration and Telegram delivery."""

import argparse
import asyncio
import logging
import time

from aiogram import Bot
from redis.asyncio import Redis

from app.core.config import get_settings
from app.db.session import build_engine, build_session_factory
from app.integrations.cases.service import expire_cases
from app.integrations.config import get_integration_settings
from app.integrations.guardian_reports import expire_reports
from app.integrations.nbk_mock.adapter import MockGatewayAdapter
from app.integrations.nbk_mock.client import GatewayClient
from app.integrations.observability import HEARTBEAT, configure_logging
from app.integrations.orchestrator import process_one
from app.integrations.telegram import jury
from app.integrations.telegram.adapter import AiogramTelegramAdapter, TelegramAdapter
from app.integrations.telegram.fake_adapter import FakeTelegramAdapter
from app.integrations.telegram.family import deliver_family
from app.integrations.telegram.worker import deliver_contact_change, deliver_one, settle_contacts

CONTACT_CADENCE_SECONDS = 5
JURY_CADENCE_SECONDS = 1


async def run(*, once: bool = False, check_health: bool = False) -> None:
    cfg = get_integration_settings()
    if not cfg.enabled:
        return
    core = get_settings()
    redis: Redis = Redis.from_url(core.redis_url, socket_timeout=2, socket_connect_timeout=2)
    if check_health:
        try:
            if not await redis.get(HEARTBEAT):
                raise SystemExit(1)
        finally:
            await redis.aclose()
        return
    configure_logging()
    logger = logging.getLogger("bcc.integrations")
    engine = build_engine(core.database_url)
    factory = build_session_factory(engine)
    bot = Bot(cfg.telegram_token.get_secret_value()) if cfg.telegram_mode == "test" else None
    adapter: TelegramAdapter = (
        AiogramTelegramAdapter(bot, cfg.telegram_allowed_chat_ids) if bot else FakeTelegramAdapter()
    )
    client = GatewayClient(MockGatewayAdapter(), timeout=cfg.gateway_timeout_seconds)
    last_cleanup = 0.0
    last_contacts = 0.0
    last_jury = 0.0
    burst = 0
    try:
        while True:
            worked = False
            try:
                async with asyncio.timeout(15):
                    if time.monotonic() - last_cleanup >= 60:
                        async with factory() as session:
                            await expire_reports(session)
                            await expire_cases(session)
                        last_cleanup = time.monotonic()
                    noticed = False
                    # Pending guardian changes are rare: a slow cadence keeps rooms that share
                    # one SQLite connection responsive; reads apply due changes themselves.
                    if time.monotonic() - last_contacts >= CONTACT_CADENCE_SECONDS:
                        await settle_contacts(factory)
                        noticed = await deliver_contact_change(factory, adapter, cfg)
                        last_contacts = time.monotonic()
                    if time.monotonic() - last_jury >= JURY_CADENCE_SECONDS:
                        if isinstance(adapter, AiogramTelegramAdapter):
                            adapter.jury_chats = frozenset(await jury.delivery_chats(factory))
                        await jury.sweep(factory, cfg)
                        last_jury = time.monotonic()
                    processed = await process_one(factory, redis, cfg, client)
                    delivered = await deliver_one(factory, adapter, cfg)
                    asked = await deliver_family(factory, adapter, cfg)
                    worked = processed or delivered or noticed or asked
                    await redis.set(HEARTBEAT, "ok", ex=30)
            except Exception:
                logger.warning(
                    "worker dependency failure", extra={"event_code": "WORKER_DEPENDENCY_ERROR"}
                )
                if once:
                    raise SystemExit(1) from None
            if once:
                break
            burst = burst + 1 if worked else 0
            # Bounded fake/demo drain; real Telegram retains its previous pacing.
            delay = 0.01 if worked and burst < 10 and cfg.telegram_mode != "test" else 0.5
            if burst >= 10:
                burst = 0
            await asyncio.sleep(delay)
    finally:
        if bot:
            await bot.session.close()
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--health", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(once=args.once, check_health=args.health))
