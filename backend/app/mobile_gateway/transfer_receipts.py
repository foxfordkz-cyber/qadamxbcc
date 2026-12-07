"""Client receipt for a protective transfer decision and its public QR check.

The client route returns only what the transfer detail already shows plus the signed
statement. The public routes need no session, are rate limited per address and answer
with the status, the decision, the date and an amount band.
"""

import base64
import hashlib
from collections.abc import Awaitable, Callable
from html import escape
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep
from app.core.resources import Resources
from app.mobile_gateway.app import IdentityDep, digest, quota
from app.mobile_gateway.protection import client
from app.models import Account, Transaction
from app.models.governance import TransferReceipt
from app.services import transfer_receipts as receipts
from app.services.transfers import mask_iban, mask_name

Lang = Literal["kk", "ru"]
Checker = Callable[[str], Awaitable[receipts.PublicCheck]]
CHECKS_PER_MINUTE = 30


class ReasonText(BaseModel):
    code: str
    reason_kk: str
    reason_ru: str


class Party(BaseModel):
    display_name: str
    iban_masked: str


class ClientReceipt(BaseModel):
    receipt: receipts.Statement
    signature: str
    public_key: str
    record_short: str
    check_path: str
    recipient: Party | None
    reasons: list[ReasonText]
    resolution: ReasonText | None


def install_transfer_receipts(app: FastAPI, secret: str = "") -> None:
    signer = receipts.ReceiptSigner(secret)
    app.state.receipt_signer = signer

    async def public_check(token: str) -> receipts.PublicCheck:
        resources: Resources = app.state.resources
        async with resources.session_factory() as session:
            return await receipts.check(session, token, signer)

    # The jury router asks each room in turn; a room never learns the others.
    app.state.check_receipt = public_check

    @app.get("/mobile/v1/wallet/transfers/{transaction_id}/receipt")
    async def issue(
        transaction_id: UUID, principal: IdentityDep, session: SessionDep
    ) -> ClientReceipt:
        owner = client(principal)
        tx = await session.scalar(
            select(Transaction)
            .where(Transaction.id == transaction_id, Transaction.sender_id == owner)
            .options(selectinload(Transaction.risk_events))
        )
        receipt = await session.get(TransferReceipt, transaction_id) if tx else None
        # A silent duress hold reads as an ordinary payment: it never has a receipt.
        if tx is None or receipt is None or tx.duress_state is not None:
            raise HTTPException(404, "receipt_not_found")
        records = await receipts.anchored(session, receipt)
        if records is None or not await receipts.intact(session, records):
            raise HTTPException(409, "receipt_unverifiable")
        latest = records.latest
        document = receipts.statement(records, latest, signer.key_id)
        if document is None:
            raise HTTPException(409, "receipt_unverifiable")
        signature = receipt.signature or ""
        if (
            receipt.signed_hash != latest.hash
            or receipt.public_key != signer.public_hex
            or not receipts.verify_signature(signer.public_hex, document, signature)
        ):
            # The chain is intact up to this record, so signing now attests the record.
            signature = signer.sign(document)
            receipt.signed_hash, receipt.public_key = latest.hash, signer.public_hex
            receipt.signature = signature
            await session.commit()
        texts: dict[str, ReasonText] = {}
        for event in sorted(tx.risk_events, key=lambda e: e.created_at):
            texts.setdefault(
                event.rule_code,
                ReasonText(
                    code=event.rule_code, reason_kk=event.reason_kk, reason_ru=event.reason_ru
                ),
            )
        recipient = await session.get(Account, tx.recipient_id)
        return ClientReceipt(
            receipt=document,
            signature=signature,
            public_key=signer.public_hex,
            record_short=receipts.short(latest.hash),
            check_path=receipts.check_path(receipt.code, latest.hash),
            recipient=Party(
                display_name=mask_name(recipient.full_name),
                iban_masked=mask_iban(recipient.iban),
            )
            if recipient
            else None,
            reasons=[texts[code] for code in document.reasons if code in texts],
            resolution=texts.get(document.resolution_code or ""),
        )

    async def limited(request: Request) -> bool:
        peer = request.client.host if request.client else "unknown"
        try:
            await quota(app.state.resources, f"receipt:{digest(peer)}", CHECKS_PER_MINUTE)
        except HTTPException as exc:
            if exc.status_code != 429:
                raise
            return True
        return False

    @app.get("/mobile/v1/receipts/{token}")
    async def public_json(token: str, request: Request) -> receipts.PublicCheck:
        if await limited(request):
            raise HTTPException(429, "receipt_check_rate_limit", headers={"Retry-After": "60"})
        return await public_check(token)

    @app.get("/r/{token}", include_in_schema=False)
    async def public_page(token: str, request: Request, lang: str | None = None) -> HTMLResponse:
        language = choose(lang, request.headers.get("accept-language", ""))
        if await limited(request):
            return check_page(None, language)
        return check_page(await public_check(token), language)


