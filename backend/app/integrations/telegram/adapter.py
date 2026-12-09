import uuid
from typing import Protocol, runtime_checkable

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.integrations.telegram.templates import BUTTONS


class DeliveryError(Exception):
    """Sanitized delivery failure; ambiguous failures must not be automatically retried."""


class DeliveryNotAttemptedError(DeliveryError):
    """Local preflight refused the send before contacting Telegram; still terminal."""


class RejectedDeliveryError(DeliveryError):
    """Explicit flood-control rejection: Telegram did not accept the send request."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("telegram_rate_limited")
        self.retry_after = retry_after


class TelegramAdapter(Protocol):
    async def send(
        self, chat_id: int, text: str, notification_id: uuid.UUID, language: str
    ) -> str: ...


@runtime_checkable
class ApprovalAdapter(Protocol):
    async def send_approval(
        self, chat_id: int, text: str, notification_id: uuid.UUID, language: str
    ) -> str: ...


@runtime_checkable
class ChoiceAdapter(Protocol):
    async def send_choice(
        self,
        chat_id: int,
        text: str,
        notification_id: uuid.UUID,
        buttons: list[tuple[str, str]],
    ) -> str: ...


class AiogramTelegramAdapter:
    def __init__(self, bot: Bot, allowed_chat_ids: list[int]) -> None:
        self.bot = bot
        self.allowed = frozenset(allowed_chat_ids)

    async def send_choice(
        self,
        chat_id: int,
        text: str,
        notification_id: uuid.UUID,
        buttons: list[tuple[str, str]],
    ) -> str:
        if chat_id not in self.allowed:
            raise DeliveryNotAttemptedError("recipient_not_allowlisted")
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=label, callback_data=data) for label, data in buttons]
            ]
        )
        try:
            message = await self.bot.send_message(
                chat_id, text, reply_markup=keyboard if buttons else None
            )
            return str(message.message_id)
        except TelegramRetryAfter as exc:
            raise RejectedDeliveryError(exc.retry_after) from None
        except TelegramAPIError as exc:
            raise DeliveryError("telegram_api_error") from exc

    async def send_approval(
        self, chat_id: int, text: str, notification_id: uuid.UUID, language: str
    ) -> str:
        return await self.send(chat_id, text, notification_id, language, approval=True)

    async def send(
        self,
        chat_id: int,
        text: str,
        notification_id: uuid.UUID,
        language: str,
        *,
        approval: bool = False,
    ) -> str:
        if chat_id not in self.allowed:
            raise DeliveryNotAttemptedError("recipient_not_allowlisted")
        ack, suspect = BUTTONS[language]
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=(
                            "Подтверждаю этот перевод"
                            if language == "ru"
                            else "Осы аударымды растаймын"
                        )
                        if approval
                        else ack,
                        callback_data=f"{'approve' if approval else 'ack'}:{notification_id}",
                    ),
                    InlineKeyboardButton(text=suspect, callback_data=f"suspect:{notification_id}"),
                ]
            ]
        )
        try:
            message = await self.bot.send_message(chat_id, text, reply_markup=keyboard)
            return str(message.message_id)
        except TelegramRetryAfter as exc:
            raise RejectedDeliveryError(exc.retry_after) from None
        except TelegramAPIError as exc:
            raise DeliveryError("telegram_api_error") from exc
