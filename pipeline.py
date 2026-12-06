#!/usr/bin/env python3
"""
MacroPulse Automated YouTube Shorts Renderer
- 1080x1920 vertical, 30 FPS, Pillow + FFmpeg rawvideo pipe
- High-frequency visual pacing with live dark-mode charts + newsroom imagery
- Kinetic word-level subtitles with neon yellow keyword highlights
- Pulsing MacroPulse host PiP bubble + top ticker pill
- Permanent corner legal disclaimer on every frame (Info Only / Not Financial Advice)
"""

import os
import re
import json
import math
import shutil
import asyncio
import hashlib
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

import compliance_guard
import brand_assets

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
OUTPUT_DIR = BASE_DIR / "output"
FINAL_DIR = BASE_DIR / "final"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
FINAL_DIR.mkdir(parents=True, exist_ok=True)

FFMPEG_BIN = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
_venv_tts = BASE_DIR / ".venv" / "bin" / "edge-tts"
EDGE_TTS_BIN = str(_venv_tts) if _venv_tts.exists() else (shutil.which("edge-tts") or "edge-tts")


def _pick_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


FONT_PATH = _pick_font([
    "/System/Library/Fonts/Supplemental/Impact.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
])

FONT_BADGE = _pick_font([
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]) or FONT_PATH

VIDEO_PRESET = {
    "split_threshold_sec": 3.4,
    "enhance_contrast": 1.10,
    "enhance_color": 1.12,
    "enhance_sharpness": 1.18,
    "enhance_brightness": 1.02,
    "bg_music_pool": [
        "the_escalation.mp3",
        "relent_tension.mp3",
        "smoking_gun.mp3",
        "hitman_epic.mp3",
        "sovereign_history.mp3",
        "comfortable_mystery_2.mp3",
    ],
    "bg_volume": 0.12,
    "progress_bar_height": 14,
}

TOPIC = {}


def select_bg_music(topic: dict) -> Path | None:
    explicit = topic.get("bg_music")
    if explicit:
        p = ASSETS_DIR / explicit
        if p.exists():
            return p

    available = [ASSETS_DIR / name for name in VIDEO_PRESET["bg_music_pool"] if (ASSETS_DIR / name).exists()]
    if not available:
        return None

    registry_path = FINAL_DIR / "uploaded_registry.json"
    if registry_path.exists():
        try:
            reg = json.loads(registry_path.read_text(encoding="utf-8"))
            if isinstance(reg, dict) and reg:
                last_entry = list(reg.values())[-1]
                last_track = last_entry.get("bg_music") if isinstance(last_entry, dict) else None
                names = [p.name for p in available]
                if last_track in names:
                    return available[(names.index(last_track) + 1) % len(available)]
                return available[len(reg) % len(available)]
        except Exception:
            pass

    tid = topic.get("id", "default")
    digest = int(hashlib.md5(tid.encode("utf-8")).hexdigest(), 16)
    return available[digest % len(available)]


def enhance_scene_image(img: Image.Image) -> Image.Image:
    img = ImageEnhance.Brightness(img).enhance(VIDEO_PRESET["enhance_brightness"])
    img = ImageEnhance.Contrast(img).enhance(VIDEO_PRESET["enhance_contrast"])
    img = ImageEnhance.Color(img).enhance(VIDEO_PRESET["enhance_color"])
    img = ImageEnhance.Sharpness(img).enhance(VIDEO_PRESET["enhance_sharpness"])
    return img


