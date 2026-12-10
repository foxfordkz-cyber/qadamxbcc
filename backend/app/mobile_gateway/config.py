import uuid
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class MobileSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BCC_MOBILE_", extra="ignore", hide_input_in_errors=True
    )
    enabled: bool = False
    ephemeral_store: bool = False
    hosted_worker: bool = False
    environment: Literal["test"] = "test"
    auth_mode: Literal["rehearsal", "password"] = "rehearsal"
    client_hash: SecretStr = SecretStr("")
    admin_hash: SecretStr = SecretStr("")
    platform_hash: SecretStr = SecretStr("")
    # A second SOC officer, so a stop-list entry can be approved by someone other than its
    # proposer (four-eyes). Unset: the stand has one officer and every approval waits.
    officer2_hash: SecretStr = SecretStr("")
    telegram_username: str = Field("", pattern=r"^[A-Za-z][A-Za-z0-9_]{3,28}[Bb][Oo][Tt]$|^$")
    client_code: SecretStr = SecretStr("")
    admin_code: SecretStr = SecretStr("")
    platform_code: SecretStr = SecretStr("")
    officer2_code: SecretStr = SecretStr("")
    customer_id: uuid.UUID = uuid.UUID("00000000-0000-4000-8000-000000000001")
    officer_id: uuid.UUID = uuid.UUID("00000000-0000-4000-8000-000000000099")
    platform_id: uuid.UUID = uuid.UUID("00000000-0000-4000-8000-000000000098")
    officer2_id: uuid.UUID = uuid.UUID("00000000-0000-4000-8000-000000000097")
    session_seconds: int = Field(1800, ge=60, le=3600)
    # Zero preserves every existing APK. Raise only after a supported migration window.
    minimum_android_build: int = Field(0, ge=0)
    cors_origins: list[str] = ["https://localhost", "http://127.0.0.1:4173"]
    # Seed for the Ed25519 key that signs transfer receipts. Empty: a key per process
    # (and per jury room). Set it on any stand whose database outlives the process.
    receipt_key: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def codes(self) -> Self:
        if 0 < len(self.receipt_key.get_secret_value()) < 32:
            raise ValueError("A configured receipt key needs at least 32 characters")
        subjects = {self.customer_id, self.officer_id, self.platform_id, self.officer2_id}
        if self.enabled and len(subjects) != 4:
            raise ValueError("Mobile role subjects must differ")
        if self.enabled and self.auth_mode == "password":
            from app.mobile_gateway.passwords import valid_encoded

            hashes = [self.client_hash.get_secret_value(), self.admin_hash.get_secret_value()]
            for optional in (self.platform_hash, self.officer2_hash):
                if optional.get_secret_value():
                    hashes.append(optional.get_secret_value())
            if any(not valid_encoded(value) for value in hashes) or len(set(hashes)) != len(hashes):
                raise ValueError("Separate password hashes required for configured demo accounts")
            return self
        if self.enabled:
            values = [self.client_code.get_secret_value(), self.admin_code.get_secret_value()]
            for optional in (self.platform_code, self.officer2_code):
                if optional.get_secret_value():
                    values.append(optional.get_secret_value())
            if any(len(v) < 24 or len(v) > 128 or len(set(v)) < 10 for v in values):
                raise ValueError("Strong test access codes are required")
            if len(set(values)) != len(values):
                raise ValueError("Role access codes must differ")
        return self

    def second_officer(self) -> bool:
        secret = self.officer2_hash if self.auth_mode == "password" else self.officer2_code
        return bool(secret.get_secret_value())

    def officers(self) -> frozenset[uuid.UUID]:
        """SOC officer subjects allowed to hold a session on this stand."""
        if self.second_officer():
            return frozenset({self.officer_id, self.officer2_id})
        return frozenset({self.officer_id})

    def officer_name(self, subject: uuid.UUID) -> Literal["admin_demo", "officer2_demo"]:
        """Stable officer label sent to the core as X-SOC-Officer."""
        return "officer2_demo" if subject == self.officer2_id else "admin_demo"
