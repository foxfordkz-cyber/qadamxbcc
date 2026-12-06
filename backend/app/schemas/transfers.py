import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from app.ml.features import ExplanationMethod
from app.models import TransactionStatus


class BankSessionObservation(BaseModel):
    """Pseudonymous signals from an authenticated bank-side session gateway."""

    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    account_id: uuid.UUID
    network_token: str = Field(pattern=r"^[a-f0-9]{64}$")
    country: str = Field(pattern=r"^[A-Z]{2}$")
    city: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9_-]{0,31}$")
    observed_at: AwareDatetime


def check_pin_format(value: SecretStr | None) -> SecretStr | None:
    """4 to 8 digits. The error never contains the value."""
    if value is not None and not re.fullmatch(r"\d{4,8}", value.get_secret_value()):
        raise ValueError("pin_format")
    return value


class TransferContextIn(BaseModel):
    """Client-side signals captured by the BCC mobile app at the moment of transfer."""

    model_config = ConfigDict(extra="forbid")

    active_call: bool = Field(False, description="A phone call is active during the transfer")
    call_pressure_answer: Literal["on_call", "after_call", "no_request"] | None = Field(
        None,
        exclude_if=lambda value: value is None,
        description="Explicit customer answer about this payment; omission means unknown.",
    )
    payment_requested_after_call: bool = Field(
        False,
        strict=True,
        description="The customer reports that the caller specifically requested this payment "
        "during a call that has just ended. An ended call by itself does not set this field.",
    )
    from_deposit: bool = Field(False, description="Funds were just withdrawn from a deposit")
    pasted_recipient: bool = False
    duress: bool = Field(
        False,
        description="Silent alarm: the client held the confirm button. The transfer is "
        "blocked and the screen stays calm so a fraudster nearby does not notice.",
    )
    typing_duration_ms: int | None = Field(None, ge=0, le=3_600_000, strict=True)
    hesitation_count: int = Field(0, ge=0, le=100, strict=True)
    recipient_input_length: int | None = Field(
        None,
        ge=0,
        le=128,
        strict=True,
        description="Measured typed characters; needed with duration to compute characters/sec",
    )
    hesitation_ms: int | None = Field(
        None,
        ge=0,
        le=300_000,
        strict=True,
        description="Measured cumulative pauses; never inferred from hesitation_count",
    )
    remote_access_apps: list[Literal["anydesk", "rustdesk", "teamviewer", "quicksupport"]] = Field(
        default_factory=list,
        max_length=4,
        description="Remote-control apps the device reports as installed",
    )
    screen_share_active: bool = Field(
        False, strict=True, description="A screen share or remote session is active right now"
    )
    is_new_device: bool | None = Field(
        None, description="Override; by default derived from the sender's registered device"
    )
    is_new_recipient: bool | None = Field(
        None, description="Override; by default derived from the transfer graph"
    )
    bank_call_check_id: uuid.UUID | None = Field(
        None,
        description="«Is the bank calling me?» check made during this call; "
        "a negative answer from the bank's log raises risk",
    )


class PostCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["ended", "recognized"]


class CancelTransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Literal["post_call_scam"] | None = None


class TransferEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    request_id: uuid.UUID | None = None
    sender_id: uuid.UUID
    recipient_id: uuid.UUID | None = None
    recipient_phone: str | None = Field(None, pattern=r"^\+7\d{10}$")
    recipient_iban: str | None = Field(None, pattern=r"^KZ[0-9A-Z]{18}$")
    amount: Decimal = Field(gt=0, le=Decimal("1000000000"), decimal_places=2)
    currency: str = Field("KZT", pattern=r"^KZT$")
    pin: SecretStr | None = Field(
        None,
        description="Confirmation PIN. Required once the client has set PINs; never stored.",
    )
    device_id: str | None = Field(None, min_length=1, max_length=64)
    context: TransferContextIn = Field(default_factory=TransferContextIn)
    occurred_at: AwareDatetime | None = Field(
        None, description="Event time (demo presets use it to replay night transfers)"
    )

    @field_validator("pin")
    @classmethod
    def _pin_format(cls, value: SecretStr | None) -> SecretStr | None:
        return check_pin_format(value)

    @model_validator(mode="after")
    def _exactly_one_recipient(self) -> Self:
        given = [self.recipient_id, self.recipient_phone, self.recipient_iban]
        if sum(v is not None for v in given) != 1:
            raise ValueError("exactly one of recipient_id, recipient_phone, recipient_iban")
        return self


class RiskReasonOut(BaseModel):
    code: str
    layer: str
    score_delta: int
    reason_kk: str
    reason_ru: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class PartyOut(BaseModel):
    id: uuid.UUID
    display_name: str
    iban_masked: str


class MLContributorOut(BaseModel):
    feature: str
    value: float
    contribution: float = Field(description="Signed probability points, before blending; not SHAP")
    label_kk: str
    label_ru: str


class BankCallEvidence(BaseModel):
    outbound_call_listed: bool
    checked_at: AwareDatetime


class TransferEvaluateResponse(BaseModel):
    transaction_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    status: TransactionStatus
    risk_score: int = Field(ge=0, le=100)
    ml_score: float | None = Field(None, ge=0, le=100)
    ml_base_score: float | None = Field(None, ge=0, le=100)
    ml_model_version: str | None = None
    ml_explanation_method: ExplanationMethod | None = "tree_path_probability"
    ml_contributors: list[MLContributorOut]
    headline_kk: str
    headline_ru: str
    reasons: list[RiskReasonOut]
    reasons_kk: list[str]
    reasons_ru: list[str]
    latency_ms: float
    layer_latency_ms: dict[str, float]
    cooling_off_until: datetime | None
    is_new_recipient: bool
    is_new_device: bool
    recipient: PartyOut
    velocity: dict[str, dict[str, dict[str, float]]]
    recipient_graph: dict[str, float | int | bool]
    amount: Decimal
    context: TransferContextIn
    bank_call_evidence: BankCallEvidence | None = Field(
        None, exclude_if=lambda value: value is None
    )
    server_time: datetime
    verification_answers: "CoolingQuestionnaire | None" = None
    resolved_at: datetime | None = None
    red_flags: list[str] = Field(default_factory=list)


class CoolingQuestionnaire(BaseModel):
    """Anti-scam check shown during the cooling-off period (questions mirror real scam scripts)."""

    model_config = ConfigDict(extra="forbid")

    caller_claims_bank_or_police: bool = Field(
        description="Someone calling claims to be from a bank, police or KNB"
    )
    asked_to_move_to_safe_account: bool = Field(
        description="You were asked to move money to a 'safe account'"
    )
    asked_to_keep_secret_or_install_app: bool = Field(
        description="You were told to keep it secret or install a remote-access app"
    )
    initiated_by_customer: bool = Field(description="You decided to make this transfer yourself")
    knows_recipient_personally: bool = Field(description="You personally know the recipient")


class ResolveCoolingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: CoolingQuestionnaire
    save_only: bool = Field(default=False, strict=True)


class ResolveCoolingResponse(TransferEvaluateResponse):
    """Current authoritative transfer detail after a lifecycle action."""


class AbandonRequestResponse(BaseModel):
    request_id: uuid.UUID
    status: Literal["abandoned", "processed"]
    evaluation: TransferEvaluateResponse | None = None
    server_time: datetime