async def generate_voiceover(script_segments, out_audio_path: Path):
    full_text = " ".join([seg[0] for seg in script_segments])
    temp_vtt = out_audio_path.with_suffix(".vtt")

    cmd = [
        EDGE_TTS_BIN,
        "--text", full_text,
        "--voice", "en-US-ChristopherNeural",
        "--rate", "+10%",
        "--write-media", str(out_audio_path),
        "--write-subtitles", str(temp_vtt),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"edge-tts failed: {proc.stderr}")

    probe = subprocess.run([FFMPEG_BIN, "-i", str(out_audio_path)], capture_output=True, text=True)
    duration = 34.0
    for line in probe.stderr.splitlines():
        if "Duration:" in line:
            parts = line.split("Duration:")[1].split(",")[0].strip().split(":")
            duration = float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
            break

    timed_subs = []
    if temp_vtt.exists():
        blocks = temp_vtt.read_text(encoding="utf-8").strip().split("\n\n")
        for b in blocks:
            lines = [l.strip() for l in b.splitlines() if l.strip()]
            time_line, text_lines = None, []
            for l in lines:
                if "-->" in l:
                    time_line = l
                elif time_line and not l.isdigit():
                    text_lines.append(l)
            if time_line and text_lines:
                start_str, end_str = [x.strip() for x in time_line.split("-->")]

                def p_time(s):
                    s = s.replace(",", ".")
                    p = s.split(":")
                    if len(p) == 3:
                        return float(p[0]) * 3600 + float(p[1]) * 60 + float(p[2])
                    return float(p[0]) * 60 + float(p[1])

                timed_subs.append((p_time(start_str), p_time(end_str), " ".join(text_lines)))

    return duration, timed_subs


def build_kinetic_word_schedule(timed_subs, keywords_set):
    chunks = []
    kw_upper = {k.upper() for k in keywords_set}
    for sub_start, sub_end, text in timed_subs:
        words = text.split()
        if not words:
            continue
        sub_dur = max(0.2, sub_end - sub_start)
        word_dur = sub_dur / len(words)
        i = 0
        while i < len(words):
            group = words[i : i + 3]
            if len(" ".join(group)) > 16 and len(group) > 2:
                group = words[i : i + 2]
            c_start = sub_start + i * word_dur
            c_end = sub_start + (i + len(group)) * word_dur
            word_timings = []
            for idx, w in enumerate(group):
                w_start = sub_start + (i + idx) * word_dur
                w_end = sub_start + (i + idx + 1) * word_dur
                clean = re.sub(r"[^\w%.-]", "", w).upper()
                word_timings.append({
                    "word": w,
                    "clean": clean,
                    "start": w_start,
                    "end": w_end,
                    "is_keyword": clean in kw_upper,
                })
            chunks.append({"start": c_start, "end": c_end, "words": word_timings})
            i += len(group)
    return chunks


def create_circular_avatar(avatar_img, size, glow_phase):
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((4, 4, size - 4, size - 4), fill=255)

    face_scaled = avatar_img.resize((size, size), Image.Resampling.LANCZOS)
    output = Image.new("RGBA", (size + 16, size + 16), (0, 0, 0, 0))
    output.paste(face_scaled, (8, 8), mask)

    draw_ring = ImageDraw.Draw(output)
    glow_alpha = int(190 + 65 * math.sin(glow_phase))
    draw_ring.ellipse((4, 4, size + 12, size + 12), outline=(0, 230, 140, glow_alpha), width=5)
    draw_ring.ellipse((2, 2, size + 14, size + 14), outline=(255, 215, 0, 160), width=2)
    return output


def create_vignette_overlay(width, height):
    vignette = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(vignette)
    cx, cy = width // 2, height // 2
    max_dist = math.sqrt(cx**2 + cy**2)
    step = max(25, width // 40)
    for r in range(int(max_dist), int(width * 0.42), -step):
        alpha = int(130 * ((r - width * 0.42) / (max_dist - width * 0.42)) ** 1.8)
        alpha = min(150, max(0, alpha))
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(0, 0, 0, alpha), width=step + 2)
    return vignette


