"""生成程序图标 assets/calculator.ico（仅在需要重新生成图标时运行）。"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "calculator.ico")


def draw(size: int) -> Image.Image:
    scale = size / 256
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw_ctx = ImageDraw.Draw(image)

    def box(x0, y0, x1, y1, fill, radius=0):
        draw_ctx.rounded_rectangle(
            [x0 * scale, y0 * scale, x1 * scale, y1 * scale],
            radius=radius * scale,
            fill=fill,
        )

    box(24, 16, 232, 240, (0, 103, 192, 255), radius=36)  # 机身
    box(44, 36, 212, 100, (255, 255, 255, 255), radius=14)  # 显示屏

    colors = [
        (255, 255, 255, 255),
        (255, 255, 255, 255),
        (255, 255, 255, 255),
        (255, 255, 255, 255),
        (255, 255, 255, 255),
        (255, 255, 255, 255),
        (255, 255, 255, 255),
        (255, 196, 61, 255),
    ]
    index = 0
    for row in range(2):
        for column in range(4):
            x0 = 44 + column * 44
            y0 = 118 + row * 54
            box(x0, y0, x0 + 38, y0 + 44, colors[index], radius=10)
            index += 1
    return image


def main() -> None:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    base = draw(256)
    base.save(OUT, format="ICO", sizes=[(s, s) for s in sizes])
    print("icon written:", OUT)


if __name__ == "__main__":
    main()