def choose(lang: str | None, accept: str) -> Lang:
    if lang in ("kk", "ru"):
        return lang  # type: ignore[return-value]
    for part in accept.lower().split(","):
        tag = part.split(";")[0].strip()[:2]
        if tag in ("kk", "ru"):
            return tag  # type: ignore[return-value]
    return "kk"


# (kk, ru) wording for the public page.
DECISIONS = {
    "hold": ("Тексеруге кідіртілді", "Приостановлен для проверки"),
    "block": ("Банк тоқтатты", "Остановлен банком"),
}
OUTCOMES = {
    "held": ("Кідірісте", "На паузе"),
    "released": ("Кідірістен кейін жіберілді", "Отправлен после паузы"),
    "cancelled": ("Тоқтатылды, ақша шотта", "Отменён, деньги на счёте"),
    "blocked": ("Тоқтатылды, ақша шотта", "Остановлен, деньги на счёте"),
}
BANDS = {
    "lt_50k": ("50 000 ₸ дейін", "до 50 000 ₸"),
    "50k_200k": ("50 000 – 200 000 ₸", "50 000 – 200 000 ₸"),
    "200k_1m": ("200 000 – 1 000 000 ₸", "200 000 – 1 000 000 ₸"),
    "gte_1m": ("1 000 000 ₸ және одан көп", "от 1 000 000 ₸"),
}
HEADINGS = {
    "genuine": ("Түбіртек түпнұсқа", "Квитанция подлинная"),
    "altered": ("Түбіртек расталмады", "Квитанция не подтверждена"),
    "not_found": ("Түбіртек табылмады", "Квитанция не найдена"),
    "limited": ("Тексеру тым жиі", "Слишком много проверок"),
}
LEADS = {
    "genuine": (
        "Банк шешімі туралы жазба өзгертілмеген: банк қолтаңбасы мен журнал тізбегі тексерілді.",
        "Запись о решении банка не изменялась: подпись банка и цепочка журнала проверены.",
    ),
    "altered": (
        "Жазба өзгертілген немесе түбіртекке сәйкес емес. Бұл құжатқа сенбеңіз және "
        "банкке 505 нөміріне қоңырау шалыңыз.",
        "Запись изменена или не совпадает с квитанцией. Не доверяйте этому документу и "
        "позвоните в банк по номеру 505.",
    ),
    "not_found": (
        "Сілтеменің толық ашылғанын тексеріңіз. Түбіртекті бейтаныс адам жіберсе, "
        "банкке 505 нөміріне қоңырау шалыңыз.",
        "Проверьте, что ссылка открыта полностью. Если квитанцию прислал незнакомый "
        "человек, позвоните в банк по номеру 505.",
    ),
    "limited": (
        "Бір минуттан кейін қайталаңыз.",
        "Повторите через минуту.",
    ),
}
LABELS = {
    "decision": ("Банк шешімі", "Решение банка"),
    "outcome": ("Нәтиже", "Итог"),
    "date": ("Күні", "Дата"),
    "amount": ("Сома", "Сумма"),
    "record": ("Жазба коды", "Код записи"),
    "privacy": (
        "Бұл бетте есімдер, шот нөмірлері және нақты сома көрсетілмейді.",
        "На этой странице нет имён, номеров счетов и точной суммы.",
    ),
    "stand": ("Оқу стенді · синтетикалық деректер", "Учебный стенд · синтетические данные"),
    "title": ("Түбіртекті тексеру", "Проверка квитанции"),
    "call": ("Банкке қоңырау шалу · 505", "Позвонить в банк · 505"),
}

