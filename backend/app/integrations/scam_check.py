"""Bounded, offline educational analysis. No I/O, persistence or financial authority."""

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Language = Literal["ru", "kk"]
SignalCode = Literal[
    "safe_account", "credentials", "remote_access", "secrecy", "impersonation", "advance_fee"
]
RULESET_VERSION = "scam-rules-1.1.0"
PRIVACY_VERSION = "local-mask-1.0.0"
MAX_TEXT = 2000


class ScamCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    text: str = Field(min_length=1, max_length=MAX_TEXT, repr=False)
    language: Language = "ru"

    @field_validator("text")
    @classmethod
    def meaningful(cls, value: str) -> str:
        if not normalize(value).strip():
            raise ValueError("text_required")
        return value


class ScamSignal(BaseModel):
    code: SignalCode
    explanation: str


class PrivacySummary(BaseModel):
    version: str = PRIVACY_VERSION
    processing: Literal["local_rules_only"] = "local_rules_only"
    stored: Literal[False] = False
    external_ai_used: Literal[False] = False
    masked_categories: list[str]
    masked_spans: int = Field(ge=0)


class ScamCheckResult(BaseModel):
    ruleset_version: str = RULESET_VERSION
    language: Language
    advisory_only: Literal[True] = True
    status: Literal["signals_detected", "no_known_signals", "insufficient_context"]
    signals: list[ScamSignal]
    guidance: str
    limitation: str
    privacy: PrivacySummary


EXPLANATIONS: dict[SignalCode, tuple[str, str]] = {
    "safe_account": (
        "Просьба перевести деньги на так называемый безопасный счёт.",
        "Ақшаны «қауіпсіз шотқа» аудару туралы өтініш.",
    ),
    "credentials": (
        "Просьба передать код подтверждения, пароль или данные доступа.",
        "Растау кодын, құпиясөзді немесе кіру деректерін беру туралы өтініш.",
    ),
    "remote_access": (
        "Просьба установить средство удалённого доступа или включить показ экрана.",
        "Қашықтан кіру құралын орнату немесе экранды көрсету туралы өтініш.",
    ),
    "secrecy": (
        "Требование скрыть разговор или денежные действия от других людей.",
        "Әңгімені немесе ақшаға қатысты әрекетті басқалардан жасыру талабы.",
    ),
    "impersonation": (
        "Ссылка на банк или полицию вместе с просьбой выполнить чувствительное действие.",
        "Банк не полиция атын атап, құпия деректерге не ақшаға қатысты әрекетті сұрау.",
    ),
    "advance_fee": (
        "Просьба внести предварительный платёж для получения приза, работы или кредита.",
        "Жүлде, жұмыс немесе несие алу үшін алдын ала төлем жасау туралы өтініш.",
    ),
}
GUIDANCE = (
    "Остановитесь и самостоятельно проверьте обращение через известный официальный канал. "
    "Не передавайте коды и не устанавливайте приложения по указанию незнакомца.",
    "Тоқтап, өтінішті өзіңіз білетін ресми арна арқылы тексеріңіз. Кодтарды бермеңіз және "
    "бейтаныс адамның нұсқауымен қолданба орнатпаңыз.",
)
LIMITATION = (
    "Это учебные правила, не банковское решение и не вероятность мошенничества. "
    "Отсутствие признаков не доказывает безопасность. Возможны пропуски, ложные срабатывания "
    "и ошибки понимания отрицаний; ссылки и отправитель не проверялись.",
    "Бұл оқу ережелері, банк шешімі немесе алаяқтық ықтималдығы емес. Белгілердің болмауы "
    "қауіпсіздікті дәлелдемейді. Белгілерді өткізіп алу, жалған белгі және терістеуді қате "
    "түсіну мүмкін; сілтемелер мен жіберуші тексерілмеді.",
)

