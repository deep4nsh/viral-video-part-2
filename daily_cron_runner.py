#!/usr/bin/env python3
"""
Fully Autonomous Daily MacroPulse YouTube Shorts Creator & Uploader
- Scrapes Google News RSS + live yfinance market data (0 AI API keys)
- Enforces strict compliance guard (informational/educational only)
- Renders 1080x1920 Shorts with live dark-mode charts + corner disclaimer
- Uploads to YouTube & updates uploaded_registry.json
"""

import os
import sys
import json
import shutil
import asyncio
import argparse
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent
FINAL_DIR = BASE_DIR / "final"
LOGS_DIR = BASE_DIR / "logs"
FINAL_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_LOG = LOGS_DIR / "daily_uploads.log"

import compliance_guard
import news_fetcher
import asset_fetcher
import thumbnail_generator
import pipeline
import auto_uploader


def log_event(message: str):
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    line = f"[{timestamp}] {message}"
    print(line)
    with open(UPLOAD_LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main():
    parser = argparse.ArgumentParser(description="MacroPulse Daily Shorts Runner")
    parser.add_argument("--dry-run", action="store_true", help="Render video locally without uploading to YouTube")
    args = parser.parse_args()

    dry_run = args.dry_run or os.getenv("DRY_RUN", "").lower() == "true"

    log_event("=== STARTING MACROPULSE AUTOPILOT RUN ===")
    registry = auto_uploader.load_registry()

    # 18-hour cooldown guard (bypassed in dry-run or FORCE_UPLOAD=true)
    if not dry_run and os.getenv("FORCE_UPLOAD", "").lower() != "true" and registry:
        latest_ts = None
        for entry in registry.values():
            ts_str = entry.get("uploaded_at") if isinstance(entry, dict) else None
            if ts_str:
                try:
                    dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    if latest_ts is None or dt > latest_ts:
                        latest_ts = dt
                except ValueError:
                    pass
        if latest_ts is not None:
            hours_since = (datetime.now(timezone.utc) - latest_ts).total_seconds() / 3600.0
            if hours_since < 18.0:
                log_event(f"Skipping upload: last Short was {hours_since:.1f}h ago (< 18.0h cooldown).")
                sys.exit(0)

    # 1. Fetch fresh real-time topic from Google News RSS + yfinance (weekday-aware)
    cat_override = os.getenv("CATEGORY_OVERRIDE", "auto")
    chosen_topic = news_fetcher.get_next_topic(registry, category_override=cat_override)
    if not chosen_topic:
        log_event("No fresh compliant topic found.")
        sys.exit(0)

    log_event(f"Selected Topic: '{chosen_topic['title']}' (ID: {chosen_topic['id']}, Ticker: {chosen_topic.get('ticker')})")

    # 2. Stage live charts + photography
    asset_fetcher.wipe_temp_scene_assets()
    scene_assets = asset_fetcher.fetch_scene_assets(chosen_topic)
    log_event(f"Staged {len(scene_assets)} scene assets.")

    # 3. Synthesize voiceover
    audio_path = pipeline.OUTPUT_DIR / f"{chosen_topic['id']}_voice.mp3"
    duration, timed_subs = asyncio.run(pipeline.generate_voiceover(chosen_topic["script"], audio_path))
    log_event(f"Voiceover synthesized: {duration:.2f}s ({len(timed_subs)} subtitle blocks).")

    # 4. Render 1080x1920 Short
    out_video = FINAL_DIR / f"{chosen_topic['id']}_shorts_multiscene.mp4"
    if out_video.exists():
        out_video.unlink()

    chosen_topic["keywords"] = set(chosen_topic.get("keywords", []))
    pipeline.TOPIC = chosen_topic
    pipeline.render_multi_scene_shorts(audio_path, duration, timed_subs, out_video, scene_assets=scene_assets)
    log_event(f"Rendered video: {out_video.name}")

    if not os.getenv("GITHUB_ACTIONS"):
        preview_copy = BASE_DIR / f"preview_{chosen_topic['id']}.mp4"
        shutil.copy2(out_video, preview_copy)
        log_event(f"Saved local preview: {preview_copy.name}")

    # 5. Generate High-CTR Thumbnail & Engaging Metadata
    thumb_path = FINAL_DIR / f"{chosen_topic['id']}_thumbnail.jpg"
    thumbnail_generator.generate_thumbnail(chosen_topic, scene_assets, thumb_path)
    log_event(f"Generated custom thumbnail: {thumb_path.name}")

    tags_list = chosen_topic.get("tags", ["#shorts", "#finance", "#macropulse", "#markets", "#geopolitics"])
    hashtags_str = " ".join(t if t.startswith("#") else f"#{t}" for t in tags_list[:15])
    market_line = chosen_topic.get("market_summary", "Tracking live price action, macro liquidity, and global market structure.")
    range_line = chosen_topic.get("range_summary", "Data-driven market context for India and global desks.")

    base_desc = (
        f"📊 {chosen_topic['hook']}\n\n"
        f"🔎 Key Market Context:\n"
        f"• Asset Tracked: {chosen_topic.get('ticker_name', 'Global Markets')} ({chosen_topic.get('ticker', 'MACRO')})\n"
        f"• {market_line}\n"
        f"• {range_line}\n"
        f"• Source: {chosen_topic.get('source', 'Public Market Data')}\n\n"
        f"💬 What is your view on how this impacts Indian & global markets? Drop your thoughts below!\n"
        f"🔔 Subscribe to MacroPulse for daily 4K market & geopolitical briefings.\n\n"
        f"{hashtags_str}"
    )
    meta = {
        "title": chosen_topic["title"],
        "description": compliance_guard.enforce_description_disclaimer(base_desc),
        "tags": tags_list,
        "pinned_comment": compliance_guard.PINNED_COMMENT_DISCLAIMER,
        "video_file": str(out_video),
        "thumbnail_file": str(thumb_path),
        "duration_seconds": round(duration, 2),
    }
    meta_path = FINAL_DIR / f"{chosen_topic['id']}_metadata.json"
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    if dry_run:
        log_event("DRY_RUN enabled: skipping YouTube upload and cleanup.")
        return

    # 6. Upload to YouTube & update registry
    youtube = auto_uploader.get_authenticated_service()
    video_id, video_url = auto_uploader.upload_video(youtube, out_video, meta)

    bg_used = pipeline.select_bg_music(chosen_topic)
    registry[out_video.name] = {
        "youtube_id": video_id,
        "url": video_url,
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "title": chosen_topic["title"],
        "story_hash": chosen_topic.get("story_hash", chosen_topic["id"]),
        "bg_music": bg_used.name if bg_used else "synth",
    }
    auto_uploader.save_registry(registry)
    auto_uploader.delete_video_assets(out_video)

    log_event(f"SUCCESS! Published Short: {video_url}")
    log_event("=== MACROPULSE AUTOPILOT RUN FINISHED ===")


if __name__ == "__main__":
    main()
