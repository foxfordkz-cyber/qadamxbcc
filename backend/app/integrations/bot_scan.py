"""Verdict for a forwarded message, link or number, plus hash-only rate limiting."""

import hashlib
import hmac
import re
from collections.abc import Collection
from datetime import timedelta
from typing import Final, Literal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.integrations import link_check
from app.integrations.models import BotScanCheck
from app.integrations.scam_check import (
    Language,
    ScamCheckRequest,
    analyze,
    matched_phrases,
    normalize,
)

Verdict = Literal["danger", "unverified", "official", "no_known_signals", "insufficient_context"]
PER_MINUTE: Final = 5
PER_HOUR: Final = 30
RETENTION: Final = timedelta(days=30)

HEADINGS: Final[dict[Language, dict[Verdict, str]]] = {
    "ru": {
        "danger": "🔴 Похоже на мошенничество",
        "unverified": "🟡 Не подтверждено",
        "official": "🟢 Адрес или номер банка",
        "no_known_signals": "Известные этим правилам признаки не обнаружены.",
        "insufficient_context": "Недостаточно однозначного контекста для вывода.",
    },
    "kk": {
        "danger": "🔴 Алаяқтыққа ұқсайды",
        "unverified": "🟡 Расталмаған",
        "official": "🟢 Банктің мекенжайы не нөмірі",
        "no_known_signals": "Осы ережелерге белгілі белгілер табылмады.",
        "insufficient_context": "Қорытынды жасау үшін бірмәнді контекст жеткіліксіз.",
    },
}
ACTIONS: Final[dict[Language, dict[Verdict, str]]] = {
    "ru": {
        "danger": "Ничего не переводите и не сообщайте. Прервите общение и позвоните в банк.",
        "unverified": "Не открывайте ссылку и не перезванивайте. Сначала проверьте через банк.",
        "official": "Наберите номер или адрес банка сами, а не по ссылке из сообщения.",
        "no_known_signals": "Если речь о деньгах или кодах, перепроверьте звонком в банк.",
        "insufficient_context": "Перешлите всё сообщение целиком или позвоните в банк.",
    },
    "kk": {
        "danger": "Ештеңе аудармаңыз және айтпаңыз. Байланысты үзіп, банкке қоңырау шалыңыз.",
        "unverified": "Сілтемені ашпаңыз, кері қоңырау шалмаңыз. Алдымен банктен тексеріңіз.",
        "official": "Банк нөмірін не мекенжайын хабарламадағы сілтемемен емес, өзіңіз теріңіз.",
        "no_known_signals": "Ақша не код туралы болса, банкке қоңырау шалып тексеріңіз.",
        "insufficient_context": "Хабарламаны толық жіберіңіз немесе банкке қоңырау шалыңыз.",
    },
}
TEXT: Final[dict[Language, dict[str, str]]] = {
    "ru": {
        "signals": "Обнаружены признаки, которые стоит проверить:",
        "phrases": "Насторожившие слова: ",
        "action": "Что делать: ",
        "bank": "Банк: 505",
        "limit": "Это подсказка, не решение банка. Ссылки не открывались. Сообщение не "
        "сохраняется, остаётся только его хэш.",
        "link_official": "официальный домен банка",
        "link_lookalike": "подделка под банк или из реестра подозрительных",
        "link_unknown": "не из списка банка",
        "phone_official": "номер банка",
        "phone_unknown": "не подтверждён как номер банка",
        "code_word": "Если пишет или звонит «родственник» и просит деньги, спросите "
        "семейное кодовое слово.",
        "rate_limited": "Слишком много проверок. Подождите несколько минут. Банк: 505",
    },
    "kk": {
        "signals": "Тексеруге назар аударатын белгілер табылды:",
        "phrases": "Күдік тудырған сөздер: ",
        "action": "Не істеу керек: ",
        "bank": "Банк: 505",
        "limit": "Бұл кеңес, банк шешімі емес. Сілтемелер ашылмады. Хабарлама сақталмайды, "
        "тек оның хэші қалады.",
        "link_official": "банктің ресми домені",
        "link_lookalike": "банкке еліктеу не күдікті тізімде бар",
        "link_unknown": "банк тізімінде жоқ",
        "phone_official": "банк нөмірі",
        "phone_unknown": "банк нөмірі екені расталмаған",
        "code_word": "«Туысыңыз» ақша сұраса, одан отбасылық құпия сөзді сұраңыз.",
        "rate_limited": "Тексеру тым көп. Бірнеше минут күтіңіз. Банк: 505",
    },
}


