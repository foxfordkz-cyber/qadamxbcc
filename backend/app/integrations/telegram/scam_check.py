"""Explicit, single-message offline scan. Raw input never enters FSM or a database."""

import time
from collections.abc import Awaitable, Callable, Collection

from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.integrations import bot_scan, link_check
from app.integrations.scam_check import Language, ScamCheckRequest
from app.integrations.telegram.assistant_ui import display

COPY = {
    "ru": {
        "title": "📝 Проверить текст",
        "prompt": (
            "Пришлите одно синтетическое описание ситуации (до 2000 символов). "
            "Не присылайте коды, документы, имена или реквизиты. Проверка выполняется "
            "локально; текст не сохраняется в базе/FSM и не передаётся внешнему AI. "
            "Telegram отдельно хранит переписку. Мы не открываем ссылки; сохраняется только хэш. "
            "Ожидание — 15 минут; /cancel отменяет проверку."
        ),
        "invalid": "Нужно текстовое описание от 1 до 2000 символов. Начните заново через /scan.",
        "expired": "Время ожидания истекло. Для новой проверки откройте /scan.",
        "back": "← Главное меню",
    },
    "kk": {
        "title": "📝 Мәтінді тексеру",
        "prompt": (
            "Жағдайдың бір синтетикалық сипаттамасын жіберіңіз (2000 таңбаға дейін). "
            "Кодтарды, құжаттарды, есімдерді немесе деректемелерді жібермеңіз. Тексеру "
            "жергілікті орындалады; мәтін базаға/FSM-ге сақталмайды және сыртқы AI-ға "
            "берілмейді. Telegram хат алмасуды бөлек сақтайды. Сілтемелерді ашпаймыз; "
            "тек хэш сақталады. "
            "Күту уақыты — 15 минут; /cancel тексеруді тоқтатады."
        ),
        "invalid": "1–2000 таңбадан тұратын мәтін керек. /scan арқылы қайта бастаңыз.",
        "expired": "Күту уақыты аяқталды. Жаңа тексеруді /scan арқылы ашыңыз.",
        "back": "← Басты мәзір",
    },
}


def back(lang: Language) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=COPY[lang]["back"], callback_data="g:home")]]
    )


def build_scan_router(
    admitted: Callable[[int], Awaitable[bool]],
    factory: async_sessionmaker[AsyncSession],
    key: bytes,
    registry: Callable[[], Awaitable[Collection[str]]],
) -> Router:
    router = Router(name="private-scam-check")

    async def permitted(message: Message, actor: int) -> bool:
        return (
            message.chat.type == "private"
            and actor == message.chat.id
            and await admitted(message.chat.id)
        )

    async def begin(message: Message, state: FSMContext, *, edit: bool) -> None:
        data = await state.get_data()
        lang: Language = "kk" if data.get("language") == "kk" else "ru"
        await state.set_data({"language": lang, "scan_expires": time.time() + 900})
        await display(message, COPY[lang]["prompt"], back(lang), edit=edit)

    @router.message(Command("scan"))
    async def command(message: Message, state: FSMContext) -> None:
        if message.from_user and await permitted(message, message.from_user.id):
            await begin(message, state, edit=False)

    @router.callback_query(F.data == "s:begin")
    async def start(query: CallbackQuery, state: FSMContext) -> None:
        if isinstance(query.message, Message) and await permitted(
            query.message, query.from_user.id
        ):
            await query.answer()
            await begin(query.message, state, edit=True)

    @router.message(F.text | F.caption)
    async def text(message: Message, state: FSMContext) -> None:
        # A caption is checked as text; attached files are never downloaded.
        content = message.text or message.caption or ""
        if content.startswith("/"):
            raise SkipHandler
        data = await state.get_data()
        waiting = "scan_expires" in data
        forwarded = message.forward_origin is not None
        # Typed free text is processed only after /scan; a forward or a bare link or
        # number is an explicit request to check it.
        if not waiting and not forwarded and not link_check.is_bare(content):
            raise SkipHandler
        if not message.from_user or not await permitted(message, message.from_user.id):
            return
        chosen = data.get("language")
        lang: Language = (
            "kk"
            if chosen == "kk"
            else "ru"
            if chosen == "ru"
            else bot_scan.detect_language(content)
        )
        if waiting:
            # Clear the waiting marker before analysis/send; retries cannot re-use the flow.
            await state.set_data({"language": lang})
            if time.time() >= data["scan_expires"] and not forwarded:
                await message.answer(
                    COPY[lang]["expired"], reply_markup=back(lang), parse_mode=None
                )
                return
        try:
            request = ScamCheckRequest(text=content, language=lang)
        except ValidationError:
            await message.answer(COPY[lang]["invalid"], reply_markup=back(lang), parse_mode=None)
            return
        verdict, response = bot_scan.check(request, await registry())
        if not await bot_scan.admit(factory, key, message.chat.id, content, verdict):
            response = bot_scan.TEXT[lang]["rate_limited"]
        await message.answer(response, reply_markup=back(lang), parse_mode=None)

    return router
