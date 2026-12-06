#!/usr/bin/env python3
"""
Generates clean, high-contrast MacroPulse brand assets into assets/:
- avatar_face.jpg (512x512): Pulsing pulse-line + globe emblem for PiP host bubble
- channel_logo.png (800x800): YouTube channel profile icon
- outro_macropulse.jpg (1080x1920): Dark-mode end screen with legal disclaimer
- default_bg.jpg (1080x1920): Dark-mode financial grid background fallback
"""

import os
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)


def _pick_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


FONT_BOLD = _pick_font([
    "/System/Library/Fonts/Supplemental/Impact.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
])

FONT_SANS = _pick_font([
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]) or FONT_BOLD


def _draw_grid(draw: ImageDraw.ImageDraw, w: int, h: int, step: int = 60):
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=(20, 32, 48), width=1)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=(20, 32, 48), width=1)


def _draw_pulse_emblem(draw: ImageDraw.ImageDraw, cx: int, cy: int, radius: int):
    # Outer glow rings
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        fill=(12, 22, 36),
        outline=(0, 230, 140),
        width=max(4, radius // 22),
    )
    inner_r = int(radius * 0.84)
    draw.ellipse(
        [cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r],
        outline=(255, 215, 0),
        width=max(2, radius // 45),
    )

    # Financial heartbeat / pulse line across emblem
    pts = [
        (cx - int(radius * 0.68), cy + int(radius * 0.08)),
        (cx - int(radius * 0.36), cy + int(radius * 0.08)),
        (cx - int(radius * 0.20), cy - int(radius * 0.34)),
        (cx - int(radius * 0.02), cy + int(radius * 0.38)),
        (cx + int(radius * 0.18), cy - int(radius * 0.44)),
        (cx + int(radius * 0.36), cy + int(radius * 0.14)),
        (cx + int(radius * 0.48), cy - int(radius * 0.05)),
        (cx + int(radius * 0.68), cy - int(radius * 0.05)),
    ]
    draw.line(pts, fill=(0, 240, 150), width=max(5, radius // 18), joint="curve")


def ensure_brand_assets(force: bool = False):
    avatar_path = ASSETS_DIR / "avatar_face.jpg"
    logo_path = ASSETS_DIR / "channel_logo.png"
    logo_circ_path = ASSETS_DIR / "channel_logo_circular.png"
    banner_path = ASSETS_DIR / "channel_banner.jpg"
    outro_path = ASSETS_DIR / "outro_macropulse.jpg"
    bg_path = ASSETS_DIR / "default_bg.jpg"

    # 1. Avatar Face (512x512)
    if force or not avatar_path.exists():
        im = Image.new("RGB", (512, 512), (10, 16, 28))
        d = ImageDraw.Draw(im)
        _draw_grid(d, 512, 512, 48)
        _draw_pulse_emblem(d, 256, 236, 175)
        fnt = ImageFont.truetype(FONT_SANS, 44) if FONT_SANS else ImageFont.load_default()
        txt = "MP"
        bb = d.textbbox((0, 0), txt, font=fnt)
        d.text((256 - (bb[2] - bb[0]) // 2, 428), txt, font=fnt, fill=(255, 215, 0))
        im.save(avatar_path, quality=95)

    # 2. Channel Logo (800x800) + Circular PNG
    if force or not logo_path.exists() or not logo_circ_path.exists():
        im = Image.new("RGB", (800, 800), (8, 14, 24))
        d = ImageDraw.Draw(im)
        _draw_grid(d, 800, 800, 64)
        _draw_pulse_emblem(d, 400, 355, 235)
        fnt_title = ImageFont.truetype(FONT_BOLD, 78) if FONT_BOLD else ImageFont.load_default()
        t = "MACROPULSE"
        bb = d.textbbox((0, 0), t, font=fnt_title)
        d.text((400 - (bb[2] - bb[0]) // 2, 625), t, font=fnt_title, fill=(255, 255, 255))
        im.save(logo_path)

        mask = Image.new("L", (800, 800), 0)
        ImageDraw.Draw(mask).ellipse((16, 16, 784, 784), fill=255)
        circ = Image.new("RGBA", (800, 800), (0, 0, 0, 0))
        circ.paste(im, (0, 0), mask)
        circ.save(logo_circ_path)

    # 3. YouTube Channel Art / Banner (2560x1440, safe zone centered at 1546x423)
    if force or not banner_path.exists():
        im = Image.new("RGB", (2560, 1440), (8, 13, 24))
        d = ImageDraw.Draw(im)
        _draw_grid(d, 2560, 1440, 80)

        # Subtle glowing trendlines across full canvas
        pts_bg1 = [(0, 1120), (420, 980), (780, 1040), (1280, 760), (1780, 820), (2200, 520), (2560, 390)]
        pts_bg2 = [(0, 1240), (500, 1140), (960, 1180), (1440, 920), (1950, 960), (2560, 640)]
        d.line(pts_bg1, fill=(14, 58, 52), width=6)
        d.line(pts_bg2, fill=(38, 48, 72), width=4)

        # Safe zone center (x: 507..2053, y: 508..931)
        _draw_pulse_emblem(d, 740, 720, 145)

        fnt_brand = ImageFont.truetype(FONT_BOLD, 128) if FONT_BOLD else ImageFont.load_default()
        fnt_tag = ImageFont.truetype(FONT_SANS, 40) if FONT_SANS else ImageFont.load_default()
        fnt_pill = ImageFont.truetype(FONT_SANS, 30) if FONT_SANS else ImageFont.load_default()

        d.text((940, 585), "MACROPULSE", font=fnt_brand, fill=(255, 255, 255))
        d.text((945, 735), "INDIA  •  GLOBAL MARKETS  •  GEOPOLITICS  •  CRYPTO", font=fnt_tag, fill=(0, 240, 150))

        # Subtle disclaimer pill inside safe zone
        disc = "INFORMATIONAL & EDUCATIONAL ONLY  •  NOT FINANCIAL ADVICE"
        bb_d = d.textbbox((0, 0), disc, font=fnt_pill)
        px1, py1 = 945, 815
        px2, py2 = px1 + (bb_d[2] - bb_d[0]) + 36, py1 + (bb_d[3] - bb_d[1]) + 22
        d.rounded_rectangle([(px1, py1), (px2, py2)], radius=12, fill=(14, 22, 36), outline=(255, 215, 0), width=2)
        d.text((px1 + 18, py1 + 9), disc, font=fnt_pill, fill=(255, 230, 0))

        im.save(banner_path, quality=95)

    # 4. Default Dark Financial Grid BG (1080x1920)
    if force or not bg_path.exists():
        im = Image.new("RGB", (1080, 1920), (10, 15, 26))
        d = ImageDraw.Draw(im)
        _draw_grid(d, 1080, 1920, 72)
        for i in range(6):
            y0 = 400 + i * 180
            d.line([(0, y0), (1080, y0 - 220)], fill=(18, 45, 55), width=3)
        im.save(bg_path, quality=92)

    # 5. Outro Card (1080x1920)
    if force or not outro_path.exists():
        im = Image.new("RGB", (1080, 1920), (10, 15, 26))
        d = ImageDraw.Draw(im)
        _draw_grid(d, 1080, 1920, 72)
        _draw_pulse_emblem(d, 540, 620, 230)

        fnt_brand = ImageFont.truetype(FONT_BOLD, 96) if FONT_BOLD else ImageFont.load_default()
        fnt_sub = ImageFont.truetype(FONT_SANS, 34) if FONT_SANS else ImageFont.load_default()
        fnt_cta = ImageFont.truetype(FONT_SANS, 40) if FONT_SANS else ImageFont.load_default()

        brand = "MACROPULSE"
        bb = d.textbbox((0, 0), brand, font=fnt_brand)
        d.text((540 - (bb[2] - bb[0]) // 2, 900), brand, font=fnt_brand, fill=(255, 255, 255))

        sub = "INDIA • GLOBAL MARKETS • GEOPOLITICS"
        bb2 = d.textbbox((0, 0), sub, font=fnt_sub)
        d.text((540 - (bb2[2] - bb2[0]) // 2, 1020), sub, font=fnt_sub, fill=(0, 230, 140))

        cta = "SUBSCRIBE FOR DAILY MARKET BRIEFINGS"
        bb3 = d.textbbox((0, 0), cta, font=fnt_cta)
        d.rounded_rectangle([(110, 1140), (970, 1235)], radius=24, fill=(255, 215, 0))
        d.text((540 - (bb3[2] - bb3[0]) // 2, 1165), cta, font=fnt_cta, fill=(10, 15, 26))

        im.save(outro_path, quality=94)


if __name__ == "__main__":
    ensure_brand_assets(force=True)
    print("MacroPulse brand assets generated in", ASSETS_DIR)
