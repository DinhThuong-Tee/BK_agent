r"""Draw desktop/assets/bk-agent.ico (the window, taskbar and shortcut icon). Run again only to change the design:

    .\.venv\Scripts\python.exe -X utf8 -m desktop.make_icon

The design (2026-12-15) is the web client's logo, web/src/layout/Logo.tsx: an open book with a spark above it, white on
the blue square. Coordinates below are in that SVG's 32×32 grid.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "assets" / "bk-agent.ico"
SIZES = [16, 24, 32, 48, 64, 128, 256]
BLUE = (29, 78, 216)  # --accent of the web client
WHITE = (255, 255, 255)


def _curve(start, control1, control2, end, steps: int = 24) -> list[tuple[float, float]]:
    """Points of a cubic Bézier curve."""
    points = []
    for index in range(steps + 1):
        t = index / steps
        u = 1 - t
        points.append((u**3 * start[0] + 3 * u * u * t * control1[0] + 3 * u * t * t * control2[0] + t**3 * end[0],
                       u**3 * start[1] + 3 * u * u * t * control1[1] + 3 * u * t * t * control2[1] + t**3 * end[1]))
    return points


def draw(size: int = 256) -> Image.Image:
    scale = 4  # draw large, then shrink, for smooth edges
    big = size * scale
    unit = big / 32
    at = lambda x, y: (x * unit, y * unit)  # noqa: E731 - SVG grid → pixels
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((0, 0, big - 1, big - 1), radius=int(9 * unit), fill=BLUE)
    # small icons get a thicker line so the book still reads at 16 px
    width = max(scale * 2, int((2.6 if size <= 32 else 1.9) * unit))
    # the book: top edges of both pages (curves), outer sides, bottom edges, spine
    left_top = _curve((16, 13.1), (13.3, 11.3), (10.4, 11.1), (7.5, 12.4))
    right_top = _curve((16, 13.1), (18.7, 11.3), (21.6, 11.1), (24.5, 12.4))
    left_bottom = _curve((16, 24.1), (13.3, 22.3), (10.4, 22.1), (7.5, 23.4))
    right_bottom = _curve((16, 24.1), (18.7, 22.3), (21.6, 22.1), (24.5, 23.4))
    for line in (left_top, right_top, left_bottom, right_bottom, [(7.5, 12.4), (7.5, 23.4)], [(24.5, 12.4), (24.5, 23.4)],
                 [(16, 13.1), (16, 24.1)]):
        pen.line([at(*point) for point in line], fill=WHITE, width=width, joint="curve")
    for x, y in ((7.5, 12.4), (24.5, 12.4), (7.5, 23.4), (24.5, 23.4), (16, 13.1), (16, 24.1)):  # round line ends
        cx, cy = at(x, y)
        pen.ellipse((cx - width / 2, cy - width / 2, cx + width / 2, cy + width / 2), fill=WHITE)
    # the spark: a four-pointed star centred at (16, 7.1)
    spark = [(16, 4.3), (16.95, 6.15), (18.8, 7.1), (16.95, 8.05), (16, 9.9), (15.05, 8.05), (13.2, 7.1), (15.05, 6.15)]
    pen.polygon([at(*point) for point in spark], fill=WHITE)
    return image.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    images = [draw(size) for size in SIZES]
    images[-1].save(OUT, format="ICO", sizes=[(size, size) for size in SIZES], append_images=images[:-1])
    print(f"Đã ghi {OUT}")


if __name__ == "__main__":
    main()
