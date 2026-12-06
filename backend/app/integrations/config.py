from functools import lru_cache
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class IntegrationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BCC_INTEGRATIONS_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    enabled: bool = False
    environment: Literal["local", "test"] = "local"
    signing_key: SecretStr = SecretStr("")
    telegram_mode: Literal["disabled", "fake", "test"] = "fake"
    telegram_token: SecretStr = SecretStr("")
    telegram_allowed_chat_ids: list[int] = Field(default_factory=list)
    circle_web_owners: dict[int, UUID] = Field(default_factory=dict, repr=False)
    family_owner_chats: dict[UUID, Annotated[int, Field(gt=0, le=2**52)]] = Field(
        default_factory=dict, repr=False
    )
    invitation_ttl_seconds: int = Field(600, ge=60, le=900)
    adapter_timeout_seconds: float = Field(2.0, gt=0, le=5)
    rate_limit_per_minute: int = Field(30, ge=1, le=300)
    gateway_enabled: bool = True
    gateway_timeout_seconds: float = Field(0.2, gt=0, le=1)

    def approval_channel_status(self, owner: UUID, chat_id: int | None = None) -> str:
        """Why a second-confirmation message can or cannot be delivered ("ready" when it can)."""
        if not self.enabled:
            return "integrations_disabled"
        if self.telegram_mode == "disabled":
            return "telegram_disabled"
        if self.telegram_mode == "fake":
            if chat_id is not None and (
                chat_id <= 0 or self.circle_web_owners.get(chat_id) == owner
            ):
                return "contact_chat_is_owner_chat"
            return "ready"
        owner_chat = self.family_owner_chats.get(owner)
        if owner_chat is None:
            return "owner_channel_missing"
        if chat_id is None:
            return "ready"
        if chat_id <= 0 or chat_id == owner_chat or self.circle_web_owners.get(chat_id) == owner:
            return "contact_chat_is_owner_chat"
        if chat_id not in self.telegram_allowed_chat_ids:
            return "contact_chat_not_allowlisted"
        return "ready"

    def approval_chat_allowed(self, owner: UUID, chat_id: int) -> bool:
        return self.approval_channel_status(owner, chat_id) == "ready"

    def guardian_status(self) -> str:
        """Deployment-level readiness of the trusted-person channel (no identifiers)."""
        if not self.enabled:
            return "integrations_disabled"
        if self.telegram_mode == "disabled":
            return "telegram_disabled"
        if self.telegram_mode == "fake":
            return "ready"
        if not self.family_owner_chats:
            return "owner_channel_missing"
        owner_chats = set(self.family_owner_chats.values())
        if not [chat for chat in self.telegram_allowed_chat_ids if chat not in owner_chats]:
            return "contact_chat_not_allowlisted"
        return "ready"

    @model_validator(mode="after")
    def validate_secrets(self) -> Self:
        if self.circle_web_owners and (
            self.telegram_mode != "test"
            or self.environment != "test"
            or any(
                chat <= 0 or chat not in self.telegram_allowed_chat_ids
                for chat in self.circle_web_owners
            )
            or len(set(self.circle_web_owners.values())) != len(self.circle_web_owners)
        ):
            raise ValueError(
                "Web access requires a distinct account per authorized private test chat"
            )
        if self.enabled and len(self.signing_key.get_secret_value()) < 32:
            raise ValueError("enabled integrations require a signing key of at least 32 characters")
        if (
            self.enabled
            and self.telegram_mode == "test"
            and (
                self.environment != "test"
                or not self.telegram_token.get_secret_value()
                or not self.telegram_allowed_chat_ids
            )
        ):
            raise ValueError(
                "real Telegram requires test environment, token and consenting allowlist"
            )
        return self


@lru_cache
def get_integration_settings() -> IntegrationSettings:
    return IntegrationSettings()