def create_static_hud_overlay(width, height, badge_text: str, font_badge, font_disc) -> Image.Image:
    """Pre-renders the permanent corner legal disclaimer + top-left market badge."""
    hud = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(hud)
    s = width / 1080.0

    # Top-right permanent legal disclaimer pill (safe zone below progress bar)
    line1 = compliance_guard.CORNER_DISCLAIMER_LINE1
    line2 = compliance_guard.CORNER_DISCLAIMER_LINE2
    bb1 = d.textbbox((0, 0), line1, font=font_disc)
    bb2 = d.textbbox((0, 0), line2, font=font_disc)
    pad_x = int(14 * s)
    pad_y = int(11 * s)
    gap_y = int(6 * s)
    box_w = max(bb1[2] - bb1[0], bb2[2] - bb2[0]) + pad_x * 2
    box_h = (bb1[3] - bb1[1]) + (bb2[3] - bb2[1]) + pad_y * 2 + gap_y
    rx2 = width - int(24 * s)
    rx1 = rx2 - box_w
    ry1 = int(28 * s)
    ry2 = ry1 + box_h

    d.rounded_rectangle(
        [(rx1, ry1), (rx2, ry2)],
        radius=int(12 * s),
        fill=(10, 15, 26, 215),
        outline=(255, 215, 0, 180),
        width=max(2, int(2 * s)),
    )
    d.text((rx1 + pad_x, ry1 + int(7 * s)), line1, font=font_disc, fill=(255, 230, 0, 245))
    d.text((rx1 + pad_x, ry1 + int(7 * s) + (bb1[3] - bb1[1]) + gap_y), line2, font=font_disc, fill=(210, 220, 235, 230))

    # Top-left market / category badge
    if badge_text:
        b_txt = badge_text[:28].upper()
        bbb = d.textbbox((0, 0), b_txt, font=font_badge)
        bw = (bbb[2] - bbb[0]) + int(32 * s)
        bh = (bbb[3] - bbb[1]) + int(20 * s)
        bx1 = int(24 * s)
        by1 = int(28 * s)
        d.rounded_rectangle(
            [(bx1, by1), (bx1 + bw, by1 + bh)],
            radius=int(12 * s),
            fill=(10, 15, 26, 220),
            outline=(0, 230, 140, 220),
            width=max(2, int(2 * s)),
        )
        d.text((bx1 + int(16 * s), by1 + int(8 * s)), b_txt, font=font_badge, fill=(0, 240, 150, 255))

    return hud


def build_scene_schedule(script_segments, total_duration, available_keys=None):
    available_keys = set(available_keys or [])
    alt_motions = ["fast_push", "whip_pan_right", "dramatic_pull", "whip_pan_left", "punch_zoom"]
    schedule = []
    total_weights = sum(s[1] for s in script_segments)
    curr = 0.0
    shot_idx = 0

    for seg in script_segments:
        text, weight, scene_key, motion_type = seg
        seg_duration = (weight / total_weights) * total_duration
        sub_key = f"{scene_key}_b"
        is_outro = scene_key in ("outro", "outro_macropulse")

        if not is_outro and seg_duration > VIDEO_PRESET["split_threshold_sec"] and sub_key in available_keys:
            half = seg_duration / 2.0
            schedule.append({"idx": shot_idx, "scene_key": scene_key, "motion": motion_type, "start": curr, "end": curr + half, "text": text})
            shot_idx += 1
            schedule.append({"idx": shot_idx, "scene_key": sub_key, "motion": alt_motions[shot_idx % len(alt_motions)], "start": curr + half, "end": curr + seg_duration, "text": text})
            shot_idx += 1
        else:
            schedule.append({"idx": shot_idx, "scene_key": scene_key, "motion": motion_type, "start": curr, "end": curr + seg_duration, "text": text})
            shot_idx += 1
        curr += seg_duration
    return schedule