STYLE = (
    ":root{color-scheme:light;--bg:#f5f5fa;--card:#fff;--ink:#1d1d1e;--muted:#6e6f75;"
    "--line:#e7e7eb;--brand:#00875c;--brand-soft:#e6f6ef;--danger:#a3141f;--danger-soft:#fcebec}"
    "*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);"
    "font:16px/1.5 system-ui,-apple-system,'Segoe UI',Roboto,Arial,sans-serif}"
    "header{display:flex;align-items:center;justify-content:space-between;gap:12px;"
    "max-width:560px;margin:0 auto;padding:12px 16px}header b{font-size:18px}"
    "nav{display:flex;gap:4px}nav a{display:inline-flex;align-items:center;justify-content:center;"
    "min-width:56px;min-height:48px;padding:0 12px;border-radius:12px;color:var(--ink);"
    "text-decoration:none;font-weight:600}nav a[aria-current]{background:var(--card)}"
    "main{max-width:560px;margin:0 auto;padding:0 16px 32px}"
    "section{background:var(--card);border-radius:16px;padding:24px 20px;margin-top:8px}"
    ".mark{display:inline-flex;width:48px;height:48px;border-radius:50%;align-items:center;"
    "justify-content:center;font-size:24px;font-weight:700;background:var(--brand-soft);"
    "color:var(--brand)}.altered .mark,.not_found .mark,.limited .mark{"
    "background:var(--danger-soft);color:var(--danger)}"
    "h1{font-size:24px;line-height:1.25;margin:16px 0 8px}"
    "p{margin:0 0 12px;color:var(--muted)}dl{margin:16px 0 0}dl div{display:flex;"
    "justify-content:space-between;gap:16px;padding:12px 0;border-top:1px solid var(--line)}"
    "dt{color:var(--muted)}dd{margin:0;text-align:right;font-weight:600}"
    "code{font:600 15px ui-monospace,Consolas,monospace;letter-spacing:.04em}"
    ".call{display:flex;align-items:center;justify-content:center;min-height:48px;margin-top:16px;"
    "border-radius:12px;background:var(--brand);color:#fff;font-weight:600;text-decoration:none}"
    "footer{max-width:560px;margin:0 auto;padding:0 16px 24px;color:var(--muted);font-size:14px}"
)
STYLE_HASH = base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()


def group(code: str) -> str:
    return " ".join(code[i : i + 4] for i in range(0, len(code), 4))


def check_page(result: receipts.PublicCheck | None, lang: Lang) -> HTMLResponse:
    """Server-rendered, script-free page. Every value is fixed copy or a validated enum."""
    i = 0 if lang == "kk" else 1
    state = result.status if result else "limited"
    rows = ""
    if result and result.status == "genuine":
        values = (
            ("decision", DECISIONS[result.decision or "hold"][i]),
            ("outcome", OUTCOMES[result.outcome or "held"][i]),
            ("date", ".".join(reversed((result.date or "").split("-")))),
            ("amount", BANDS[result.amount_band or "lt_50k"][i]),
        )
        rows = "<dl>" + "".join(
            f"<div><dt>{LABELS[k][i]}</dt><dd>{escape(v)}</dd></div>" for k, v in values
        )
        rows += (
            f"<div><dt>{LABELS['record'][i]}</dt>"
            f"<dd><code>{escape(group(result.record or ''))}</code></dd></div></dl>"
        )
    call = f'<a class="call" href="tel:505">{LABELS["call"][i]}</a>' if state != "genuine" else ""
    switch = "".join(
        f'<a href="?lang={code}" hreflang="{code}"{" aria-current=true" if code == lang else ""}>'
        f"{name}</a>"
        for code, name in (("kk", "ҚАЗ"), ("ru", "РУС"))
    )
    html = (
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="robots" content="noindex,nofollow">'
        f"<title>{LABELS['title'][i]} · Saq Bol × BCC</title><style>{STYLE}</style></head>"
        f'<body><header><b>Saq Bol × BCC</b><nav aria-label="Тіл / Язык">{switch}</nav></header>'
        f'<main><section class="{state}" data-receipt-check="{state}">'
        f'<span class="mark" aria-hidden="true">{"✓" if state == "genuine" else "!"}</span>'
        f"<h1>{HEADINGS[state][i]}</h1><p>{LEADS[state][i]}</p>{rows}{call}</section></main>"
        f"<footer><p>{LABELS['privacy'][i]}</p><p>{LABELS['stand'][i]}</p></footer></body></html>"
    )
    return HTMLResponse(
        html,
        status_code=429 if state == "limited" else 200,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Robots-Tag": "noindex, nofollow",
            "Content-Security-Policy": f"default-src 'none'; style-src 'sha256-{STYLE_HASH}'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            **({"Retry-After": "60"} if state == "limited" else {}),
        },
    )
