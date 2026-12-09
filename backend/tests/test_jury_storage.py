import asyncio
import os
import re
import shutil
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from tempfile import TemporaryDirectory

import fakeredis
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from app.mobile_gateway.config import MobileSettings
from app.mobile_gateway.passwords import encode
from scripts.jury_wallet import JuryStorage, private_redis

BASE = "/mobile/v1"


async def test_room_key_and_signed_partner_advisory(
    rooms: Path, connect: Callable[[int], Redis]
) -> None:
    from datetime import timedelta

    from sqlalchemy import select

    from app.db.base import utcnow
    from app.integrations.cases.models import CaseEvent, FraudCase
    from app.mobile_gateway.app import digest
    from app.mobile_gateway.protection_models import SignedIntent, TransferKey
    from app.mobile_gateway.transfer_keys import payment_terms

    storage = jury_storage(rooms, connect)
    origin = "http://localhost:18003"
    async with (
        storage.history_room(1) as room,
        AsyncClient(transport=ASGITransport(app=room), base_url=origin) as http,
    ):
        owner = await sign_in(http, "client_demo", "customer fixture")
        officer = await sign_in(http, "admin_demo", "officer fixture")
        web = {**owner, "Origin": origin, "X-Qadam-Web": "1"}
        key = BASE + "/protection/transfer-key/"
        assert (await http.get(BASE + "/account", headers=owner)).json()["supports_transfer_key"]
        assert (await http.post(key + "register/options", headers=officer)).status_code == 403
        assert (await http.post(key + "register/options", headers=owner)).status_code == 403
        opts = (await http.post(key + "register/options", headers=web)).json()
        assert opts["publicKey"]["authenticatorSelection"]["userVerification"] == "required"
        bad = {"ceremony": opts["ceremony"], "credential": {}}
        assert (await http.post(key + "register/finish", json=bad, headers=web)).status_code == 422
        assert (await http.post(key + "register/finish", json=bad, headers=web)).status_code == 409
        async with room.state.resources.session_factory() as db:
            db.add(
                TransferKey(
                    owner_id=storage.mobile.customer_id,
                    credential_id=b"test-id",
                    public_key=b"public-fixture",
                    sign_count=0,
                )
            )
            case_id = await db.scalar(
                select(CaseEvent.case_id).where(
                    CaseEvent.result["reason"].as_string() == "confirmed_fraud"
                )
            )
            assert case_id
            await db.commit()
        request_id = (await http.post(BASE + "/requests", headers=owner)).json()["request_id"]
        body = {"recipient_phone": "+77010000002", "request_id": request_id, "amount": "1250.25"}
        assert (
            await http.post(BASE + "/api/transfers/evaluate", json=body, headers=owner)
        ).status_code == 428
        options = (await http.post(key + "payment/options", json=body, headers=web)).json()
        assert options["publicKey"]["userVerification"] == "required"
        async with room.state.resources.session_factory() as db:
            approved, _ = await payment_terms(db, storage.mobile.customer_id, body)
            grant = SignedIntent(
                **approved.model_dump(),
                owner_id=storage.mobile.customer_id,
                session_hash=digest(owner["Authorization"].removeprefix("Bearer ")),
                verified_at=utcnow(),
            )
            db.add(grant)
            await db.commit()
        evaluate = BASE + "/api/transfers/evaluate"
        for changed in (
            {"amount": "1250.26"},
            {"recipient_phone": "+77010000003"},
            {"context": {"active_call": True}},
        ):
            assert (
                await http.post(evaluate, json=body | changed, headers=owner)
            ).status_code == 428
        another_session = await sign_in(http, "client_demo", "customer fixture")
        assert (await http.post(evaluate, json=body, headers=another_session)).status_code == 428
        async with room.state.resources.session_factory() as db:
            intent = await db.get(SignedIntent, uuid.UUID(request_id))
            assert intent
            intent.verified_at = utcnow() - timedelta(minutes=3)
            await db.commit()
        assert (await http.post(evaluate, json=body, headers=owner)).status_code == 428
        # A signed payment still carries the typed PIN to the core, unmasked.
        pins = {"pin": "4821", "duress_pin": "1357"}
        saved = await http.put(BASE + "/protection/pin", json=pins, headers=owner)
        assert saved.status_code == 200, saved.text
        async with room.state.resources.session_factory() as db:
            intent = await db.get(SignedIntent, uuid.UUID(request_id))
            assert intent
            intent.verified_at = utcnow()
            await db.commit()
        wrong = await http.post(evaluate, json=body | {"pin": "0000"}, headers=owner)
        assert wrong.status_code == 403, wrong.text
        assert wrong.json() == {"detail": "pin_invalid"}
        paid = await http.post(evaluate, json=body | {"pin": "4821"}, headers=owner)
        assert paid.status_code == 200, paid.text
        route = BASE + f"/wallet/cases/{case_id}/partner-signal"
        assert (await http.get(route, headers=owner)).status_code == 403
        # Bring this old synthetic history finding inside the advisory's 24-hour window.
        async with room.state.resources.session_factory() as db:
            case = await db.get(FraudCase, case_id)
            assert case
            event = await db.scalar(
                select(CaseEvent).where(
                    CaseEvent.case_id == case.id, CaseEvent.version == case.version
                )
            )
            assert event
            event.created_at = utcnow() - timedelta(minutes=3)
            await db.commit()
        report = (await http.get(route, headers=officer)).json()
        assert report["state"] == "review"
        assert str(case_id) not in str(report)
        action = BASE + f"/api/integrations/guardian/soc/cases/{case_id}/actions"
        reopened = await http.post(
            action,
            headers={**officer, "Idempotency-Key": str(uuid.uuid4())},
            json={
                "action": "transition",
                "state": "IN_REVIEW",
                "reason": "reopened",
                "expected_version": report["version"],
            },
        )
        assert reopened.status_code == 200
        next_report = (await http.get(route, headers=officer)).json()
        assert next_report["state"] == "withdrawn"
        assert next_report["reference"] == report["reference"]
        assert next_report["challenge"] != report["challenge"]


