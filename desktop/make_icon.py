r"""Draw desktop/assets/bk-agent.ico (the window, taskbar and shortcut icon). Run again only to change the design:

    .\.venv\Scripts\python.exe -X utf8 -m desktop.make_icon
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "assets" / "bk-agent.ico"
SIZES = [16, 24, 32, 48, 64, 128, 256]
RED = (178, 34, 34)  # HUST red
CREAM = (250, 249, 245)
FONTS = [Path("C:/Windows/Fonts/segoeuib.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")]


def draw(size: int = 256) -> Image.Image:
    scale = 4  # draw large, then shrink, for smooth edges
    big = size * scale
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((0, 0, big - 1, big - 1), radius=big // 5, fill=RED)
    font_file = next((path for path in FONTS if path.is_file()), None)
    font = ImageFont.truetype(str(font_file), int(big * 0.46)) if font_file else ImageFont.load_default()
    text = "BK"
    left, top, right, bottom = pen.textbbox((0, 0), text, font=font)
    x = (big - (right - left)) / 2 - left
    y = (big - (bottom - top)) / 2 - top - big * 0.04
    pen.text((x, y), text, font=font, fill=CREAM)
    # a prompt underline: the "CLI agent" cue
    bar_h = max(scale * 2, big // 18)
    pen.rounded_rectangle((big * 0.30, big * 0.76, big * 0.70, big * 0.76 + bar_h), radius=bar_h // 2, fill=CREAM)
    return image.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    draw(256).save(OUT, format="ICO", sizes=[(size, size) for size in SIZES])
    print(f"Đã ghi {OUT}")


if __name__ == "__main__":
    main()
