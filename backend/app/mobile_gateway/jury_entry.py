"""One-tap demo entry for the public jury stand.

Nobody types a login or a password. The stand mints a signed, single-use link that is
valid for ten minutes. Opening it creates (or reuses) the browser's private synthetic
room, signs the browser in as the chosen role with an HttpOnly cookie and opens the
wallet. The room holds only synthetic accounts; team and real accounts never exist here.

Link previews (messengers, crawlers) do not send ``Sec-Fetch-Dest: document``. They get
a confirmation page with a button, so a preview cannot spend a single-use link.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable
from typing import Literal, cast

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict

Role = Literal["client", "officer", "platform"]
Lang = Literal["kk", "ru"]
ROLES: tuple[Role, ...] = ("client", "officer", "platform")
LINK_SECONDS = 600
PER_PEER_PER_MINUTE = 10
PER_MINUTE = 120
DEFAULT_SITE = "https://saq-bol-bcc.zerdeliportald.workers.dev"

Enter = Callable[[Request, Role, Lang | None], Awaitable[Response]]


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class DemoLinks:
    """HMAC-signed tokens; a nonce is remembered until its link would expire anyway."""

    def __init__(self, secret: bytes | None = None, clock: Callable[[], float] = time.time) -> None:
        self.secret = secret or secrets.token_bytes(32)
        self.clock = clock
        self.used: OrderedDict[str, float] = OrderedDict()

    def mint(self, role: Role, lang: Lang) -> str:
        claims = {
            "r": role,
            "l": lang,
            "n": secrets.token_urlsafe(12),
            "e": int(self.clock()) + LINK_SECONDS,
        }
        body = _b64(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
        return body + "." + _b64(hmac.new(self.secret, body.encode(), hashlib.sha256).digest())

    def _claims(self, token: str) -> dict[str, object] | None:
        if len(token) > 400 or token.count(".") != 1:
            return None
        body, signature = token.split(".")
        expected = _b64(hmac.new(self.secret, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return None
        try:
            claims = json.loads(_unb64(body))
        except ValueError:
            return None
        if not isinstance(claims, dict) or claims.get("r") not in ROLES:
            return None
        if claims.get("l") not in ("kk", "ru") or not isinstance(claims.get("n"), str):
            return None
        expires = claims.get("e")
        if not isinstance(expires, int) or expires < self.clock():
            return None
        if claims["n"] in self.used:
            return None
        return claims

    def valid(self, token: str) -> bool:
        return self._claims(token) is not None

    def consume(self, token: str) -> tuple[Role, Lang] | None:
        claims = self._claims(token)
        if claims is None:
            return None
        now = self.clock()
        while self.used and next(iter(self.used.values())) < now:
            self.used.popitem(last=False)
        self.used[cast(str, claims["n"])] = float(cast(int, claims["e"]))
        return cast(Role, claims["r"]), cast(Lang, claims["l"])


class RateGate:
    """Sliding one-minute windows per peer and for the whole stand."""

    def __init__(
        self,
        per_peer: int | None = None,
        total: int | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.per_peer = per_peer or PER_PEER_PER_MINUTE
        self.total = total or PER_MINUTE
        self.clock = clock
        self.peers: OrderedDict[str, deque[float]] = OrderedDict()
        self.all: deque[float] = deque()

    def admit(self, peer: str) -> bool:
        now = self.clock()
        window = self.peers.pop(peer, deque())
        for stamps in (window, self.all):
            while stamps and now - stamps[0] >= 60:
                stamps.popleft()
        self.peers[peer] = window
        while len(self.peers) > 4096:
            self.peers.popitem(last=False)
        if len(window) >= self.per_peer or len(self.all) >= self.total:
            return False
        window.append(now)
        self.all.append(now)
        return True


class DemoSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Role
    lang: Lang = "kk"


_LABELS: dict[Role, tuple[str, str]] = {
    "client": ("Клиент ретінде ашу", "Открыть как клиент"),
    "officer": ("SOC қызметкері ретінде ашу", "Открыть как сотрудник SOC"),
    "platform": ("Платформа әкімшісі ретінде ашу", "Открыть как администратор платформы"),
}


def confirm_page(action: str, role: Role, lang: Lang) -> HTMLResponse:
    kk, ru = _LABELS[role]
    label = kk if lang == "kk" else ru
    note = (
        "Оқу бөлмесі: синтетикалық деректер, нақты төлемдер жоқ."
        if lang == "kk"
        else "Учебная комната: синтетические данные, реальных платежей нет."
    )
    html = f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>Saq Bol × BCC</title>
<link rel="icon" href="/jury/visuals/mark.svg" type="image/svg+xml">
<link rel="stylesheet" href="/jury/visuals/fonts/onest.css">
<link rel="stylesheet" href="/jury/visuals/rooms.css"></head><body>
<header class="mast"><b>Saq Bol <span>× BCC</span></b></header><main>
<section class="room-content"><h1>Saq Bol</h1><p>{note}</p>
<form method="post" action="{action}"><button type="submit">{label}</button></form>
</section></main></body></html>"""
    return HTMLResponse(
        html,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Robots-Tag": "noindex",
        },
    )


