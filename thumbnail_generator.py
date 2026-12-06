#!/usr/bin/env python3
"""
High-CTR Custom Thumbnail Generator for MacroPulse Shorts
- Generates a 1080x1920 JPEG (<2 MB) thumbnail combining the live market chart / scene photo,
  bold Impact hook text, ticker badge, MacroPulse emblem, and legal notice.
"""

import os
import textwrap
from pathlib import Path
from typing import Dict, Any
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"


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


def generate_thumbnail(topic: Dict[str, Any], scene_assets: Dict[str, Path], out_path: Path) -> Path:
    w, h = 1080, 1920
    bg_path = scene_assets.get("chart_main") or scene_assets.get("hook") or (ASSETS_DIR / "default_bg.jpg")
    if not Path(bg_path).exists():
        bg_path = ASSETS_DIR / "default_bg.jpg"

    im = Image.open(bg_path).convert("RGB")
    sw, sh = im.size
    scale = max(w / sw, h / sh)
    im = im.resize((int(sw * scale), int(sh * scale)), Image.Resampling.LANCZOS)
    cx = (im.width - w) // 2
    cy = (im.height - h) // 2
    im = im.crop((cx, cy, cx + w, cy + h))
    im = ImageEnhance.Brightness(im).enhance(0.68)

    # Dark gradient band across middle-lower half for crisp text legibility
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for y in range(620, 1480):
        alpha = int(205 * (1.0 - abs(y - 1050) / 430.0))
        alpha = max(40, min(215, alpha))
        od.line([(0, y), (w, y)], fill=(8, 12, 22, alpha))

    im = Image.alpha_composite(im.convert("RGBA"), overlay)
    d = ImageDraw.Draw(im)

    font_title = ImageFont.truetype(FONT_BOLD, 92)
    font_badge = ImageFont.truetype(FONT_SANS, 34)
    font_small = ImageFont.truetype(FONT_SANS, 24)

    # Top-left ticker / category badge
    badge = (topic.get("badge") or "MACROPULSE").upper()[:28]
    bbb = d.textbbox((0, 0), badge, font=font_badge)
    d.rounded_rectangle(
        [(44, 56), (44 + (bbb[2] - bbb[0]) + 40, 56 + (bbb[3] - bbb[1]) + 24)],
        radius=16,
        fill=(10, 15, 26, 235),
        outline=(0, 230, 140, 255),
        width=3,
    )
    d.text((64, 68), badge, font=font_badge, fill=(0, 240, 150, 255))

    # Top-right circular logo
    logo_path = ASSETS_DIR / "channel_logo_circular.png"
    if logo_path.exists():
        logo = Image.open(logo_path).convert("RGBA").resize((120, 120), Image.Resampling.LANCZOS)
        im.paste(logo, (w - 164, 44), logo)
        d = ImageDraw.Draw(im)

    # Bold 3-4 line hook headline in center
    raw_hook = (topic.get("hook") or topic.get("title") or "GLOBAL MARKET BRIEFING").split(" #")[0].strip()
    lines = textwrap.wrap(raw_hook.upper(), width=18)[:4]
    y_text = 780
    for idx, line in enumerate(lines):
        bb = d.textbbox((0, 0), line, font=font_title)
        lw = bb[2] - bb[0]
        lh = bb[3] - bb[1]
        tx = (w - lw) // 2
        color = "#FFE600" if idx % 2 == 1 else "#FFFFFF"
        d.text((tx + 6, y_text + 6), line, font=font_title, fill=(0, 0, 0, 210))
        d.text((tx, y_text), line, font=font_title, fill=color, stroke_width=10, stroke_fill="black")
        y_text += lh + 26

    # Bottom info-only pill
    disc = "INFO ONLY • NOT FINANCIAL ADVICE"
    dbb = d.textbbox((0, 0), disc, font=font_small)
    dx = (w - (dbb[2] - dbb[0])) // 2
    d.rounded_rectangle([(dx - 22, 1680), (dx + (dbb[2] - dbb[0]) + 22, 1734)], radius=14, fill=(10, 15, 26, 230), outline=(255, 215, 0, 200), width=2)
    d.text((dx, 1692), disc, font=font_small, fill=(255, 230, 0, 255))

    im.convert("RGB").save(out_path, "JPEG", quality=88, optimize=True)
    return out_path