async def test_original_credit_certificate_and_review(
    rooms: Path, connect: Callable[[int], Redis]
) -> None:
    storage = jury_storage(rooms, connect)
    async with (
        storage.history_room(1) as room,
        AsyncClient(transport=ASGITransport(app=room), base_url="http://localhost:18003") as http,
    ):
        owner = await sign_in(http, "client_demo", "customer fixture")
        staff = await sign_in(http, "admin_demo", "officer fixture")
        payments = (
            await http.get(BASE + "/wallet/operations?direction=incoming", headers=owner)
        ).json()["items"]
        identity = payments[0]["transaction_id"]
        route = BASE + f"/wallet/disputes/{identity}"
        assert (
            await http.post(
                route + "/report",
                json={"action": "report_redirect", "confirmed": True},
                headers=owner,
            )
        ).status_code == 200
        receipt = (await http.get(route + "/statement", headers=owner)).json()
        assert receipt["statement"]["restricted_amount"] == receipt["statement"]["original_amount"]
        assert (await http.post(route + "/verify", json=receipt, headers=staff)).json() == {
            "authentic": True,
            "current": True,
        }
        changed = {**receipt, "statement": {**receipt["statement"], "restricted_amount": "0.00"}}
        unsigned = {**receipt, "statement": {**receipt["statement"], "extra_claim": "unknown"}}
        assert (await http.post(route + "/verify", json=unsigned, headers=staff)).status_code == 422
        assert (await http.post(route + "/verify", json=changed, headers=staff)).json() == {
            "authentic": False,
            "current": False,
        }
        decision = {"decision": "clear", "stage": "reported", "confirmed": True}
        assert (await http.post(route + "/review", json=decision, headers=owner)).status_code == 403
        closed = (await http.post(route + "/review", json=decision, headers=staff)).json()
        assert closed["statement"]["restricted_amount"] == "0.00"
        assert (await http.post(route + "/verify", json=receipt, headers=owner)).json() == {
            "authentic": True,
            "current": False,
        }


