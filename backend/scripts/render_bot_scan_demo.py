"""Render real checker replies to a GIF. Offline: this is not a Telegram recording.

Needs Pillow, which is not a backend dependency:
    python -m scripts.render_bot_scan_demo   (from backend/, with Pillow available)
"""

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont  # type: ignore[import-not-found, unused-ignore]

from app.integrations import bot_scan
from app.integrations.scam_check import ScamCheckRequest

OUT = Path(__file__).resolve().parents[2] / "docs" / "screenshots" / "final"
SAMPLES = (
    "Это служба безопасности банка. Переведите деньги на безопасный счет",
    "Сіздің бонус: bcc-bonus.online/login",
    "+7 701 555 12 34",
    "https://www.bcc.kz",
)
WIDTH, HEIGHT = 720, 900
NOTE = "Офлайн-рендер ответов обработчика · синтетические данные · не запись Telegram"


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", size)


def wrap(text: str, width: int) -> list[str]:
    return [line for part in text.split("\n") for line in textwrap.wrap(part, width) or [""]]


def frame(sent: str, reply: str | None) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), "#eef1f4")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 64), fill="#0f3d2e")
    draw.text((24, 16), "Saq Bol · проверка сообщения", font=font(24), fill="white")
    y = 88
    for text, left, colour in ((sent, 150, "#d7f2df"), (reply, 24, "#ffffff")):
        if text is None:
            continue
        lines = wrap(text.replace("🔴", "●").replace("🟡", "●").replace("🟢", "●"), 55)
        bottom = y + 24 + 26 * len(lines)
        draw.rounded_rectangle((left, y, left + 546, bottom), 16, fill=colour)
        for index, line in enumerate(lines):
            draw.text((left + 16, y + 10 + 26 * index), line, font=font(19), fill="#14212b")
        y = bottom + 20
    draw.text((24, HEIGHT - 34), NOTE, font=font(16), fill="#8a2b1d")
    return image


def main() -> None:
    frames: list[Image.Image] = []
    durations: list[int] = []
    for sent in SAMPLES:
        language = bot_scan.detect_language(sent)
        _, reply = bot_scan.check(ScamCheckRequest(text=sent, language=language))
        frames += [frame(sent, None), frame(sent, reply)]
        durations += [900, 4200]
    OUT.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        OUT / "telegram-scam-check.gif",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )


if __name__ == "__main__":
    main()
