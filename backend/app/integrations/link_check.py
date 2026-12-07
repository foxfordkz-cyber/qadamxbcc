"""Offline classification of links, handles and phone numbers. Nothing is ever opened."""

import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import Final, Literal
from urllib.parse import urlsplit

# www.bcc.kz links its chat and official application deep links.
OFFICIAL_DOMAINS: Final = (
    "bcc.kz",
    "centercredit.kz",
    "bcclife.kz",
    "bcc-invest.kz",
    "bcc-kz.onelink.me",
    "bcc-business-mobile.onelink.me",
    "junior-bank.onelink.me",
)
OFFICIAL_HANDLES: Final = frozenset(
    {"bankcentercredit_bot", "bcckz", "bcc_kz", "bcc_kz_news", "bcc_kz_bot"}
)
OFFICIAL_PHONE: Final = "505"
# SOC-observed indicators, written by the mobile gateway brand inventory.
REGISTRY_KEY: Final = "bcc:mobile:brand-inventory:v1"
BRAND: Final = re.compile(r"bcc|centercredit|bankcenter")
MAX_INDICATORS: Final = 5

Kind = Literal["link", "handle", "phone"]
Status = Literal["official", "lookalike", "unknown"]

LINK: Final = re.compile(
    r"(?<![\w@.-])(?:https?://[^\s<>\"']{1,300}|"
    r"(?:[\w-]{1,63}\.){1,6}(?:kz|ru|com|net|org|me|info|online|site|top|xyz|io|cc|рф|қаз)"
    r"(?![\w-])(?:/[^\s<>\"']{0,200})?)",
    re.I,
)
HANDLE: Final = re.compile(r"(?<![\w@./])@([a-z][a-z0-9_]{4,31})(?![\w.])", re.I)
PHONE: Final = re.compile(
    r"(?<![\w+])(?:\+?7|8)[ ()-]{0,2}\d{3}[ ()-]{0,2}\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)"
    r"|(?<![\w+ ,.])505(?![\w]|[ ,.]\d)|(?<=номер )505(?!\d)|(?<=нөмір )505(?!\d)"
)


@dataclass(frozen=True, slots=True)
class Indicator:
    kind: Kind
    value: str  # domain, @handle or phone digits; never a full URL with its path
    status: Status


def _official(domain: str) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in OFFICIAL_DOMAINS)


def _handle(name: str, registry: Collection[str]) -> Indicator:
    name = name.lower()
    value = "@" + name
    if name in OFFICIAL_HANDLES:
        return Indicator("handle", value, "official")
    bad = value in registry or BRAND.search(name)
    return Indicator("handle", value, "lookalike" if bad else "unknown")


def _link(raw: str, registry: Collection[str]) -> Indicator | None:
    try:
        parts = urlsplit(raw if "://" in raw else "//" + raw)
        host = (parts.hostname or "").rstrip(".")
        if not host:
            return None
        if host in ("t.me", "telegram.me"):
            name = parts.path.strip("/").split("/")[0]
            return _handle(name, registry) if name else None
        domain = host.encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return Indicator("link", "?", "unknown")
    # "https://bcc.kz@evil.example" shows the bank's name but goes elsewhere.
    disguised = parts.username is not None
    if not disguised and _official(domain):
        return Indicator("link", domain, "official")
    bad = disguised or domain in registry or "xn--" in domain or BRAND.search(domain)
    return Indicator("link", domain, "lookalike" if bad else "unknown")


def find(text: str, registry: Collection[str] = ()) -> list[Indicator]:
    found: dict[str, Indicator] = {}
    rest = text
    for match in LINK.finditer(text):
        item = _link(match[0].rstrip(".,;:!?)»"), registry)
        if item:
            found.setdefault(item.value, item)
        rest = rest.replace(match[0], " ")
    for match in HANDLE.finditer(rest):
        item = _handle(match[1], registry)
        found.setdefault(item.value, item)
    if rest.strip() == OFFICIAL_PHONE:
        found.setdefault(OFFICIAL_PHONE, Indicator("phone", OFFICIAL_PHONE, "official"))
    for match in PHONE.finditer(rest):
        digits = re.sub(r"\D", "", match[0])
        status: Status = "official" if digits == OFFICIAL_PHONE else "unknown"
        found.setdefault(digits, Indicator("phone", digits, status))
    return list(found.values())[:MAX_INDICATORS]


def is_bare(text: str) -> bool:
    """The whole message is just one link, handle or phone number."""
    value = text.strip()
    if len(value) > 300:
        return False
    if PHONE.fullmatch(value) or value == OFFICIAL_PHONE or HANDLE.fullmatch(value):
        return True
    return bool(LINK.fullmatch(value))