def get_scene_frame(scene_img, t_rel, dur, motion_type, target_w=1080, target_h=1920, shake=0):
    sw, sh = scene_img.size
    base_scale = max(target_w / sw, target_h / sh) * 1.10
    nw, nh = int(sw * base_scale), int(sh * base_scale)
    progress = max(0.0, min(1.0, t_rel / max(0.1, dur)))

    if motion_type in ("fast_push", "push_in"):
        zoom = 1.03 + 0.16 * (progress ** 0.8)
        pan_x = int(18 * math.sin(progress * math.pi))
        pan_y = int(14 * progress)
    elif motion_type in ("dramatic_pull", "zoom_out"):
        zoom = 1.18 - 0.14 * (progress ** 0.8)
        pan_x = int(16 * math.cos(progress * math.pi))
        pan_y = int(-12 * progress)
    elif motion_type in ("whip_pan_left", "pan_left"):
        zoom = 1.10
        pan_x = int(70 - 140 * progress)
        pan_y = int(10 * math.sin(progress * 2 * math.pi))
    elif motion_type in ("whip_pan_right", "pan_right"):
        zoom = 1.10
        pan_x = int(-70 + 140 * progress)
        pan_y = int(10 * math.cos(progress * 2 * math.pi))
    elif motion_type == "punch_zoom":
        zoom = 1.06 + 0.12 * math.sin(min(1.0, progress * 3.5) * math.pi / 2)
        pan_x = int(8 * math.sin(progress * 6))
        pan_y = int(12 * progress)
    elif motion_type == "bounce_in":
        zoom = 1.04 + 0.03 * math.sin(progress * 4 * math.pi)
        pan_x = int(10 * math.sin(progress * 3 * math.pi))
        pan_y = int(8 * math.cos(progress * 3 * math.pi))
    else:
        zoom = 1.04 + 0.06 * progress
        pan_x, pan_y = 0, 0

    if shake > 0:
        pan_x += int(shake * math.sin(t_rel * 45))
        pan_y += int(shake * math.cos(t_rel * 40))

    zw, zh = int(nw * zoom), int(nh * zoom)
    scaled = scene_img.resize((zw, zh), Image.Resampling.BICUBIC)
    crop_x = max(0, min(zw - target_w, (zw - target_w) // 2 + pan_x))
    crop_y = max(0, min(zh - target_h, (zh - target_h) // 2 + pan_y))
    return scaled.crop((crop_x, crop_y, crop_x + target_w, crop_y + target_h))


def render_multi_scene_shorts(audio_path, duration, timed_subs, out_video_path, scene_assets=None):
    ok, violations = compliance_guard.validate_topic_compliance(TOPIC)
    if not ok:
        raise RuntimeError(f"Compliance guard blocked rendering: {violations}")

    brand_assets.ensure_brand_assets()
    # Composite at 1080x1920 in Pillow for 4x faster CPU speed, then upscale to true 4K (2160x3840) in FFmpeg
    width, height = 1080, 1920
    out_width, out_height = 2160, 3840
    fps = 30
    total_frames = int(duration * fps)

    default_bg = ASSETS_DIR / "default_bg.jpg"
    active_assets = scene_assets or {}
    loaded_scenes = {}

    for k, p in active_assets.items():
        if Path(p).exists():
            try:
                raw_im = Image.open(p).convert("RGB")
                # Keep charts and outro crisp without over-saturating
                if k in ("avatar_face", "outro", "chart_main", "chart_zoom"):
                    loaded_scenes[k] = raw_im
                else:
                    loaded_scenes[k] = enhance_scene_image(raw_im)
            except Exception:
                loaded_scenes[k] = Image.open(default_bg).convert("RGB")
        else:
            loaded_scenes[k] = Image.open(default_bg).convert("RGB")

    avatar_face_img = loaded_scenes.get("avatar_face") or Image.open(ASSETS_DIR / "avatar_face.jpg").convert("RGB")
    fallback_scene = loaded_scenes.get("chart_main") or Image.open(default_bg).convert("RGB")

    schedule = build_scene_schedule(TOPIC["script"], duration, available_keys=loaded_scenes.keys())
    kinetic_chunks = build_kinetic_word_schedule(timed_subs, TOPIC.get("keywords", set()))

    font_main = ImageFont.truetype(FONT_PATH, 72)
    font_active = ImageFont.truetype(FONT_PATH, 82)
    font_badge = ImageFont.truetype(FONT_BADGE, 26)
    font_disc = ImageFont.truetype(FONT_BADGE, 20)

    vignette_overlay = create_vignette_overlay(width, height)
    hud_overlay = create_static_hud_overlay(width, height, TOPIC.get("badge", "MACROPULSE"), font_badge, font_disc)
    white_flash = Image.new("RGB", (width, height), (255, 255, 255))

    mixed_audio = OUTPUT_DIR / f"{TOPIC['id']}_voice_mixed.mp3"
    bg_track = select_bg_music(TOPIC)
    bg_vol = VIDEO_PRESET["bg_volume"]
    fade_out_start = max(1.0, duration - 2.0)

    if bg_track and bg_track.exists():
        mix_cmd = [
            FFMPEG_BIN, "-y",
            "-i", str(audio_path),
            "-stream_loop", "-1",
            "-i", str(bg_track),
            "-filter_complex",
            f"[0:a]acompressor=threshold=-18dB:ratio=2.5:attack=5:release=50,volume=1.08[v]; [1:a]highpass=f=90,lowpass=f=11000,volume={bg_vol},afade=t=in:ss=0:d=0.4,afade=t=out:st={fade_out_start:.2f}:d=2[bg]; [v][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "[aout]",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            str(mixed_audio),
        ]
    else:
        mix_cmd = [
            FFMPEG_BIN, "-y",
            "-i", str(audio_path),
            "-f", "lavfi",
            "-i", "aevalsrc=0.04*sin(2*PI*110*t)+0.025*sin(2*PI*146.83*t):s=24000",
            "-filter_complex",
            f"[0:a]volume=1.0[v]; [1:a]volume=0.18,afade=t=in:ss=0:d=0.6,afade=t=out:st={fade_out_start:.2f}:d=2[bg]; [v][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "[aout]",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            str(mixed_audio),
        ]
    subprocess.run(mix_cmd, capture_output=True)
    if not mixed_audio.exists():
        mixed_audio = audio_path

    ffmpeg_cmd = [
        FFMPEG_BIN, "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{width}x{height}",
        "-pix_fmt", "rgb24",
        "-r", str(fps),
        "-i", "-",
        "-i", str(mixed_audio),
        "-vf", f"scale={out_width}:{out_height}:flags=lanczos",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(out_video_path),
    ]

    pipe = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    print(f"Rendering {total_frames} frames ({duration:.1f}s) across {len(schedule)} scenes...")

    crossfade_dur = 0.18

    for f in range(total_frames):
        t = f / fps
        active_scene = schedule[0]
        next_scene = None
        for i, s in enumerate(schedule):
            if s["start"] <= t <= s["end"]:
                active_scene = s
                if i + 1 < len(schedule):
                    next_scene = schedule[i + 1]
                break

        t_rel = t - active_scene["start"]
        dur = active_scene["end"] - active_scene["start"]
        cur_img = loaded_scenes.get(active_scene["scene_key"], fallback_scene)

        shake_amt = 0
        if any(kw in active_scene["text"].upper() for kw in ("ALERT", "CRASH", "SURGE", "PLUNGED", "TARIFFS", "SANCTIONS", "RECORD")):
            if 0.15 < t_rel < 1.1:
                shake_amt = 8

        frame = get_scene_frame(cur_img, t_rel, dur, active_scene["motion"], width, height, shake=shake_amt)

        if t_rel < 0.08:
            flash_alpha = 0.20 * (1.0 - t_rel / 0.08)
            frame = Image.blend(frame, white_flash, flash_alpha)

        time_to_end = active_scene["end"] - t
        if next_scene and 0 <= time_to_end < crossfade_dur:
            alpha = (crossfade_dur - time_to_end) / crossfade_dur
            next_img = loaded_scenes.get(next_scene["scene_key"], fallback_scene)
            next_frame = get_scene_frame(next_img, 0.0, next_scene["end"] - next_scene["start"], next_scene["motion"], width, height)
            frame = Image.blend(frame, next_frame, alpha * 0.75)

        frame.paste(vignette_overlay, (0, 0), vignette_overlay)

        # Animated MacroPulse PiP bubble on non-outro scenes
        is_outro = active_scene["scene_key"] in ("outro", "outro_macropulse")
        if not is_outro:
            cur_size = int(196 + 10 * math.sin(t * 16.0))
            avatar_bubble = create_circular_avatar(avatar_face_img, cur_size, t * 7.0)
            av_x = 48
            av_y = height - 700 + int(5 * math.sin(t * 3.5))
            frame.paste(avatar_bubble, (av_x, av_y), avatar_bubble)

            badge_w, badge_h = 216, 42
            bx = av_x + (cur_size - badge_w) // 2 + 8
            by = av_y + cur_size + 6
            badge_ov = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            ImageDraw.Draw(badge_ov).rounded_rectangle(
                [(bx, by), (bx + badge_w, by + badge_h)],
                radius=14,
                fill=(10, 15, 26, 225),
                outline=(0, 230, 140, 230),
                width=2,
            )
            frame.paste(badge_ov, (0, 0), badge_ov)
            d_badge = ImageDraw.Draw(frame)
            bb_mp = d_badge.textbbox((0, 0), "MACROPULSE", font=font_badge)
            tx_mp = bx + (badge_w - (bb_mp[2] - bb_mp[0])) // 2
            d_badge.text((tx_mp, by + 7), "MACROPULSE", font=font_badge, fill="#00F096")

        # Kinetic center-screen captions
        active_chunk = None
        for c in kinetic_chunks:
            if c["start"] <= t <= c["end"]:
                active_chunk = c
                break

        if active_chunk:
            draw = ImageDraw.Draw(frame)
            center_y = height // 2 + 130
            chunk_elements = []
            for w_info in active_chunk["words"]:
                is_active = w_info["start"] <= t <= w_info["end"]
                fnt = font_active if is_active else font_main
                bbox = draw.textbbox((0, 0), w_info["word"], font=fnt)
                chunk_elements.append({
                    "word": w_info["word"],
                    "font": fnt,
                    "width": bbox[2] - bbox[0],
                    "is_active": is_active,
                    "is_keyword": w_info["is_keyword"],
                })

            word_gap = 22
            total_chunk_w = sum(e["width"] for e in chunk_elements) + (len(chunk_elements) - 1) * word_gap
            curr_x = (width - total_chunk_w) // 2

            for e in chunk_elements:
                if e["is_active"] or e["is_keyword"]:
                    color, stroke_w = "#FFE600", 12
                else:
                    color, stroke_w = "#FFFFFF", 9

                draw.text((curr_x + 6, center_y + 6), e["word"], font=e["font"], fill=(0, 0, 0, 180))
                draw.text((curr_x, center_y), e["word"], font=e["font"], fill=color, stroke_width=stroke_w, stroke_fill="black")
                curr_x += e["width"] + word_gap

        # Permanent corner legal disclaimer + market badge
        frame.paste(hud_overlay, (0, 0), hud_overlay)

        # Top progress bar
        pb_h = VIDEO_PRESET["progress_bar_height"]
        pb_w = int(width * min(1.0, max(0.0, t / max(0.1, duration))))
        if pb_w > 0:
            d_pb = ImageDraw.Draw(frame)
            d_pb.rectangle([(0, 0), (width, pb_h)], fill=(20, 20, 20))
            d_pb.rectangle([(0, 0), (pb_w, pb_h)], fill="#00F096")

        pipe.stdin.write(frame.tobytes())

    pipe.stdin.close()
    pipe.wait()
    if pipe.returncode != 0:
        err = pipe.stderr.read().decode()
        raise RuntimeError(f"FFmpeg render error: {err}")
    print(f"MacroPulse Short generated: {out_video_path}")
