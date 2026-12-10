"""Mobile boundary over the EXISTING core app, exposed on a separate test-only port.

The core is an internal ASGI target, not mounted on the gateway's public routes.
Only exact role/method/path combinations are forwarded. Bank keys never leave this process.
"""

import asyncio
import hashlib
import json
import re
import secrets
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Any, Literal, cast

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from redis.exceptions import RedisError
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.config import Settings
from app.core.resources import Resources
from app.core.stand_lock import HEADER as PRESENTER_HEADER
from app.core.stand_lock import StandLock
from app.integrations.capabilities import Principal, issue_token
from app.integrations.config import IntegrationSettings
from app.integrations.scam_check import EXPLANATIONS, GUIDANCE, LIMITATION, ScamCheckResult
from app.main import create_app
from app.mobile_gateway.config import MobileSettings
from app.mobile_gateway.demo_catalog import allowed_recipient
from app.mobile_gateway.hosted_worker import mobile_worker, validate_hosted_worker
from app.mobile_gateway.staff_models import staff_status
from app.models import Account, Transaction

SAFE_CORE_ERRORS = {
    403: ("pin_invalid", "self_approval_refused"),
    404: ("approval_not_found",),
    409: (
        "disputed_amount_reserved",
        "soc_review_required",
        "approval_not_pending",
        "stoplist_entry_active",
    ),
    422: ("pin_required",),
    429: ("pin_locked",),
}
UUID_PATTERN = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
CLIENT_PATHS = [
    ("POST", r"transfers/evaluate"),
    ("POST", rf"transfers/requests/{UUID_PATTERN}/abandon"),
    ("GET", rf"transfers/{UUID_PATTERN}"),
    ("POST", rf"transfers/{UUID_PATTERN}/(?:resolve-cooling|cancel|postpone)"),
    ("POST", r"call-check"),
    ("GET", r"trusted-contacts"),
    ("POST", r"trusted-contacts"),
    ("DELETE", rf"trusted-contacts/{UUID_PATTERN}"),
    ("POST", rf"trusted-contacts/{UUID_PATTERN}/keep"),
    ("PATCH", rf"trusted-contacts/{UUID_PATTERN}/preferences"),
    ("GET", rf"trusted-contacts/transactions/{UUID_PATTERN}/notifications"),
    ("GET", r"integrations/guardian/reports"),
    ("GET", r"integrations/guardian/report-signals"),
    ("POST", rf"integrations/guardian/reports/{UUID_PATTERN}/message-signal"),
    ("POST", r"integrations/guardian/reports"),
    ("GET", rf"integrations/guardian/reports/{UUID_PATTERN}(?:/history)?"),
    ("GET", rf"integrations/guardian/reports/{UUID_PATTERN}/information-requests"),
    ("POST", rf"integrations/guardian/reports/{UUID_PATTERN}/information-requests/{UUID_PATTERN}"),
    ("POST", r"integrations/guardian/scam-check"),
    ("POST", r"external-checks"),
    ("GET", rf"external-checks/{UUID_PATTERN}"),
]
ADMIN_PATHS = [
    ("GET", rf"soc/transfers/{UUID_PATTERN}/edge-receipts"),
    ("GET", r"soc/feed"),
    ("GET", rf"soc/graph/{UUID_PATTERN}"),
    ("POST", rf"soc/jury-guardian/{UUID_PATTERN}/link"),
    ("GET", rf"soc/jury-guardian/{UUID_PATTERN}"),
    ("DELETE", rf"soc/jury-guardian/{UUID_PATTERN}"),
    ("GET", rf"transfers/{UUID_PATTERN}"),
    ("GET", rf"integrations/soc/transactions/{UUID_PATTERN}(?:/timeline|/summary)?"),
    ("GET", r"integrations/health(?:/details)?"),
    ("GET", r"integrations/guardian/reports"),
    ("GET", rf"integrations/guardian/reports/{UUID_PATTERN}(?:/history)?"),
    ("POST", rf"integrations/guardian/reports/{UUID_PATTERN}/acknowledge"),
    ("GET", r"integrations/guardian/soc/cases(?:/analytics)?"),
    ("POST", r"integrations/guardian/soc/cases"),
    ("GET", rf"integrations/guardian/soc/cases/{UUID_PATTERN}(?:/events|/history|/evidence)?"),
    ("POST", rf"integrations/guardian/soc/cases/{UUID_PATTERN}/actions"),
    # Four-eyes: stop-list proposals, the second officer's decision and the audit-chain check.
    ("GET", r"soc/approvals"),
    ("GET", rf"soc/approvals/{UUID_PATTERN}"),
    ("POST", rf"soc/approvals/{UUID_PATTERN}/(?:approve|reject)"),
    ("GET", r"soc/stoplist"),
    ("POST", r"soc/stoplist/propose"),
    ("GET", r"audit/verify"),
]