RELATIVE: Final = re.compile(
    r"\b(?:мам|пап|сын|дочк|доч|брат|сестр|внук|внучк|бабушк|дедушк|анам|әкем|ұлың|қызың|"
    r"балаң|апам|ағам|бауырым|інім)\w*"
)
ASKS_MONEY: Final = re.compile(r"деньг|переве|перевод|скинь|займи|срочно|ақша|аудар|жібер|шұғыл")


def relative_asks_money(text: str) -> bool:
    value = normalize(text)
    return bool(RELATIVE.search(value) and ASKS_MONEY.search(value))


def detect_language(text: str) -> Language:
    return "kk" if any(c in "әғқңөұүһі" for c in text.casefold()) else "ru"


def check(request: ScamCheckRequest, registry: Collection[str] = ()) -> tuple[Verdict, str]:
    """Pure and offline: verdict and reply text. Links are only parsed, never fetched."""
    lang = request.language
    t = TEXT[lang]
    result = analyze(request)
    indicators = link_check.find(request.text, registry)
    verdict: Verdict
    if result.signals or any(i.status == "lookalike" for i in indicators):
        verdict = "danger"
    elif any(i.status == "unknown" for i in indicators):
        verdict = "unverified"
    elif indicators:
        verdict = "official"
    elif result.status == "no_known_signals":
        verdict = "no_known_signals"
    else:
        verdict = "insufficient_context"
    blocks = [HEADINGS[lang][verdict]]
    if result.signals:
        blocks.append("\n".join([t["signals"], *("• " + s.explanation for s in result.signals)]))
        phrases = matched_phrases(request.text)
        if phrases:
            blocks.append(t["phrases"] + ", ".join(f"«{p}»" for p in phrases))
    if indicators:
        lines = []
        for item in indicators:
            group = "phone" if item.kind == "phone" else "link"
            # Defanged so that Telegram does not turn a suspicious address into a link.
            shown = item.value.replace(".", "[.]").replace("@", "@ ")
            lines.append(f"• {shown} — {t[group + '_' + item.status]}")
        blocks.append("\n".join(lines))
    if relative_asks_money(request.text):
        blocks.append(t["code_word"])
    blocks += [t["action"] + ACTIONS[lang][verdict] + "\n" + t["bank"], t["limit"]]
    return verdict, "\n\n".join(blocks)


def keyed_hash(key: bytes, purpose: str, value: str) -> str:
    return hmac.new(key, f"{purpose}\0{value}".encode(), hashlib.sha256).hexdigest()


async def admit(
    factory: async_sessionmaker[AsyncSession],
    key: bytes,
    chat_id: int,
    content: str,
    verdict: Verdict,
) -> bool:
    """Record the check by hash. False means this chat is over its limit."""
    now = utcnow()
    chat_hash = keyed_hash(key, "chat", str(chat_id))
    async with factory() as session:
        for window, allowed in ((timedelta(minutes=1), PER_MINUTE), (timedelta(hours=1), PER_HOUR)):
            used = await session.scalar(
                select(func.count())
                .select_from(BotScanCheck)
                .where(BotScanCheck.chat_hash == chat_hash, BotScanCheck.created_at > now - window)
            )
            if (used or 0) >= allowed:
                return False
        await session.execute(delete(BotScanCheck).where(BotScanCheck.created_at < now - RETENTION))
        session.add(
            BotScanCheck(
                chat_hash=chat_hash,
                content_hash=keyed_hash(key, "content", normalize(content)),
                verdict=verdict,
                created_at=now,
            )
        )
        await session.commit()
    return True