# Obfuscation folding. frontend/src/lib/message-patterns.mjs mirrors every step with original
# offsets; backend/qa/scam_obfuscation_v1.json pins both engines to the same working copy.
# Visual substitutions apply only inside words that already contain Cyrillic; not transliteration.
# Case matters: B/H look Cyrillic only as capitals, u/n/r only in lowercase. Greek ν υ β μ γ η λ
# are left alone: none of them reliably looks like one Cyrillic letter.
LOOKALIKES = {
    **dict(zip("aceopxykmtACEOPXYKMT", "асеорхукмтасеорхукмт", strict=True)),
    **dict(zip("BHunriI", "внипгіі", strict=True)),  # i/I are Kazakh і
    **dict(zip("αεικοπρτχΑΒΕΗΙΚΜΟΠΡΤΥΧ", "аеікопртхавенікмопртух", strict=True)),
}
# A digit stands for a letter only when no other digit touches it, so amounts stay numbers.
DIGIT_LETTERS = {"0": "о", "3": "з", "4": "ч", "6": "б"}
# Latin rule keywords glued to a Cyrillic suffix (SMSке instead of SMS-ке) stay Latin.
KEEP_LATIN = frozenset({"sms", "otp", "cvv", "pin", "anydesk", "teamviewer"})
# A spaced run made only of ordinary one-letter words ("а я в") is ordinary text.
ONE_LETTER_WORDS = frozenset("абвежикосуя")
IGNORED_CATEGORIES = frozenset({"Cf", "Mn", "Me"})
CYRILLIC = re.compile(r"[\u0400-\u052f]")
LETTER = r"[^\W\d_]"
SEPARATOR = r"(?:\s+|\s*[.\-_*|·•\u2010-\u2015\u2219\u22c5]{1,2}\s*)"
SPACED = re.compile(rf"(?<![^\W_]){LETTER}(?:{SEPARATOR}{LETTER}){{2,}}(?![^\W_])")
TOKEN = re.compile(r"(?:[^\W_]|@)+")
FOREIGN_LETTERS = re.compile(r"[^\W\d_\u0400-\u052f]+")
EMAIL_TAIL = re.compile(r"[\w.-]+\.[\w-]")
REPEATED = re.compile(r"([\u0400-\u052f])\1{2,}")


def _join_spaced(match: re.Match[str]) -> str:
    letters: list[str] = re.findall(LETTER, match[0])
    if all(c.casefold() in ONE_LETTER_WORDS for c in letters):
        return match[0]
    return "".join(letters)


def _lookalike(char: str) -> str:
    # A precomposed accented shape (ó, ά) counts as its base letter.
    for candidate in (char, unicodedata.normalize("NFD", char)[0]):
        if candidate in LOOKALIKES:
            return LOOKALIKES[candidate]
    return char


def _fold_lookalikes(match: re.Match[str]) -> str:
    if not CYRILLIC.search(match[0]):
        return match[0]
    return FOREIGN_LETTERS.sub(
        lambda run: run[0] if run[0].casefold() in KEEP_LATIN else "".join(map(_lookalike, run[0])),
        match[0],
    )


def _fold_symbols(match: re.Match[str]) -> str:
    token = match[0]
    if not CYRILLIC.search(token):
        return token
    chars = list(token)
    for i, char in enumerate(token):
        before, after = token[i - 1 : i], token[i + 1 : i + 2]
        touches_digit = before.isdecimal() or after.isdecimal()
        if char in DIGIT_LETTERS and not touches_digit and (before.isalpha() or after.isalpha()):
            chars[i] = DIGIT_LETTERS[char]
        # An address keeps its @ so the email mask still applies.
        elif (
            char == "@"
            and before.isalpha()
            and after.isalpha()
            and not EMAIL_TAIL.match(match.string, match.start() + i + 1)
        ):
            chars[i] = "а"
    return "".join(chars)


def normalize(text: str) -> str:
    value = "".join(
        c
        for c in unicodedata.normalize("NFKC", text)
        if unicodedata.category(c) not in IGNORED_CATEGORIES
    )
    value = SPACED.sub(_join_spaced, value)
    value = TOKEN.sub(_fold_lookalikes, value).casefold().replace("ё", "е")
    value = TOKEN.sub(_fold_symbols, value)
    return REPEATED.sub(r"\1", value)


MASKS = (
    ("url", re.compile(r"(?:https?://|www\.)[^\s<>]+", re.I)),
    ("email", re.compile(r"[\w.+-]+@[\w.-]+\.[\w-]+", re.I)),
    ("iban", re.compile(r"\b[a-z]{2}\d{2}(?:[ -]?[a-z0-9]){10,30}\b", re.I)),
    (
        "secret",
        re.compile(
            r"\b(bearer\s+|(?:token|api[_ -]?key|password|пароль|құпиясөз)\s*[:=]\s*)"
            r"[^\s,;]+",
            re.I,
        ),
    ),
    ("number", re.compile(r"(?<!\w)\+?\d(?:[ ()-]{0,3}\d){3,}(?!\w)")),
)


def mask(text: str) -> tuple[str, PrivacySummary]:
    """Best-effort working-copy masking, NOT anonymization or a gateway for external AI."""
    value = normalize(text)
    categories = []
    total = 0
    for name, pattern in MASKS:
        replacement = r"\1 [masked] " if name == "secret" else " [masked] "
        value, count = pattern.subn(replacement, value)
        if count:
            categories.append(name)
            total += count
    return value, PrivacySummary(masked_categories=categories, masked_spans=total)