WEB_COOKIE = "__Host-qadam-session"
WEB_ASSETS = Path(__file__).resolve().parents[2] / ".qadam-web"


def check_web_origin(request: Request) -> None:
    trusted_origin = f"https://{request.url.netloc}"
    if request.url.hostname in ("127.0.0.1", "localhost") and request.url.scheme == "http":
        trusted_origin = f"http://{request.url.netloc}"
    if request.headers.get("x-qadam-web") != "1" or request.headers.get("origin") != trusted_origin:
        raise HTTPException(403, "web_origin_required")


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    code: SecretStr = Field(min_length=24, max_length=128)


class Identity(BaseModel):
    # Legacy clients use "admin" for the SOC operator. It never grants platform rights.
    role: Literal["client", "admin", "platform_admin"]
    subject: uuid.UUID
    staff_version: int = Field(0, ge=0)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def session_key(token: str) -> str:
    return f"bcc:mobile:session:{digest(token)}"


async def quota(resources: Resources, key: str, limit: int) -> None:
    try:
        async with resources.redis.pipeline(transaction=True) as pipe:
            pipe.incr(f"bcc:mobile:rate:{key}")
            pipe.expire(f"bcc:mobile:rate:{key}", 60, nx=True)
            count, _ = await pipe.execute()
    except RedisError as exc:
        raise HTTPException(503, "mobile_unavailable") from exc
    if int(count) > limit:
        raise HTTPException(429, "mobile_rate_limit", headers={"Retry-After": "60"})


async def identity(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
) -> Identity:
    token = credentials.credentials if credentials else request.cookies.get(WEB_COOKIE, "")
    if not credentials and token:
        if request.headers.get("x-qadam-web") != "1":
            raise HTTPException(401, "mobile_login_required")
        if request.method not in ("GET", "HEAD"):
            check_web_origin(request)
    if not re.fullmatch(r"[A-Za-z0-9_-]{40,100}", token):
        raise HTTPException(401, "mobile_login_required")
    resources: Resources = request.app.state.resources
    try:
        raw = await resources.redis.get(session_key(token))
    except RedisError as exc:
        raise HTTPException(503, "mobile_unavailable") from exc
    if raw is None:
        raise HTTPException(401, "mobile_session_expired")
    principal = Identity.model_validate_json(raw)
    if not credentials and request.headers.get("x-qadam-subject") != str(principal.subject):
        raise HTTPException(401, "web_account_changed")
    request.state.session_token = token
    await quota(resources, f"session:{digest(token)}", 120)
    cfg: MobileSettings = request.app.state.mobile_settings
    if principal.role == "admin":
        async with resources.session_factory() as session:
            enabled, version = await staff_status(session, principal.subject)
        if (
            principal.subject not in cfg.officers()
            or not enabled
            or principal.staff_version != version
        ):
            raise HTTPException(401, "mobile_session_expired")
    if principal.role == "platform_admin" and (
        principal.subject != cfg.platform_id
        or not (
            cfg.platform_hash if cfg.auth_mode == "password" else cfg.platform_code
        ).get_secret_value()
    ):
        raise HTTPException(401, "mobile_session_expired")
    return principal


