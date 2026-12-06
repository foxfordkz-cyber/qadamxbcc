"""Presenter autopilot for the public jury stand.

``POST /api/v1/demo/autopilot`` opens a private synthetic room. Each ``.../next`` call then
moves that room one step along the full protection chain. Every step calls the same routes
a browser calls and reads its result back from the room: the room's own SQLite database,
Redis namespace, risk engine, simulated guardian and SOC queue. Nothing in the response is
staged. ``.../reset`` rebuilds the room from scratch under the same key, so a second run
starts from the same seeded state and gives the same outcome.

The room key is the capability, exactly as in ``/jury/join/{key}``. Jury rooms never reach
real Telegram (``install_jury_contact`` refuses anything but the offline adapter), so the
guardian here is always the room's simulated guardian.
"""

import asyncio
import logging
import os
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, cast

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from app.integrations.telegram.schemas import NotificationState
from app.mobile_gateway.hold_review import escalate_due
from app.mobile_gateway.jury_entry import Lang, RateGate, Role, confirm_page, is_navigation
from app.mobile_gateway.jury_rooms import CONTACT_INBOX, Factory, RoomPool, same_origin

Screen = Literal["client", "guardian", "officer"]
OpenRoom = Callable[[str, Role, Lang | None], Awaitable[Response]]
BASE = "/mobile/v1"
AMOUNT = "450000"
# A catalog payee the seeded client has never paid: new to this sender in every fresh room.
RECIPIENT_PHONE = "+77010000003"
CASES = BASE + "/api/integrations/guardian/soc/cases"
NO_STORE = {"Cache-Control": "no-store"}
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Step:
    key: str
    screen: Screen
    title_kk: str
    title_ru: str
    caption_kk: str
    caption_ru: str


STEPS: tuple[Step, ...] = (
    Step(
        "transfer",
        "client",
        "Қоңырау кезіндегі аударым",
        "Перевод во время звонка",
        "Клиент телефонмен сөйлесіп отырып, жаңа алушыға 450 000 ₸ жібереді.",
        "Клиент говорит по телефону и отправляет 450 000 ₸ новому получателю.",
    ),
    Step(
        "hold",
        "client",
        "Сервер аударымды кідіртті",
        "Сервер поставил перевод на паузу",
        "Ақша кеткен жоқ. Сервер аударымды кідіртіп, себептерін екі тілде түсіндірді.",
        "Деньги не ушли. Сервер поставил перевод на паузу и объяснил причины на двух языках.",
    ),
    Step(
        "call_check",
        "client",
        "«Маған банк қоңырау шалып тұр ма?»",
        "«Мне звонит банк?»",
        "Клиент қоңырауды тексереді. Банк журналында оның нөміріне шығыс қоңырау жоқ.",
        "Клиент проверяет звонок. В журнале банка нет исходящего звонка на его номер.",
    ),
    Step(
        "guardian_notice",
        "guardian",
        "Жақын адамға хабарлама",
        "Уведомление близкому",
        "Сенімді байланыс сұрау алды: сома, алушы және растау мерзімі.",
        "Доверенный контакт получил запрос: сумма, получатель и срок подтверждения.",
    ),
    Step(
        "guardian_scam",
        "guardian",
        "Жақын адам: «Бұл алаяқтар»",
        "Близкий: «Это мошенники»",
        "Сенімді байланыс «Күдік бар» деп жауап береді. Аударым кідірісте қалады.",
        "Доверенный контакт отвечает «Есть подозрение». Перевод остаётся на паузе.",
    ),
    Step(
        "soc_case",
        "officer",
        "SOC-та бір кейс",
        "Один кейс в SOC",
        "Жақын адамның белгісі SOC қызметкеріне бір кейс ашады.",
        "Сигнал близкого открывает один кейс для сотрудника SOC.",
    ),
    Step(
        "officer_decision",
        "officer",
        "Қызметкердің шешімі",
        "Решение сотрудника",
        "SOC қызметкері кейсті жабады: алаяқтық расталды.",
        "Сотрудник SOC закрывает кейс: мошенничество подтверждено.",
    ),
    Step(
        "client_cancel",
        "client",
        "Клиент аударымды тоқтатады",
        "Клиент отменяет перевод",
        "Клиент аударымнан бас тартады. Баланс өзгерген жоқ, ақша есептен шығарылмады.",
        "Клиент отменяет перевод. Баланс не изменился, деньги не списаны.",
    ),
)