def is_navigation(request: Request) -> bool:
    return (
        request.headers.get("sec-fetch-dest") == "document"
        and request.headers.get("sec-fetch-mode") == "navigate"
    )


def site_origins() -> list[str]:
    raw = os.getenv("BCC_JURY_SITE_ORIGINS", DEFAULT_SITE)
    return [origin.strip() for origin in raw.split(",") if origin.strip().startswith("https://")]


def install_demo_entry(
    app: FastAPI,
    enter: Enter,
    same_origin: Callable[[Request], bool],
    *,
    links: DemoLinks | None = None,
    gate: RateGate | None = None,
) -> DemoLinks:
    links = links or DemoLinks()
    gate = gate or RateGate()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=site_origins(),
        allow_methods=["POST"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
        max_age=600,
    )

    def peer(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def limited() -> JSONResponse:
        return JSONResponse(
            {"detail": "demo_rate_limited"},
            429,
            headers={"Retry-After": "60", "Cache-Control": "no-store"},
        )

    def expired(lang: Lang = "kk") -> HTMLResponse:
        text = (
            "Сілтеменің мерзімі өтті немесе ол пайдаланылған."
            if lang == "kk"
            else "Ссылка устарела или уже использована."
        )
        return HTMLResponse(
            f'<!doctype html><html lang="{lang}"><meta charset="utf-8">'
            f'<title>Saq Bol</title><p>{text} <a href="/jury">Saq Bol</a></p></html>',
            status_code=410,
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/v1/demo/sessions")
    async def create_session(body: DemoSessionRequest, request: Request) -> JSONResponse:
        if not gate.admit(peer(request)):
            return limited()
        token = links.mint(body.role, body.lang)
        origin = os.getenv("BCC_JURY_PUBLIC_ORIGIN") or str(request.base_url).rstrip("/")
        return JSONResponse(
            {
                "url": f"{origin.rstrip('/')}/jury/enter/{token}",
                "role": body.role,
                "lang": body.lang,
                "expires_in": LINK_SECONDS,
                "single_use": True,
            },
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/jury/enter/{token}")
    async def open_link(token: str, request: Request) -> Response:
        if not links.valid(token):
            return expired()
        if not is_navigation(request):
            # Peek without spending: show a button that spends the link with a POST.
            claims = json.loads(_unb64(token.split(".")[0]))
            return confirm_page(f"/jury/enter/{token}", claims["r"], claims["l"])
        entry = links.consume(token)
        return await enter(request, *entry) if entry else expired()

    @app.post("/jury/enter/{token}")
    async def confirm_link(token: str, request: Request) -> Response:
        if not same_origin(request):
            return JSONResponse({"detail": "same_origin_required"}, 403)
        entry = links.consume(token)
        return await enter(request, *entry) if entry else expired()

    def chosen(role: str, lang: str | None) -> tuple[Role, Lang | None] | None:
        if role not in ROLES or lang not in (None, "kk", "ru"):
            return None
        return role, cast(Lang | None, lang)

    @app.get("/jury/demo/{role}")
    async def direct(role: str, request: Request, lang: str | None = None) -> Response:
        picked = chosen(role, lang)
        if picked is None:
            return JSONResponse({"detail": "not_found"}, 404)
        if not is_navigation(request):
            query = f"?lang={lang}" if lang else ""
            return confirm_page(f"/jury/demo/{role}{query}", picked[0], picked[1] or "kk")
        if not gate.admit(peer(request)):
            return limited()
        return await enter(request, *picked)

    @app.post("/jury/demo/{role}")
    async def direct_confirm(role: str, request: Request, lang: str | None = None) -> Response:
        picked = chosen(role, lang)
        if picked is None:
            return JSONResponse({"detail": "not_found"}, 404)
        if not same_origin(request):
            return JSONResponse({"detail": "same_origin_required"}, 403)
        if not gate.admit(peer(request)):
            return limited()
        return await enter(request, *picked)

    return links
