#!/usr/bin/env python3
"""生成 PDG 转 PDF 的启动图标与旧版圆形图标。

设计坐标基于 108×108 adaptive-icon 画布；前景内容保持在系统安全区内。
依赖 Pillow 和 Noto Sans Bold：
    python3 tools/generate_launcher_icons.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "app" / "src" / "main" / "res"
FONT_PATH = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"

DENSITIES = {
    "mdpi": (48, 108),
    "hdpi": (72, 162),
    "xhdpi": (96, 216),
    "xxhdpi": (144, 324),
    "xxxhdpi": (192, 432),
}

BLUE_TOP = (59, 130, 246, 255)
BLUE_BOTTOM = (29, 78, 216, 255)
BLUE = (37, 99, 235, 255)
LIGHT_BLUE = (219, 234, 254, 255)
IMAGE_BG = (234, 241, 255, 255)
RED = (239, 68, 68, 255)
WHITE = (255, 255, 255, 255)


def font(size: float, scale: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, max(1, int(round(size * scale))))


def vertical_gradient(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for y in range(size):
        t = y / max(1, size - 1)
        color = tuple(
            int(BLUE_TOP[i] + (BLUE_BOTTOM[i] - BLUE_TOP[i]) * t)
            for i in range(4)
        )
        draw.line((0, y, size, y), fill=color)
    return image


def rounded_rect(draw: ImageDraw.ImageDraw, scale: float, box, radius: float, fill):
    draw.rounded_rectangle(
        tuple(v * scale for v in box),
        radius=radius * scale,
        fill=fill,
    )


def text_center(draw: ImageDraw.ImageDraw, scale: float, xy, text: str, size: float, fill):
    draw.text(
        tuple(v * scale for v in xy),
        text,
        font=font(size, scale),
        fill=fill,
        anchor="mm",
    )


def text_left(draw: ImageDraw.ImageDraw, scale: float, xy, text: str, size: float, fill):
    draw.text(
        tuple(v * scale for v in xy),
        text,
        font=font(size, scale),
        fill=fill,
        anchor="lm",
    )


def line(draw: ImageDraw.ImageDraw, scale: float, points, width: float, fill):
    draw.line(
        [(x * scale, y * scale) for x, y in points],
        fill=fill,
        width=max(1, int(round(width * scale))),
        joint="curve",
    )


def add_shadow(base: Image.Image, scale: float, box, radius: float, blur: float,
               offset_y: float, alpha: int):
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shadow)
    x1, y1, x2, y2 = box
    rounded_rect(
        draw,
        scale,
        (x1, y1 + offset_y, x2, y2 + offset_y),
        radius,
        (8, 25, 70, alpha),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur * scale))
    base.alpha_composite(shadow)


def draw_foreground(size: int) -> Image.Image:
    """绘制 adaptive icon 前景；不包含背景。"""
    scale = size / 108.0
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    page = (30, 23, 78, 82)
    add_shadow(image, scale, page, 7, 4.5, 2.5, 85)

    draw = ImageDraw.Draw(image)
    rounded_rect(draw, scale, page, 7, WHITE)

    # 右上角折页
    fold = 10
    x2, y1 = page[2], page[1]
    draw.polygon(
        [
            ((x2 - fold) * scale, y1 * scale),
            (x2 * scale, (y1 + fold) * scale),
            ((x2 - fold) * scale, (y1 + fold) * scale),
        ],
        fill=LIGHT_BLUE,
    )
    line(
        draw,
        scale,
        [(x2 - fold, y1), (x2 - fold, y1 + fold), (x2, y1 + fold)],
        1.2,
        (191, 219, 254, 255),
    )

    text_left(draw, scale, (37, 33), "PDG", 12.5, BLUE)
    line(draw, scale, [(37, 41), (71, 41)], 1.5, LIGHT_BLUE)

    # 扫描图片缩略图：太阳 + 山形，表达“扫描页内容”
    rounded_rect(draw, scale, (37, 47, 71, 67), 4, IMAGE_BG)
    draw.ellipse(
        tuple(v * scale for v in (61, 51, 65, 55)),
        fill=(96, 165, 250, 255),
    )
    draw.polygon(
        [
            (39 * scale, 65 * scale),
            (47 * scale, 56 * scale),
            (54 * scale, 62 * scale),
            (59 * scale, 58 * scale),
            (69 * scale, 65 * scale),
        ],
        fill=BLUE,
    )

    # PDF 输出角标
    badge = (53, 70, 82, 85)
    add_shadow(image, scale, badge, 7.5, 2.2, 1.4, 70)
    draw = ImageDraw.Draw(image)
    rounded_rect(draw, scale, badge, 7.5, RED)
    text_center(draw, scale, (67.5, 77.8), "PDF", 9.2, WHITE)

    return image


def draw_legacy_round(size: int) -> Image.Image:
    scale = size / 108.0
    background = vertical_gradient(size)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)

    result = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    result = Image.composite(background, result, mask)
    foreground = draw_foreground(size)
    result.alpha_composite(foreground)
    return result


def main():
    for density, (legacy_size, foreground_size) in DENSITIES.items():
        mipmap = RES / f"mipmap-{density}"
        mipmap.mkdir(parents=True, exist_ok=True)

        foreground = draw_foreground(foreground_size)
        foreground.save(mipmap / "ic_launcher_foreground.png", optimize=True)

        legacy = draw_legacy_round(legacy_size)
        legacy.save(mipmap / "ic_launcher_round.png", optimize=True)

    # 应用内头部 LOGO：裁掉 adaptive icon 为系统遮罩预留的透明边距
    brand = draw_foreground(432)
    bbox = brand.getbbox()
    if bbox:
        margin = 10
        left, top, right, bottom = bbox
        left = max(0, left - margin)
        top = max(0, top - margin)
        right = min(432, right + margin)
        bottom = min(432, bottom + margin)
        brand = brand.crop((left, top, right, bottom))
    brand_dir = RES / "drawable-nodpi"
    brand_dir.mkdir(parents=True, exist_ok=True)
    brand.save(brand_dir / "ic_brand_mark.png", optimize=True)

    preview = draw_legacy_round(432)
    preview.save("/tmp/pdg-icon-b-final.png")
    print("generated launcher icons; preview=/tmp/pdg-icon-b-final.png")


if __name__ == "__main__":
    main()