class StepError(Exception):
    def __init__(self, detail: str, status: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status = status


@dataclass
class Run:
    generation: int = 0
    results: list[dict[str, Any]] = field(default_factory=list)
    memo: dict[str, Any] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


def as_contact(app: ASGIApp) -> ASGIApp:
    """The room's guardian view, as ``jury_rooms.dispatch`` serves it to an invited browser."""

    async def contact(scope: Scope, receive: Receive, send: Send) -> None:
        state = {**scope.get("state", {}), "jury_contact": True}
        await app({**scope, "state": state}, receive, send)

    return contact


class Driver:
    """Calls the room in-process, with the same paths and sessions a browser would use."""

    def __init__(self, room: ASGIApp, run: Run, seed: uuid.UUID) -> None:
        self.room = room
        # A jury room is a FastAPI app; its state holds the session issuer and resources.
        self.state: Any = cast(Any, room).state
        self.run = run
        self.memo = run.memo
        self.seed = seed
        self.http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=room), base_url="http://autopilot.internal"
        )
        self.contact = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=as_contact(room)),
            base_url="http://autopilot.internal",
        )

    async def __aenter__(self) -> "Driver":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.http.aclose()
        await self.contact.aclose()

    async def token(self, role: Role, *, fresh: bool = False) -> str:
        key = "token:" + role
        if fresh or key not in self.memo:
            session = await self.state.issue_demo_session(role)
            self.memo[key] = str(session["token"])
        return cast(str, self.memo[key])

    async def call(
        self,
        method: str,
        path: str,
        role: Role,
        *,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        for attempt in range(2):
            auth = {"Authorization": "Bearer " + await self.token(role, fresh=attempt > 0)}
            reply = await self.http.request(
                method, path, json=json, headers={**auth, **(headers or {})}
            )
            if reply.status_code != 401:
                break
        if not reply.is_success:
            raise StepError(f"{method} {path.split('?')[0]}", reply.status_code)
        return reply.json()

    @property
    def transaction(self) -> str:
        return cast(str, self.memo["transaction_id"])

    async def notice(self) -> dict[str, Any]:
        path = f"{BASE}/api/trusted-contacts/transactions/{self.transaction}/notifications"
        notices = cast(list[dict[str, Any]], await self.call("GET", path, "client"))
        if not notices:
            raise StepError("guardian_notice_missing")
        return notices[-1]

    async def status(self) -> str:
        tx = await self.call("GET", f"{BASE}/api/transfers/{self.transaction}", "client")
        return cast(str, tx["status"])

    async def prepare(self) -> None:
        """Room setup before step 1: the client has already chosen the room's guardian.

        It also signs both roles in, so the steps measure the protection chain itself.
        """
        policy = BASE + "/protection/second-confirmation"
        config = await self.call("GET", policy, "client")
        if not config["contacts"]:
            raise StepError("guardian_unavailable")
        guardian = config["contacts"][0]
        # Enabling the same contact again is a no-op.
        await self.call(
            "POST", policy, "client", json={"action": "enable", "contact_id": guardian["id"]}
        )
        account = await self.call("GET", BASE + "/account", "client")
        self.memo["opening_balance"] = account["balance"]
        self.memo["guardian"] = guardian["alias"]
        await self.token("officer")

    async def transfer(self) -> dict[str, Any]:
        reply = await self.call(
            "POST",
            BASE + "/api/transfers/evaluate",
            "client",
            json={
                # Fixed per run: a retried step returns the same transfer, not a second one.
                "request_id": str(uuid.uuid5(self.seed, "transfer")),
                "recipient_phone": RECIPIENT_PHONE,
                "amount": AMOUNT,
                "context": {"active_call": True},
            },
        )
        self.memo["transaction_id"] = reply["transaction_id"]
        return {
            "transaction_id": reply["transaction_id"],
            "amount_kzt": int(AMOUNT),
            "active_call": True,
            "is_new_recipient": reply["is_new_recipient"],
            "guardian": self.memo["guardian"],
            "status": reply["status"],
            "opening_balance": self.memo["opening_balance"],
        }

    async def hold(self) -> dict[str, Any]:
        tx = await self.call("GET", f"{BASE}/api/transfers/{self.transaction}", "client")
        if tx["status"] != "cooling_off":
            raise StepError("transfer_not_held")
        return {
            "status": tx["status"],
            "risk_score": tx["risk_score"],
            "cooling_off_until": tx["cooling_off_until"],
            "codes": [reason["code"] for reason in tx["reasons"]],
            "headline_kk": tx["headline_kk"],
            "headline_ru": tx["headline_ru"],
            "reasons_kk": tx["reasons_kk"][:3],
            "reasons_ru": tx["reasons_ru"][:3],
        }

    async def call_check(self) -> dict[str, Any]:
        check = await self.call("POST", BASE + "/api/call-check", "client", json={})
        return {
            "check_id": check["check_id"],
            "verified": check["verified"],
            "message_kk": check["message_kk"],
            "message_ru": check["message_ru"],
        }

    async def guardian_notice(self) -> dict[str, Any]:
        # Opening the guardian inbox delivers queued requests through the offline adapter.
        inbox = await self.contact.get(CONTACT_INBOX)
        if inbox.status_code != 200:
            raise StepError("guardian_inbox", inbox.status_code)
        notice = await self.notice()
        self.memo["notice_id"] = notice["id"]
        return {
            "notice_id": notice["id"],
            "state": notice["state"],
            "channel": "simulated_guardian",
            "expires_at": notice["expires_at"],
        }

    async def guardian_scam(self) -> dict[str, Any]:
        notice = await self.notice()
        if notice["state"] != NotificationState.SUSPICION:
            answer = await self.contact.post(f"{CONTACT_INBOX}/{self.memo['notice_id']}/suspect")
            if answer.status_code != 303:
                raise StepError("guardian_answer", answer.status_code)
            notice = await self.notice()
        return {"answer": "suspect", "state": notice["state"], "transfer": await self.status()}

    async def soc_case(self) -> dict[str, Any]:
        # The room's monitor runs the same check every 15 s; the autopilot does not wait.
        await escalate_due(self.state.resources.session_factory)
        case_id = str(uuid.uuid5(uuid.UUID(self.transaction), "saqbol:hold-review"))
        case = await self.call("GET", f"{CASES}/{case_id}", "officer")
        queue = await self.call("GET", CASES, "officer")
        self.memo["case_id"] = case_id
        return {
            "case_id": case_id,
            "source": case["source"],
            "state": case["state"],
            "version": case["version"],
            "open_cases": len(queue["items"]),
        }

    async def officer_decision(self) -> dict[str, Any]:
        case = await self.call("GET", f"{CASES}/{self.memo['case_id']}", "officer")
        if case["state"] != "CLOSED":
            case = await self.call(
                "POST",
                f"{CASES}/{self.memo['case_id']}/actions",
                "officer",
                json={
                    "expected_version": case["version"],
                    "action": "transition",
                    "state": "CLOSED",
                    "reason": "confirmed_fraud",
                },
                headers={"Idempotency-Key": str(uuid.uuid5(self.seed, "officer-decision"))},
            )
        return {"state": case["state"], "reason": "confirmed_fraud", "version": case["version"]}

    async def client_cancel(self) -> dict[str, Any]:
        status = await self.status()
        if status == "cooling_off":
            cancelled = await self.call(
                "POST", f"{BASE}/api/transfers/{self.transaction}/cancel", "client", json={}
            )
            status = cancelled["status"]
        account = await self.call("GET", BASE + "/account", "client")
        return {
            "status": status,
            "opening_balance": self.memo["opening_balance"],
            "balance": account["balance"],
            "balance_unchanged": account["balance"] == self.memo["opening_balance"],
            "active_pause": account.get("active_pause"),
        }


def public(step: int, item: Step) -> dict[str, Any]:
    return {
        "step": step,
        "key": item.key,
        "screen": item.screen,
        "title_kk": item.title_kk,
        "title_ru": item.title_ru,
        "caption_kk": item.caption_kk,
        "caption_ru": item.caption_ru,
    }


def install_autopilot(app: FastAPI, pool: RoomPool, factory: Factory, open_room: OpenRoom) -> None:
    runs: dict[str, Run] = {}
    create_gate = RateGate(per_peer=3, total=20)
    step_gate = RateGate(per_peer=90, total=600)

    def peer(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def limited() -> JSONResponse:
        return JSONResponse(
            {"detail": "demo_rate_limited"}, 429, headers={"Retry-After": "60", **NO_STORE}
        )

    def missing() -> JSONResponse:
        return JSONResponse({"detail": "autopilot_room_not_found"}, 404, headers=NO_STORE)

    def origin(request: Request) -> str:
        return (os.getenv("BCC_JURY_PUBLIC_ORIGIN") or str(request.base_url)).rstrip("/")

    def state(request: Request, key: str, run: Run) -> dict[str, Any]:
        room = pool.rooms[key]
        host = origin(request)
        done = len(run.results)
        steps = [
            {
                **public(number, item),
                "status": "done" if number <= done else "pending",
                **(run.results[number - 1] if number <= done else {}),
            }
            for number, item in enumerate(STEPS, start=1)
        ]
        return {
            "room": key,
            "run": run.generation + 1,
            "step": done,
            "total": len(STEPS),
            "done": done == len(STEPS),
            "next": public(done + 1, STEPS[done]) if done < len(STEPS) else None,
            "steps": steps,
            "links": {
                "client": f"{host}/jury/autopilot/{key}/open/client",
                "officer": f"{host}/jury/autopilot/{key}/open/officer",
                # Opens the guardian's inbox; use a separate browser profile or a private window.
                "guardian": f"{host}/jury/invite-contact/{room.contact_invite}",
            },
            "simulated": True,
        }

    def respond(request: Request, key: str, run: Run, status: int = 200) -> JSONResponse:
        return JSONResponse(state(request, key, run), status, headers=NO_STORE)

    def unavailable() -> JSONResponse:
        return JSONResponse(
            {"detail": "room_unavailable"}, 503, headers={"Retry-After": "60", **NO_STORE}
        )

    def seed_for(key: str, run: Run) -> uuid.UUID:
        return uuid.uuid5(uuid.NAMESPACE_URL, f"saqbol:autopilot:{key}:{run.generation}")

    async def prepare(key: str, run: Run) -> bool:
        with pool.borrow(key) as room:
            if room is None:
                return False
            try:
                async with Driver(room.app, run, seed_for(key, run)) as driver:
                    await driver.prepare()
            except StepError:
                log.error("Autopilot room setup failed")
                return False
        return True

    @app.post("/api/v1/demo/autopilot")
    async def create(request: Request) -> JSONResponse:
        if not create_gate.admit(peer(request)):
            return limited()
        for stale in [key for key in runs if key not in pool.rooms]:
            runs.pop(stale)
        try:
            key = await pool.create(factory=factory)
        except Exception:
            key = None
        if key is None:
            return unavailable()
        run = runs[key] = Run()
        if not await prepare(key, run):
            runs.pop(key, None)
            return unavailable()
        with pool.borrow(key):
            return respond(request, key, run, 201)

    @app.get("/api/v1/demo/autopilot/{key}/state")
    async def read(key: str, request: Request) -> JSONResponse:
        run = runs.get(key)
        with pool.borrow(key) as room:
            if room is None or run is None:
                return missing()
            return respond(request, key, run)

    @app.post("/api/v1/demo/autopilot/{key}/next")
    async def advance(key: str, request: Request, step: int | None = None) -> JSONResponse:
        if not step_gate.admit(peer(request)):
            return limited()
        run = runs.get(key)
        if run is None:
            return missing()
        async with run.lock:
            with pool.borrow(key) as room:
                if room is None:
                    return missing()
                done = len(run.results)
                if done == len(STEPS) or (step is not None and step <= done):
                    # Repeating a finished step returns its stored result; nothing runs twice.
                    return respond(request, key, run)
                if step is not None and step != done + 1:
                    return JSONResponse(
                        {"detail": "step_out_of_order", "expected": done + 1}, 409, headers=NO_STORE
                    )
                item = STEPS[done]
                seed = seed_for(key, run)
                started = time.perf_counter()
                try:
                    async with Driver(room.app, run, seed) as driver:
                        result = await cast(
                            Callable[[], Awaitable[dict[str, Any]]], getattr(driver, item.key)
                        )()
                except StepError as failure:
                    return JSONResponse(
                        {
                            "detail": "autopilot_step_failed",
                            "step": done + 1,
                            "key": item.key,
                            "reason": failure.detail,
                            "upstream_status": failure.status,
                        },
                        409,
                        headers=NO_STORE,
                    )
                latency = round((time.perf_counter() - started) * 1000, 1)
                run.results.append({"latency_ms": latency, "result": result})
                return respond(request, key, run)

    @app.post("/api/v1/demo/autopilot/{key}/reset")
    async def reset(key: str, request: Request) -> JSONResponse:
        if not step_gate.admit(peer(request)):
            return limited()
        run = runs.get(key)
        if run is None:
            return missing()
        async with run.lock:
            try:
                renewed = await pool.recycle(key, factory)
            except Exception:
                renewed = False
            run.generation += 1
            run.results.clear()
            run.memo.clear()
            if not renewed or not await prepare(key, run):
                runs.pop(key, None)
                return unavailable()
            with pool.borrow(key):
                return respond(request, key, run)

    def chosen(key: str, role: str, lang: str | None) -> tuple[Role, Lang | None] | None:
        if key not in runs or role not in ("client", "officer") or lang not in (None, "kk", "ru"):
            return None
        return cast(Role, role), cast(Lang | None, lang)

    @app.get("/jury/autopilot/{key}/open/{role}")
    async def open_screen(
        key: str, role: str, request: Request, lang: str | None = None
    ) -> Response:
        picked = chosen(key, role, lang)
        if picked is None:
            return missing()
        if not is_navigation(request):
            # Link previews get a button instead of a signed-in session.
            query = f"?lang={lang}" if lang else ""
            return confirm_page(
                f"/jury/autopilot/{key}/open/{role}{query}", picked[0], picked[1] or "kk"
            )
        return await open_room(key, *picked)

    @app.post("/jury/autopilot/{key}/open/{role}")
    async def open_confirmed(
        key: str, role: str, request: Request, lang: str | None = None
    ) -> Response:
        picked = chosen(key, role, lang)
        if picked is None:
            return missing()
        if not same_origin(request):
            return JSONResponse({"detail": "same_origin_required"}, 403)
        return await open_room(key, *picked)
