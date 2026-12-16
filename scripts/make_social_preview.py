#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Vik033
"""Create data/social-preview.png (1280x640), the picture GitHub shows when the repository is shared.

    python3 scripts/make_social_preview.py

Needs Pillow (python3-pil) and GdkPixbuf's SVG loader (installed with GTK). Upload the result under
Settings -> General -> Social preview on GitHub. Run scripts/make_screenshots.py first if the screenshots changed.
"""

import io
import sys
from pathlib import Path

import gi
from PIL import Image, ImageDraw, ImageFilter, ImageFont

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "social-preview.png"
W, H = 1280, 640
FONTS = ["/usr/share/fonts/truetype/ubuntu/UbuntuSans[wdth,wght].ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    for path in FONTS:
        if Path(path).is_file():
            f = ImageFont.truetype(path, size)
            try:
                f.set_variation_by_name("Bold" if bold else "Regular")
            except (OSError, AttributeError, ValueError):
                pass  # not a variable font
            return f
    return ImageFont.load_default()


# background: soft blue -> white, left to right
background = Image.new("RGB", (W, H))
pixels = background.load()
for x in range(W):
    t = x / (W - 1)
    color = (int(214 + 41 * t), int(228 + 27 * t), int(250 + 5 * t))
    for y in range(H):
        pixels[x, y] = color
image = background.convert("RGBA")

# the logo, rendered from the SVG so the gradient is right
svg = ROOT / "data/icons/hicolor/scalable/apps/io.github.vik033.AppImageManager.svg"
pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(str(svg), 240, 240)
_ok, png = pixbuf.save_to_bufferv("png", [], [])
logo = Image.open(io.BytesIO(png)).convert("RGBA")
image.alpha_composite(logo, (80, 110))

draw = ImageDraw.Draw(image)
dark, muted = (36, 36, 40), (82, 88, 100)
# the title shrinks until it clearly stays left of the screenshot
shot_width = round(Image.open(ROOT / "data/screenshots/03-installed.png").width * 520 / Image.open(ROOT / "data/screenshots/03-installed.png").height)
room = W - shot_width - 70 - 80 - 40
size = 74
while size > 30 and draw.textlength("AppImage Manager", font=font(size, True)) > room:
    size -= 2
draw.text((80, 380 + (74 - size) // 2), "AppImage Manager", font=font(size, True), fill=dark)
draw.text((80, 478), "Install AppImages like normal apps.", font=font(34, False), fill=muted)
draw.text((80, 530), "No terminal needed.", font=font(34, False), fill=muted)

# one screenshot on the right, with rounded corners and a soft shadow
shot = Image.open(ROOT / "data/screenshots/03-installed.png").convert("RGBA")
height = 520
shot = shot.resize((round(shot.width * height / shot.height), height), Image.LANCZOS)
mask = Image.new("L", shot.size, 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, *shot.size), radius=22, fill=255)
shot.putalpha(mask)
x, y = W - shot.width - 70, (H - height) // 2
shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
ImageDraw.Draw(shadow).rounded_rectangle((x, y + 14, x + shot.width, y + 14 + height), radius=22, fill=(0, 0, 0, 90))
image = Image.alpha_composite(image, shadow.filter(ImageFilter.GaussianBlur(18)))
image.alpha_composite(shot, (x, y))

OUT.parent.mkdir(parents=True, exist_ok=True)
image.convert("RGB").save(OUT, optimize=True)
print(f"saved {OUT} ({OUT.stat().st_size // 1024} KiB)")