async def test_first_hour_queue_follows_report_time_and_only_staff_actions(
    rooms: Path, connect: Callable[[int], Redis]
) -> None:
    from datetime import datetime, timedelta

    from app.db.base import utcnow
    from app.integrations.cases.models import CaseEvent, FraudCase
    from app.integrations.models import GuardianReport

    storage = jury_storage(rooms, connect)
    now = utcnow()
    async with (
        storage.room(1) as room,
        AsyncClient(transport=ASGITransport(app=room), base_url="http://localhost") as http,
    ):
        owner = await sign_in(http, "client_demo", "customer fixture")
        officer = await sign_in(http, "admin_demo", "officer fixture")
        cases = []
        async with room.state.resources.session_factory() as db:
            for age, state in [(25, "NEW"), (75, "NEW"), (85, "CLOSED")]:
                identity = uuid.uuid4()
                report = GuardianReport(
                    id=identity,
                    owner_id=storage.mobile.customer_id,
                    idempotency_key=uuid.uuid4(),
                    content_hash=identity.hex,
                    category="other",
                    state="SUBMITTED",
                    created_at=now - timedelta(minutes=age),
                    expires_at=now + timedelta(days=1),
                )
                case = FraudCase(
                    id=uuid.uuid4(),
                    report_id=identity,
                    source="guardian_timeout",
                    category="other",
                    state=state,
                    created_at=now - timedelta(minutes=5),
                    expires_at=report.expires_at,
                )
                db.add_all([report, case])
                await db.flush()
                db.add(
                    CaseEvent(
                        case_id=case.id,
                        key=uuid.uuid4(),
                        version=1,
                        actor_id=identity,
                        actor_role="system",
                        code="OPENED",
                        state=state,
                        request_hash=identity.hex,
                        result={},
                        created_at=case.created_at,
                    )
                )
                cases.append(str(case.id))
            await db.commit()
        queue = BASE + "/wallet/cases?awaiting_first_action=true"
        assert (await http.get(queue, headers=owner)).status_code == 403
        snapshot = (await http.get(queue, headers=officer)).json()
        before = snapshot["items"]
        assert [r["id"] for r in before] == [cases[1], cases[0]]
        assert before[0]["first_staff_action_at"] is None
        sampled = datetime.fromisoformat(snapshot["sampled_at"])
        assert datetime.fromisoformat(before[0]["first_action_due_at"]) < sampled
        assert datetime.fromisoformat(before[1]["first_action_due_at"]) > sampled
        route = BASE + f"/api/integrations/guardian/soc/cases/{cases[1]}/actions"
        changed = await http.post(
            route,
            headers={**officer, "Idempotency-Key": str(uuid.uuid4())},
            json={
                "action": "transition",
                "state": "IN_REVIEW",
                "reason": "review_started",
                "expected_version": 1,
            },
        )
        assert changed.is_success, changed.text
        assert [r["id"] for r in (await http.get(queue, headers=officer)).json()["items"]] == [
            cases[0]
        ]
        history = (await http.get(BASE + "/wallet/cases", headers=officer)).json()["items"]
        handled = next(r for r in history if r["id"] == cases[1])
        assert datetime.fromisoformat(handled["first_staff_action_at"]) >= now


async def sign_in(http: AsyncClient, login: str, password: str) -> dict[str, str]:
    reply = await http.post(BASE + "/auth/login", json={"login": login, "password": password})
    assert reply.status_code == 200
    return {"Authorization": "Bearer " + reply.json()["token"]}


@pytest.fixture(params=["memory", "unix"])
async def connect(request: pytest.FixtureRequest) -> AsyncIterator[Callable[[int], Redis]]:
    if request.param == "memory":
        server = fakeredis.FakeServer()
        yield lambda slot: fakeredis.FakeAsyncRedis(server=server, db=slot)
        return
    if os.name == "nt" or not shutil.which("redis-server"):
        pytest.skip("A private redis-server with Unix sockets is required")
    # Always launch a dedicated daemon. A slot must never flush an ambient test database.
    with TemporaryDirectory(prefix="saq-test-") as folder, private_redis(Path(folder)) as socket:

        def client(slot: int) -> Redis:
            return Redis(unix_socket_path=str(socket), db=slot)

        async with client(0) as readiness:
            async with asyncio.timeout(10):
                while True:
                    try:
                        await readiness.ping()
                        break
                    except RedisConnectionError:
                        await asyncio.sleep(0.05)
        yield client


def jury_storage(directory: Path, connect: Callable[[int], Redis]) -> JuryStorage:
    mobile = MobileSettings(
        enabled=True,
        auth_mode="password",
        ephemeral_store=True,
        client_hash=SecretStr(encode("customer fixture")),
        admin_hash=SecretStr(encode("officer fixture")),
        platform_hash=SecretStr(encode("platform fixture")),
    )
    return JuryStorage(directory, connect, mobile)


@pytest.fixture
def rooms(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from app.mobile_gateway import app as gateway

    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "index.html").write_text("<html data-web-wallet data-install><body></body></html>")
    monkeypatch.setattr(gateway, "WEB_ASSETS", assets)
    directory = tmp_path / "rooms"
    directory.mkdir()
    return directory