IdentityDep = Annotated[Identity, Depends(identity)]


def create_mobile_app(
    mobile: MobileSettings | None = None,
    settings: Settings | None = None,
    resources: Resources | None = None,
    integrations: IntegrationSettings | None = None,
    *,
    browser_only: bool = False,
    transfer_key_origin: str | None = None,
    demo_entry: bool = False,
) -> FastAPI:
    cfg = mobile or MobileSettings()
    core_cfg = settings or Settings()
    if not cfg.enabled or core_cfg.environment == "pilot":
        raise ValueError("Mobile gateway requires an explicitly enabled synthetic test environment")
    validate_hosted_worker(cfg, core_cfg)
    # The API process owns Telegram's single update consumer.
    core = create_app(core_cfg.model_copy(update={"render_telegram_test": False}), resources)
    if integrations is not None:
        core.state.integration_settings = integrations
    if core_cfg.render_telegram_test or core.state.integration_settings.circle_web_owners:
        raise ValueError("Use a separate synthetic mobile store from the private web circle")
    # Any delivery for an explicitly configured mobile test stand uses its separate worker.
    if core.state.integration_settings.telegram_mode == "test" and cfg.auth_mode != "password":
        raise ValueError("Mobile rehearsal requires fake or disabled Telegram")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with core.router.lifespan_context(core):
            app.state.resources = core.state.resources
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=core), base_url="http://internal-core"
            ) as client:
                from app.mobile_gateway.hold_review import monitor

                app.state.core_client = client
                if not core.state.integration_settings.enabled:
                    yield
                    return
                task = asyncio.create_task(
                    monitor(app.state.resources.session_factory, app.state.resources.engine)
                )
                try:
                    async with mobile_worker(
                        cfg,
                        core_cfg,
                        core.state.integration_settings,
                        app.state.resources.session_factory,
                    ):
                        yield
                finally:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task

    app = FastAPI(title="Qadam Android synthetic gateway", lifespan=lifespan)
    from app.mobile_gateway.compatibility import install_compatibility

    install_compatibility(app, cfg)
    app.state.mobile_settings = cfg
    app.state.transfer_key_origin = transfer_key_origin
    if core_cfg.stand_lock:
        presenter = core_cfg.presenter_key.get_secret_value() if core_cfg.presenter_key else ""
        app.add_middleware(StandLock, key=presenter)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_methods=["GET", "POST", "DELETE", "PATCH"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    @app.middleware("http")
    async def privacy(request: Request, call_next: Any) -> Response:
        # Bound actual bytes, including chunked bodies, before JSON validation.
        size = 0
        chunks: list[bytes] = []
        async for chunk in request.stream():
            size += len(chunk)
            if size > 16384:
                return JSONResponse({"detail": "mobile_body_too_large"}, status_code=413)
            chunks.append(chunk)
        # Starlette's cached request forwards this bounded body to the downstream router.
        request._body = b"".join(chunks)
        response: Response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "mobile_input_invalid"}, status_code=422)

    @app.get("/health")
    async def health() -> dict[str, str | bool]:
        body: dict[str, str | bool] = {
            "status": "ok",
            "mode": "synthetic-test",
            "ephemeral_store": cfg.ephemeral_store,
        }
        return body | ({"lock": "on"} if core_cfg.stand_lock else {})

    from app.mobile_gateway.accounts import install_accounts
    from app.mobile_gateway.passwords import PasswordLogin, verify

    app.state.guardian_username = cfg.telegram_username
    core.state.guardian_username = cfg.telegram_username  # jury link builder reads it
    app.state.integration_settings = core.state.integration_settings
    app.state.telegram_mode = core.state.integration_settings.telegram_mode
    app.state.mobile_bot = (
        cfg.telegram_username if core.state.integration_settings.telegram_mode == "test" else ""
    )
    from app.mobile_gateway.brand_inventory import install_brand_inventory
    from app.mobile_gateway.callbacks import install_callbacks
    from app.mobile_gateway.cash_window import install_cash_window
    from app.mobile_gateway.client_rules import install_client_rules
    from app.mobile_gateway.code_word import install_code_word
    from app.mobile_gateway.outreach import install_outreach
    from app.mobile_gateway.protection import install_protection
    from app.mobile_gateway.readiness import install_readiness
    from app.mobile_gateway.staff import install_staff
    from app.mobile_gateway.technical_metrics import install_technical_metrics
    from app.mobile_gateway.wallet import install_wallet

    install_readiness(app)
    from app.mobile_gateway.dispute_accounts import install_dispute_accounts

    install_wallet(app)
    install_cash_window(app)
    install_brand_inventory(app)
    install_dispute_accounts(app)
    from app.mobile_gateway.mule_report import install_mule_report

    install_mule_report(app)
    install_staff(app, cfg)
    install_technical_metrics(app)
    install_accounts(app, integrations_enabled=core.state.integration_settings.enabled)
    if transfer_key_origin:
        from app.mobile_gateway.transfer_keys import install_transfer_keys

        install_transfer_keys(app, transfer_key_origin)
    install_protection(app, core.state.integration_settings)
    from app.mobile_gateway.transfer_receipts import install_transfer_receipts

    install_transfer_receipts(app, cfg.receipt_key.get_secret_value())
    install_client_rules(app)
    from app.mobile_gateway.remote_decoy import install_remote_decoy

    install_remote_decoy(app)
    install_outreach(app)
    install_code_word(app)
    install_callbacks(app, cfg, core.state.integration_settings.enabled)

    @app.post("/mobile/v1/auth/login")
    async def password_login(
        body: PasswordLogin, request: Request, response: Response
    ) -> dict[str, Any]:
        if cfg.auth_mode != "password":
            raise HTTPException(404, "unavailable")
        res: Resources = request.app.state.resources
        peer = request.client.host if request.client else "unknown"
        await quota(res, f"password:{digest(peer)}", 24)
        import asyncio

        web = request.headers.get("x-qadam-web") == "1"
        if web:
            check_web_origin(request)
        accounts = {
            "client_demo": (cfg.client_hash, Identity(role="client", subject=cfg.customer_id)),
            "admin_demo": (cfg.admin_hash, Identity(role="admin", subject=cfg.officer_id)),
        }
        if cfg.platform_hash.get_secret_value():
            accounts["platform_demo"] = (
                cfg.platform_hash,
                Identity(role="platform_admin", subject=cfg.platform_id),
            )
        if cfg.officer2_hash.get_secret_value():
            accounts["officer2_demo"] = (
                cfg.officer2_hash,
                Identity(role="admin", subject=cfg.officer2_id),
            )
        encoded, principal = accounts.get(body.login, accounts["client_demo"])
        password = body.password.get_secret_value()
        matches = await asyncio.to_thread(verify, password, encoded.get_secret_value())
        if not matches or body.login not in accounts:
            raise HTTPException(401, "invalid_credentials")
        others: tuple[SecretStr, ...] = {
            "platform_demo": (cfg.client_hash, cfg.admin_hash),
            # Four-eyes means two people: the second officer may not reuse the first one's password.
            "officer2_demo": (cfg.client_hash, cfg.admin_hash, cfg.platform_hash),
        }.get(body.login, ())

        def reused() -> bool:
            return any(
                verify(password, h.get_secret_value()) for h in others if h.get_secret_value()
            )

        if await asyncio.to_thread(reused):
            # Two different salts can still encode the same password.
            raise HTTPException(401, "invalid_credentials")
        result = await issue_session(res, principal)

        if web:
            response.set_cookie(
                WEB_COOKIE,
                result.pop("token"),
                max_age=cfg.session_seconds
                if request.headers.get("x-qadam-remember") != "0"
                else None,
                httponly=True,
                secure=True,
                samesite="strict",
                path="/",
            )
        return result

    @app.post("/mobile/v1/sessions")
    async def login(body: Login, request: Request) -> dict[str, Any]:
        if cfg.auth_mode != "rehearsal":
            raise HTTPException(404, "unavailable")
        res: Resources = request.app.state.resources
        peer = request.client.host if request.client else "unknown"
        await quota(res, f"login:{digest(peer)}", 8)
        supplied = digest(body.code.get_secret_value())
        is_client = secrets.compare_digest(supplied, digest(cfg.client_code.get_secret_value()))
        is_officer = secrets.compare_digest(supplied, digest(cfg.admin_code.get_secret_value()))
        is_platform = secrets.compare_digest(supplied, digest(cfg.platform_code.get_secret_value()))
        is_officer2 = cfg.second_officer() and secrets.compare_digest(
            supplied, digest(cfg.officer2_code.get_secret_value())
        )
        if not is_client and not is_officer and not is_platform and not is_officer2:
            raise HTTPException(401, "mobile_bad_code")
        if is_client:
            principal = Identity(role="client", subject=cfg.customer_id)
        elif is_officer:
            principal = Identity(role="admin", subject=cfg.officer_id)
        elif is_officer2:
            principal = Identity(role="admin", subject=cfg.officer2_id)
        else:
            principal = Identity(role="platform_admin", subject=cfg.platform_id)
        return await issue_session(res, principal)

    async def issue_session(res: Resources, principal: Identity) -> dict[str, Any]:
        if principal.role == "client":
            async with res.session_factory() as session:
                if await session.get(Account, principal.subject) is None:
                    raise HTTPException(503, "mobile_fixtures_missing")
        elif principal.role == "admin":
            async with res.session_factory() as session:
                enabled, version = await staff_status(session, principal.subject)
            if not enabled:
                raise HTTPException(403, "staff_access_disabled")
            principal = principal.model_copy(update={"staff_version": version})
        token = secrets.token_urlsafe(32)
        try:
            await res.redis.set(
                session_key(token), principal.model_dump_json(), ex=cfg.session_seconds
            )
        except RedisError as exc:
            raise HTTPException(503, "mobile_unavailable") from exc
        return {
            "token": token,
            "subject": str(principal.subject),
            "role": principal.role,
            "expires_in": cfg.session_seconds,
            "ephemeral_store": cfg.ephemeral_store,
            "mode": "synthetic-test",
        }

    async def issue_demo_session(role: str) -> dict[str, Any]:
        """Jury rooms only: a one-tap synthetic sign-in. Not reachable over HTTP."""
        principals = {
            "client": Identity(role="client", subject=cfg.customer_id),
            "officer": Identity(role="admin", subject=cfg.officer_id),
            "platform": Identity(role="platform_admin", subject=cfg.platform_id),
        }
        if role not in principals or (
            role == "platform" and not cfg.platform_hash.get_secret_value()
        ):
            raise HTTPException(404, "unavailable")
        return await issue_session(app.state.resources, principals[role])

    if demo_entry:
        if not browser_only or cfg.auth_mode != "password":
            raise ValueError("One-tap entry exists only in browser-only synthetic jury rooms")
        app.state.issue_demo_session = issue_demo_session

    @app.get("/mobile/v1/session")
    async def current(principal: IdentityDep) -> dict[str, str | bool]:
        info: dict[str, str | bool] = {
            "role": principal.role,
            "subject": str(principal.subject),
            "mode": "synthetic-test",
            "ephemeral_store": cfg.ephemeral_store,
        }
        if principal.role == "admin":
            # The same name the core records for four-eyes decisions.
            info["officer"] = cfg.officer_name(principal.subject)
        return info

    @app.delete("/mobile/v1/session", status_code=204)
    async def logout(request: Request, principal: IdentityDep) -> Response:
        token = request.state.session_token
        try:
            await request.app.state.resources.redis.delete(session_key(token))
        except RedisError as exc:
            raise HTTPException(503, "mobile_unavailable") from exc
        response = Response(status_code=204)
        if WEB_COOKIE in request.cookies:
            response.delete_cookie(
                WEB_COOKIE, path="/", secure=True, httponly=True, samesite="strict"
            )
        return response

    async def dispatch(
        request: Request, principal: Identity, path: str, body: dict[str, Any] | None = None
    ) -> Response:
        headers = {"Content-Type": "application/json"}
        if core_cfg.api_key:
            headers["X-BCC-API-Key"] = core_cfg.api_key.get_secret_value()
        if core_cfg.soc_api_key:
            headers["X-BCC-SOC-Key"] = core_cfg.soc_api_key.get_secret_value()
        icfg: IntegrationSettings = core.state.integration_settings
        if icfg.enabled:
            headers["Authorization"] = "Bearer " + issue_token(
                Principal(
                    role="owner" if principal.role == "client" else "soc", subject=principal.subject
                ),
                icfg.signing_key.get_secret_value(),
                ttl=60,
            )
        if principal.role == "admin":
            # Set here from the server session, never taken from the browser: the core's
            # four-eyes rule compares this name between the proposer and the approver.
            headers["X-SOC-Officer"] = cfg.officer_name(principal.subject)
        # The core checks the stand lock again, so the presenter's key travels with the call.
        if presenter_header := request.headers.get(PRESENTER_HEADER):
            headers[PRESENTER_HEADER] = presenter_header
        key = request.headers.get("idempotency-key")
        if key:
            try:
                headers["Idempotency-Key"] = str(uuid.UUID(key))
            except ValueError as exc:
                raise HTTPException(422, "mobile_input_invalid") from exc
        if path.startswith("integrations/guardian/soc/cases/") and path.endswith("/events"):
            path = path.removesuffix("/events") + "/history"
        result = await request.app.state.core_client.request(
            request.method,
            f"{core_cfg.api_prefix}/{path}",
            params=request.query_params,
            json=body,
            headers=headers,
        )
        data = result.content
        if result.status_code >= 400:
            # Core validation may echo arbitrary inputs; do not forward raw error bodies.
            data = json.dumps({"detail": f"mobile_core_{result.status_code}"}).encode()
            with suppress(ValueError):
                error = result.json()
                code = error.get("detail") if isinstance(error, dict) else None
                # Fixed codes the app must act on; they carry no input.
                if code in SAFE_CORE_ERRORS.get(result.status_code, ()):
                    data = json.dumps({"detail": code}, separators=(",", ":")).encode()
        elif path == "integrations/guardian/scam-check":
            # Translate the detected codes once, without resubmitting the customer's text.
            review = ScamCheckResult.model_validate_json(data)
            other = "kk" if review.language == "ru" else "ru"
            index = int(other == "kk")
            alternate = {
                "language": other,
                "guidance": GUIDANCE[index],
                "limitation": LIMITATION[index],
                "signals": [
                    {"code": signal.code, "explanation": EXPLANATIONS[signal.code][index]}
                    for signal in review.signals
                ],
            }
            data = json.dumps(review.model_dump() | {"alternate": alternate}).encode()
        response_headers = (
            {"Retry-After": result.headers["Retry-After"]}
            if "Retry-After" in result.headers
            else {}
        )
        return Response(
            data,
            status_code=result.status_code,
            media_type="application/json",
            headers=response_headers,
        )

    @app.post("/mobile/v1/requests", status_code=201)
    async def reserve_request(request: Request, principal: IdentityDep) -> dict[str, str]:
        """Register ownership before the phone attempts a mutation with an uncertain outcome."""
        if principal.role != "client":
            raise HTTPException(403, "mobile_role_forbidden")
        request_id = uuid.uuid4()
        resources: Resources = request.app.state.resources
        try:
            await resources.redis.set(
                f"bcc:mobile:request:{request_id}", str(principal.subject), nx=True, ex=86400
            )
        except RedisError as exc:
            raise HTTPException(503, "mobile_unavailable") from exc
        return {"request_id": str(request_id)}

    @app.get("/mobile/v1/transfers")
    async def own_history(
        request: Request,
        principal: IdentityDep,
        session: SessionDep,
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
        offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    ) -> dict[str, Any]:
        if principal.role != "client":
            raise HTTPException(403, "mobile_role_forbidden")
        rows = list(
            (
                await session.scalars(
                    select(Transaction)
                    .where(Transaction.sender_id == principal.subject)
                    .order_by(Transaction.created_at.desc(), Transaction.id.desc())
                    .offset(offset)
                    .limit(limit + 1)
                )
            ).all()
        )
        return {
            "items": [
                {
                    "transaction_id": str(row.id),
                    "status": row.status,
                    "amount": str(row.amount),
                    "created_at": row.created_at,
                    "risk_score": row.risk_score,
                }
                for row in rows[:limit]
            ],
            "has_more": len(rows) > limit,
            "offset": offset,
        }

    async def proxy(
        path: str, request: Request, principal: IdentityDep, session: SessionDep
    ) -> Response:
        if principal.role == "platform_admin":
            raise HTTPException(403, "mobile_role_forbidden")
        allowlist = CLIENT_PATHS if principal.role == "client" else ADMIN_PATHS
        if not any(
            request.method == method and re.fullmatch(pattern, path)
            for method, pattern in allowlist
        ):
            raise HTTPException(403, "mobile_role_forbidden")
        body: dict[str, Any] | None = None
        if request.method in ("POST", "PATCH"):
            try:
                parsed = await request.json()
                if not isinstance(parsed, dict):
                    raise ValueError
                body = cast(dict[str, Any], parsed)
            except (ValueError, TypeError) as exc:
                raise HTTPException(422, "mobile_input_invalid") from exc
        if principal.role == "client":
            if path == "transfers/evaluate" and body is not None:
                if body.get("sender_id", str(principal.subject)) != str(principal.subject):
                    raise HTTPException(403, "mobile_owner_forbidden")
                if cfg.auth_mode == "password" and (
                    body.get("recipient_iban")
                    or not await allowed_recipient(
                        session, principal.subject, body.get("recipient_phone")
                    )
                ):
                    raise HTTPException(422, "mobile_recipient_unavailable")
                body["sender_id"] = str(principal.subject)
                # Replayed request IDs must also belong to this customer.
                try:
                    request_id = uuid.UUID(body["request_id"])
                    existing = await session.scalar(
                        select(Transaction).where(
                            (Transaction.id == request_id) | (Transaction.request_id == request_id)
                        )
                    )
                except (KeyError, ValueError, TypeError, AttributeError) as exc:
                    raise HTTPException(422, "mobile_request_id_required") from exc
                if existing is not None and existing.sender_id != principal.subject:
                    raise HTTPException(404, "mobile_transaction_not_found")
                res: Resources = request.app.state.resources
                owner_key = f"bcc:mobile:request:{request_id}"
                try:
                    await res.redis.set(owner_key, str(principal.subject), nx=True, ex=86400)
                    owner = await res.redis.get(owner_key)
                except RedisError as exc:
                    raise HTTPException(503, "mobile_unavailable") from exc
                if owner not in (str(principal.subject), str(principal.subject).encode()):
                    raise HTTPException(404, "mobile_transaction_not_found")
                if transfer_key_origin:
                    from app.mobile_gateway.transfer_keys import authorize_payment

                    body = await authorize_payment(request, session, principal, body, existing)
            elif path.startswith("transfers/requests/"):
                request_id = uuid.UUID(path.split("/")[2])
                res = request.app.state.resources
                try:
                    owner = await res.redis.get(f"bcc:mobile:request:{request_id}")
                except RedisError as exc:
                    raise HTTPException(503, "mobile_unavailable") from exc
                if owner not in (str(principal.subject), str(principal.subject).encode()):
                    raise HTTPException(404, "mobile_transaction_not_found")
                existing = await session.scalar(
                    select(Transaction).where(
                        (Transaction.id == request_id) | (Transaction.request_id == request_id)
                    )
                )
                if existing is not None and existing.sender_id != principal.subject:
                    raise HTTPException(404, "mobile_transaction_not_found")
            elif path.startswith("transfers/"):
                tx = await session.get(Transaction, uuid.UUID(path.split("/")[1]))
                if tx is None or tx.sender_id != principal.subject:
                    raise HTTPException(404, "mobile_transaction_not_found")
            if path == "call-check" and body is not None:
                body["customer_id"] = str(principal.subject)
        # Release the read transaction before the core opens its own transaction.
        # This also prevents deadlock on the single-connection SQLite test pool.
        await session.rollback()
        return await dispatch(request, principal, path, body)

    for proxy_method in ("GET", "POST", "DELETE", "PATCH"):
        app.add_api_route(
            "/mobile/v1/api/{path:path}",
            proxy,
            methods=[proxy_method],
            operation_id=f"mobile_proxy_{proxy_method.lower()}",
        )

    index = WEB_ASSETS / "index.html"
    if index.is_file():
        release = WEB_ASSETS / "release.html"

        def has_android_release() -> bool:
            install = WEB_ASSETS / "install"
            if browser_only or not (install / "index.html").is_file():
                return False
            try:
                manifest = json.loads((install / "release.json").read_text(encoding="utf-8"))
                name = manifest["apk"]
                return (
                    isinstance(name, str)
                    and re.fullmatch(r"Saq-Bol-Android-\d+\.\d+(?:\.\d+)?\.apk", name) is not None
                    and (install / name).is_file()
                    and (install / name).stat().st_size == manifest["bytes"] > 0
                )
            except (OSError, ValueError, TypeError, KeyError):
                return False

        @app.get("/", include_in_schema=False)
        async def release_home() -> Response:
            if not release.is_file():
                return RedirectResponse("/wallet/", status_code=307)
            link = (
                '<a class="secondary" href="/download/">Android APK</a>'
                if has_android_release()
                else ""
            )
            return HTMLResponse(
                release.read_text(encoding="utf-8").replace("<!-- android-download -->", link)
            )

        @app.get("/soc/", include_in_schema=False)
        async def soc_entry() -> RedirectResponse:
            # The shared shell resolves the role from the authenticated server session.
            return RedirectResponse("/wallet/", status_code=307)

        @app.get("/download/", include_in_schema=False)
        async def release_download() -> RedirectResponse:
            if not has_android_release():
                raise HTTPException(503, "release_artifact_not_published")
            return RedirectResponse("/wallet/install/", status_code=307)

        if browser_only:
            # The downloadable team APK connects to a different service than a browser room.
            browser_shell = (
                index.read_text(encoding="utf-8")
                .replace(" data-install>", ">", 1)
                .replace(" data-web-wallet", " data-web-wallet data-jury-wallet", 1)
            )

            @app.api_route("/wallet/", methods=["GET", "HEAD"], include_in_schema=False)
            @app.api_route("/wallet/index.html", methods=["GET", "HEAD"], include_in_schema=False)
            async def browser_wallet() -> HTMLResponse:
                return HTMLResponse(browser_shell)

        app.mount("/wallet", StaticFiles(directory=WEB_ASSETS, html=True), name="connected_wallet")
    return app


def factory() -> FastAPI:
    """uvicorn app.mobile_gateway.app:factory --factory --port 18001"""
    return create_mobile_app()
