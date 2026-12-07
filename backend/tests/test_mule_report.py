"""Self-reported money-mule flow: freeze only named credits, one SOC case, verifiable receipt."""

from decimal import Decimal
from typing import Any
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.mobile_gateway.mule_report import normalize
from app.models import Transaction, TransactionStatus
from tests.test_mobile_gateway import ADMIN_CODE, OTHER, OWNER, login
from tests.test_mobile_gateway import mobile_world as mobile_world

ANSWERS = {
    "asked_to_receive": True,
    "asked_to_forward": True,
    "promised_reward": False,
    "knows_sender": False,
}


async def test_self_report_freezes_named_credits_and_opens_tagged_case(
    mobile_world: tuple[AsyncClient, Any], session_factory: async_sessionmaker[AsyncSession]
) -> None:
    http, _ = mobile_world
    client = await login(http)
    officer = await login(http, ADMIN_CODE)
    disputed, untouched = uuid4(), uuid4()
    async with session_factory() as db:
        for tx, amount in ((disputed, "240000"), (untouched, "15000")):
            db.add(
                Transaction(
                    id=tx,
                    sender_id=OTHER,
                    recipient_id=OWNER,
                    amount=Decimal(amount),
                    status=TransactionStatus.APPROVED,
                    device_id="test",
                )
            )
        await db.commit()

    listed = await http.get("/mobile/v1/wallet/mule-report/incoming", headers=client)
    assert listed.status_code == 200
    assert {i["original_id"] for i in listed.json()["items"]} >= {str(disputed), str(untouched)}
    assert (
        await http.get("/mobile/v1/wallet/mule-report/incoming", headers=officer)
    ).status_code == 403

    request_id = str(uuid4())
    body = {
        "request_id": request_id,
        "answers": ANSWERS,
        "original_ids": [str(disputed)],
        "confirmed": True,
    }
    assert (
        await http.post(
            "/mobile/v1/wallet/mule-report", json={**body, "confirmed": False}, headers=client
        )
    ).status_code == 422
    assert (
        await http.post("/mobile/v1/wallet/mule-report", json=body, headers=officer)
    ).status_code == 403
    first = await http.post("/mobile/v1/wallet/mule-report", json=body, headers=client)
    assert first.status_code == 200, first.text
    receipt = first.json()
    assert receipt["source"] == "self_reported"
    assert receipt["reserved_kzt"] == "240000.00"
    assert receipt["payments"] == [{"original_id": str(disputed), "amount": "240000.00"}]
    assert receipt["code"].startswith("SB-")
    assert len(receipt["code"]) == 14
    assert receipt["reported_at"]
    # Replaying the same request returns the same confirmation, not a second case.
    again = await http.post("/mobile/v1/wallet/mule-report", json=body, headers=client)
    assert again.json()["code"] == receipt["code"]

    # Only the named credit is reserved.
    incoming = (await http.get("/mobile/v1/wallet/mule-report/incoming", headers=client)).json()
    states = {i["original_id"]: i["review_state"] for i in incoming["items"]}
    assert states[str(disputed)] == "reported"
    assert states[str(untouched)] == "none"

    # SOC sees the case with the self-reported tag and can verify the client's code.
    cases = await http.get("/mobile/v1/wallet/cases", headers=officer)
    assert cases.status_code == 200, cases.text
    tagged = [c for c in cases.json()["items"] if c.get("source") == "self_reported"]
    assert tagged
    assert tagged[0]["category"] == "money_mule"
    detail = await http.get(f"/mobile/v1/self-reports/{receipt['case_id']}", headers=officer)
    assert detail.status_code == 200
    assert detail.json()["code"] == receipt["code"]
    assert "сам сообщил" in detail.json()["summary"]
    assert (
        await http.get(f"/mobile/v1/self-reports/{receipt['case_id']}", headers=client)
    ).status_code == 403
    loose = receipt["code"].lower().replace("-", " ")
    checked = await http.get(
        "/mobile/v1/self-reports/verify", params={"code": loose}, headers=officer
    )
    assert checked.json()["valid"] is True
    assert checked.json()["case_id"] == receipt["case_id"]
    wrong = await http.get(
        "/mobile/v1/self-reports/verify", params={"code": "SB-00000-00000"}, headers=officer
    )
    assert wrong.json() == {"valid": False}
    mine = (await http.get("/mobile/v1/wallet/mule-report", headers=client)).json()
    assert [r["code"] for r in mine["items"]] == [receipt["code"]]


async def test_self_report_rejects_foreign_payments_without_freezing(
    mobile_world: tuple[AsyncClient, Any], session_factory: async_sessionmaker[AsyncSession]
) -> None:
    http, _ = mobile_world
    client = await login(http)
    own, foreign = uuid4(), uuid4()
    async with session_factory() as db:
        db.add_all(
            [
                Transaction(
                    id=own,
                    sender_id=OTHER,
                    recipient_id=OWNER,
                    amount=Decimal("9000"),
                    status=TransactionStatus.APPROVED,
                    device_id="test",
                ),
                Transaction(
                    id=foreign,
                    sender_id=OWNER,
                    recipient_id=OTHER,
                    amount=Decimal("9000"),
                    status=TransactionStatus.APPROVED,
                    device_id="test",
                ),
            ]
        )
        await db.commit()
    body = {
        "request_id": str(uuid4()),
        "answers": ANSWERS,
        "original_ids": [str(own), str(foreign)],
        "confirmed": True,
    }
    response = await http.post("/mobile/v1/wallet/mule-report", json=body, headers=client)
    assert response.status_code == 404
    incoming = (await http.get("/mobile/v1/wallet/mule-report/incoming", headers=client)).json()
    assert {i["original_id"]: i["review_state"] for i in incoming["items"]}[str(own)] == "none"


def test_a_code_is_found_with_or_without_the_prefix_and_with_lookalike_letters() -> None:
    assert normalize("SB-AB3K7-M9QXZ") == "SB-AB3K7-M9QXZ"
    assert normalize("sbab3k7m9qxz") == "SB-AB3K7-M9QXZ"
    # A bare code may itself start with SB; the prefix is stripped only from the full form.
    assert normalize("SB3K7M9QXZ") == "SB-SB3K7-M9QXZ"
    assert normalize("SB-SB3K7-M9QXZ") == "SB-SB3K7-M9QXZ"
    assert normalize("SB-AB3K7-M9QXO") == "SB-AB3K7-M9QX0"
    assert normalize("SB-AB3K7") == ""