async def test_active_rooms_and_reused_slot_isolate_sessions_sql_and_risk_state(
    rooms: Path,
    connect: Callable[[int], Redis],
) -> None:
    storage = jury_storage(rooms, connect)
    async with (
        storage.room(2) as second,
        AsyncClient(transport=ASGITransport(app=second), base_url="http://local") as other,
    ):
        async with (
            storage.room(1) as first,
            AsyncClient(transport=ASGITransport(app=first), base_url="http://local") as http,
        ):
            for url in ("/wallet/", "/wallet/index.html"):
                shell = await http.get(url)
                assert shell.status_code == 200
                assert "data-web-wallet" in shell.text
                assert "data-jury-wallet" in shell.text
                assert "SaqBol-Officer-2026" not in shell.text
                assert "data-install" not in shell.text
            customer = await sign_in(http, "client_demo", "customer fixture")
            officer = await sign_in(http, "admin_demo", "officer fixture")
            platform = await sign_in(http, "platform_demo", "platform fixture")
            path = BASE + "/wallet/soc?days=7&include_policy=true"
            for role in (customer, platform):
                assert (await http.get(path, headers=role)).status_code == 403
            review = (await http.get(path, headers=officer)).json()["policy_comparison"]
            assert [row["threshold"] for row in review["policies"]] == [None, 25, 30, 35, 40]
            overview = (await http.get(BASE + "/wallet/soc?days=7", headers=officer)).json()
            assert "policy_comparison" not in overview
            simulator = BASE + "/wallet/soc/threshold-simulation?days=30&hold=35&block=80"
            for role in (customer, platform):
                assert (await http.get(simulator, headers=role)).status_code == 403
            inverted = BASE + "/wallet/soc/threshold-simulation?days=30&hold=80&block=35"
            assert (await http.get(inverted, headers=officer)).status_code == 422
            replay = (await http.get(simulator, headers=officer)).json()
            assert replay["current"]["hold_threshold"] == 40
            assert replay["current"]["block_threshold"] == 75
            assert replay["proposed"]["hold_threshold"] == 35
            assert replay["proposed"]["block_threshold"] == 80
            assert replay == (await http.get(simulator, headers=officer)).json()
            staff = (await http.get(BASE + "/admin/staff", headers=platform)).json()["items"][0]
            change = await http.patch(
                BASE + "/admin/staff/" + staff["subject"],
                headers=platform,
                json={"enabled": False, "expected_version": staff["version"]},
            )
            assert change.status_code == 200
            assert (await http.get(BASE + "/session", headers=officer)).status_code == 401
            assert (await other.get(BASE + "/session", headers=customer)).status_code == 401
            await sign_in(other, "admin_demo", "officer fixture")
            first.state.resources.engine.graph.add_account("only-first", label="fixture")
            await first.state.resources.redis.set("velocity-fixture", "1")
            assert await second.state.resources.redis.get("velocity-fixture") is None
            assert "only-first" not in second.state.resources.engine.graph
            assert second.state.resources.engine.model is first.state.resources.engine.model
            with pytest.raises(ValueError, match="active"):
                async with storage.room(1):
                    pytest.fail("A live slot cannot be reset")

        async with (
            storage.room(1) as replacement,
            AsyncClient(transport=ASGITransport(app=replacement), base_url="http://local") as fresh,
        ):
            assert (await fresh.get(BASE + "/session", headers=customer)).status_code == 401
            assert await replacement.state.resources.redis.get("velocity-fixture") is None
            assert "only-first" not in replacement.state.resources.engine.graph
            await sign_in(fresh, "admin_demo", "officer fixture")
            platform = await sign_in(fresh, "platform_demo", "platform fixture")
            assert (await fresh.get(BASE + "/admin/staff", headers=platform)).json()["audit"] == []
    assert await asyncio.to_thread(lambda: list(rooms.iterdir())) == []