# Bounded clauses avoid combining an unrelated action from a distant paragraph.
ACTION = (
    r"перев[ео]д|перевести|отправ|соо?бщ|назов|назват|введ|оплат|внес|"
    r"аудар|жібер|айтың|беріңіз|төле"
)
MONEY = r"деньг|счет|счёт|код|парол|ақша|шот|құпиясөз|otp|cvv|pin"
RULES: dict[SignalCode, tuple[str, str]] = {
    "safe_account": (r"безопасн\w*\s+счет|резервн\w*\s+счет|қауіпсіз\s+шот", ACTION),
    "credentials": (r"смс|sms|otp|cvv|pin|код\w*\s+подтвержд|парол|растау\s+код|құпиясөз", ACTION),
    "remote_access": (
        r"anydesk|teamviewer|удален\w*\s+доступ|қашықтан|экран",
        r"установ|скача|включ|орнат|қосыңыз",
    ),
    "secrecy": (
        r"никому\s+не\s+говор|сохран\w*\s+.{0,30}секрет|ешкімге\s+айтпа|құпия\s+ұста",
        r"разговор|перевод|деньг|банк|ақша|аудар|әңгіме",
    ),
    "impersonation": (
        r"сотрудник\w*\s+банка|служб\w*\s+безопасност|полиц|банк\s+қызметкер",
        ACTION + r"|установ|орнат",
    ),
    "advance_fee": (
        r"приз|выигрыш|ваканси|работ\w*\s+.{0,20}(?:получ|доступ)|кредит|жүлде|ұтыс|несие|жұмыс",
        r"предоплат|взнос|комисс?и|алдын\s+ала\s+төлем",
    ),
}
COMPILED = {code: (re.compile(a), re.compile(b)) for code, (a, b) in RULES.items()}
NEGATED = re.compile(
    r"\b(?:не|нельзя|никогда\s+не)\s+(?:переводите|переводи|сообщайте|сообщай|называйте|"
    r"передавайте|отправляйте|устанавливайте|платите)\b|"
    r"аудармаңыз|бермеңіз|жібермеңіз|орнатпаңыз|төлемеңіз"
)


def analyze(body: ScamCheckRequest) -> ScamCheckResult:
    value, privacy = mask(body.text)
    # A warning must not suppress a subsequent demand after a contrastive conjunction.
    clauses = re.split(r"[.!?;\n]+|\b(?:но|бірақ)\b|,\s*а\s+", value)
    found: set[SignalCode] = set()
    ambiguous = False
    for clause in clauses:
        if len(clause.strip()) < 8:
            continue
        for code, (subject, action) in COMPILED.items():
            if subject.search(clause) and action.search(clause):
                if NEGATED.search(clause):
                    ambiguous = True
                elif code != "impersonation" or re.search(MONEY + r"|установ|орнат", clause):
                    found.add(code)
    index = body.language == "kk"
    status: Literal["signals_detected", "no_known_signals", "insufficient_context"] = (
        "signals_detected"
        if found
        else "insufficient_context"
        if ambiguous or len(re.sub(r"\W", "", value)) < 12
        else "no_known_signals"
    )
    return ScamCheckResult(
        language=body.language,
        status=status,
        signals=[
            ScamSignal(code=c, explanation=EXPLANATIONS[c][index]) for c in RULES if c in found
        ],
        guidance=GUIDANCE[index],
        limitation=LIMITATION[index],
        privacy=privacy,
    )


def matched_phrases(text: str, limit: int = 4) -> list[str]:
    """Words of the masked copy that made a rule fire. Numbers and secrets stay masked."""
    value, _ = mask(text)
    phrases: list[str] = []
    for clause in re.split(r"[.!?;\n]+|\b(?:но|бірақ)\b|,\s*а\s+", value):
        if len(clause.strip()) < 8 or NEGATED.search(clause):
            continue
        for code, (subject, action) in COMPILED.items():
            first, second = subject.search(clause), action.search(clause)
            if not first or not second:
                continue
            if code == "impersonation" and not re.search(MONEY + r"|установ|орнат", clause):
                continue
            for match in (first, second):
                start, end = match.span()
                while start and clause[start - 1].isalnum():
                    start -= 1
                while end < len(clause) and clause[end].isalnum():
                    end += 1
                phrase = clause[start:end].strip()[:60]
                if phrase and phrase not in phrases:
                    phrases.append(phrase)
    return phrases[:limit]