async def test_room_contact_can_approve_only_its_own_request(
    rooms: Path, connect: Callable[[int], Redis]
) -> None:
    from app.mobile_gateway.jury_rooms import CONTACT_INBOX, create_jury_app

    host = "https://jury.test"
    origin = {"Origin": host}
    app = create_jury_app(jury_storage(rooms, connect).room)
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url=host) as client,
        AsyncClient(transport=transport, base_url=host) as contact,
        AsyncClient(transport=transport, base_url=host) as unrelated,
    ):
        assert (await client.post("/jury/start", headers=origin)).status_code == 303
        invite = re.search(
            r'href="(/jury/invite-contact/[\w-]+)"', (await client.get("/jury")).text
        )
        assert invite is not None
        assert (await client.get(invite[1])).status_code == 409
        assert (await contact.get(invite[1])).headers["location"] == CONTACT_INBOX
        assert (await contact.get(BASE + "/account")).status_code == 401
        assert (await client.get(CONTACT_INBOX)).status_code == 403
        assert "Запросов пока нет" in (await contact.get(CONTACT_INBOX + "?lang=ru")).text
        access = await sign_in(client, "client_demo", "customer fixture")
        opening_balance = (await client.get(BASE + "/account", headers=access)).json()["balance"]
        policy = BASE + "/protection/second-confirmation"
        config = (await client.get(policy, headers=access)).json()
        assert len(config["contacts"]) == 1
        enabled = await client.post(
            policy,
            headers=access,
            json={"action": "enable", "contact_id": config["contacts"][0]["id"]},
        )
        assert enabled.status_code == 200, enabled.text
        held = await client.post(
            BASE + "/api/transfers/evaluate",
            headers=access,
            json={
                "request_id": str(uuid.uuid4()),
                "recipient_phone": "+77010000003",
                "amount": "250000",
                "context": {},
            },
        )
        assert held.status_code == 200, held.text
        assert held.json()["status"] == "cooling_off"
        assert "FAMILY_APPROVAL_REQUIRED" in {r["code"] for r in held.json()["reasons"]}
        listing = (await contact.get(CONTACT_INBOX + "?lang=ru")).text
        assert "250 000 ₸" in listing
        assert "Алексей" in listing
        decision = re.search(r'action="([^"]+/approve\?lang=ru)"', listing)
        assert decision is not None
        assert (await client.post(decision[1], headers=origin)).status_code == 403
        assert (await unrelated.post(decision[1], headers=origin)).status_code == 403
        assert (await contact.post(decision[1])).status_code == 403
        assert (await contact.post(decision[1], headers=origin)).status_code == 303
        assert (await contact.get(BASE + "/inbox")).status_code == 401
        events = (await client.get(BASE + "/inbox", headers=access)).json()["items"]
        confirmations = [item for item in events if item["state"] == "FAMILY_APPROVAL_RECORDED"]
        assert len(confirmations) == 1
        assert confirmations[0]["kind"] == "transfer"
        assert confirmations[0]["object_id"] == held.json()["transaction_id"]
        assert set(confirmations[0]) == {"kind", "object_id", "state", "time"}
        assert "Клиенттің шешімі күтілуде" in (await contact.get(CONTACT_INBOX)).text
        balance = (await client.get(BASE + "/account", headers=access)).json()
        assert balance["active_pause"] == held.json()["transaction_id"]
        followup = (await contact.get(CONTACT_INBOX + "?lang=ru")).text
        suspect = re.search(r'action="([^"]+/suspect\?lang=ru)"', followup)
        assert suspect is not None
        assert (await contact.post(suspect[1], headers=origin)).status_code == 303
        assert "О подозрении сообщили" in (await contact.get(CONTACT_INBOX + "?lang=ru")).text
        officer = await sign_in(client, "admin_demo", "officer fixture")
        cases = BASE + "/api/integrations/guardian/soc/cases"
        for _ in range(30):
            rows = (await client.get(cases, headers=officer)).json()["items"]
            if rows:
                break
            await asyncio.sleep(1)
        assert len(rows) == 1
        case = rows[0]
        assert case["source"] == "guardian_signal"
        response = await client.post(
            cases + "/" + case["id"] + "/actions",
            headers={**officer, "Idempotency-Key": str(uuid.uuid4())},
            json={
                "expected_version": case["version"],
                "action": "transition",
                "state": "CLOSED",
                "reason": "confirmed_fraud",
            },
        )
        assert response.is_success, response.text
        resolution = (
            await client.get(BASE + "/reports/" + case["report_id"] + "/callback", headers=access)
        ).json()["resolution"]
        assert resolution["operation"]["transaction_id"] == held.json()["transaction_id"]
        assert resolution["outcome"] == "confirmed_fraud"
        assert resolution["balance"] == opening_balance
        path = BASE + "/api/trusted-contacts/" + config["contacts"][0]["id"]
        # Removing the guardian waits 24 hours; the room's client can change their mind.
        removal = await client.delete(path, headers=access)
        assert removal.status_code == 200
        assert removal.json()["state"] == "CONTACT_VERIFIED"
        assert removal.json()["revoke_at"]
        kept = await client.post(path + "/keep", headers=access, json={})
        assert kept.status_code == 200
        assert kept.json()["revoke_at"] is None


async def test_history_room_keeps_shared_baseline_and_isolates_its_case_catalog(
    rooms: Path, connect: Callable[[int], Redis]
) -> None:
    from app.mobile_gateway.demo_catalog import SAVED_TRANSFERS
    from app.mobile_gateway.jury_rooms import ROOM_COOKIE, create_jury_app
    from scripts.seed_bcc import SENDER_ID

    host = "https://jury.test"
    origin = {"Origin": host}
    storage = jury_storage(rooms, connect)
    app = create_jury_app(storage.room, history_factory=storage.history_room)
    transport = ASGITransport(app=app)
    guardian = BASE + "/api/integrations/guardian"
    cases_url = guardian + "/soc/cases"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url=host) as history,
        AsyncClient(transport=transport, base_url=host) as standard,
    ):
        assert (await history.post("/jury/start/history", headers=origin)).status_code == 303
        assert (await standard.post("/jury/start", headers=origin)).status_code == 303
        initial_key = history.cookies[ROOM_COOKIE]
        for path in ("/jury/start/history", "/jury/start"):
            assert (await history.post(path, headers=origin)).status_code == 303
            assert history.cookies[ROOM_COOKIE] == initial_key
        owner = await sign_in(history, "client_demo", "customer fixture")
        soc = await sign_in(history, "admin_demo", "officer fixture")
        other_owner = await sign_in(standard, "client_demo", "customer fixture")
        other_soc = await sign_in(standard, "admin_demo", "officer fixture")
        account = (await history.get(BASE + "/account", headers=owner)).json()
        other_account = (await standard.get(BASE + "/account", headers=other_owner)).json()
        assert len(account["recipients"]) == 7
        assert {r["payee_ref"] for r in account["recipients"] if "payee_ref" in r} == set(
            SAVED_TRANSFERS
        )
        assert len(other_account["recipients"]) == 3
        assert account["balance"] == other_account["balance"]
        assert account["telegram_mode"] == "fake"
        assert (await standard.get(BASE + "/account", headers=owner)).status_code == 401
        cases = (await history.get(cases_url, headers=soc)).json()["items"]
        assert len(cases) == 10
        assert (await standard.get(cases_url, headers=other_soc)).json()["items"] == []
        policy_path = BASE + "/wallet/soc?days=7&include_policy=true"
        review = (await history.get(policy_path, headers=soc)).json()["policy_comparison"]
        assert review["fraud_labelled"] == review["legitimate_labelled"] == 1
        assert review["label_coverage"] == 2 / review["evaluated"]
        assert review["evaluated"] >= 2
        assert any(row["missed_fraud"] == 0 for row in review["policies"])
        assert any(row["false_per_1000_legitimate"] == 1000 for row in review["policies"])
        other_review = (await standard.get(policy_path, headers=other_soc)).json()[
            "policy_comparison"
        ]
        assert other_review["fraud_labelled"] == other_review["legitimate_labelled"] == 0

        first_transfer = str(SAVED_TRANSFERS["saved-1"])
        reports = (await history.get(guardian + "/reports", headers=owner)).json()
        answered = next(r for r in reports if r["transaction_id"] == first_transfer)
        case = next(c for c in cases if c["report_id"] == answered["id"])
        path = cases_url + "/" + case["id"]
        assert (await history.get(path, headers=soc)).json()["report_id"] == answered["id"]
        assert (await standard.get(path, headers=other_soc)).status_code == 404
        events = (await history.get(path + "/history", headers=soc)).json()["items"]
        assert {"REQUEST_INFORMATION", "INFORMATION_RECEIVED"} <= {e["code"] for e in events}
        receipt = (
            await history.get(BASE + "/api/transfers/" + first_transfer, headers=owner)
        ).json()
        graph = (
            await history.get(BASE + f"/api/soc/graph/{SENDER_ID}?depth=1", headers=soc)
        ).json()
        assert any(
            edge["source"] == str(SENDER_ID) and edge["target"] == receipt["recipient"]["id"]
            for edge in graph["edges"]
        )
        config = BASE + "/protection/second-confirmation"
        contacts = (await history.get(config, headers=owner)).json()["contacts"]
        assert len(contacts) == 1
        enabled = await history.post(
            config, headers=owner, json={"action": "enable", "contact_id": contacts[0]["id"]}
        )
        assert enabled.status_code == 200, enabled.text
