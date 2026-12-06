#!/usr/bin/env python3
"""
Automated YouTube Uploader for MacroPulse (/final directory)
- Enforces full legal/educational disclaimer in every video description
- Uploads via YouTube Data API v3 (Education category 27)
- Tracks uploaded videos in final/uploaded_registry.json
"""

import sys
import json
import time
import argparse
from pathlib import Path
from datetime import datetime, timezone

import compliance_guard

BASE_DIR = Path(__file__).resolve().parent
FINAL_DIR = BASE_DIR / "final"
REGISTRY_FILE = FINAL_DIR / "uploaded_registry.json"
CLIENT_SECRETS_FILE = BASE_DIR / "client_secret.json"
if not CLIENT_SECRETS_FILE.exists():
    alt = BASE_DIR / "client_secrets.json"
    if alt.exists():
        CLIENT_SECRETS_FILE = alt

TOKEN_FILE = BASE_DIR / "token.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def load_registry():
    if REGISTRY_FILE.exists():
        try:
            return json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_registry(registry):
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    REGISTRY_FILE.write_text(json.dumps(registry, indent=2), encoding="utf-8")


def get_authenticated_service():
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            print("Refreshing expired OAuth token...")
            creds.refresh(Request())
        else:
            if not CLIENT_SECRETS_FILE.exists():
                print("\n" + "=" * 70)
                print("MISSING: client_secret.json for MacroPulse YouTube channel")
                print(f"Place your OAuth Desktop App JSON at: {CLIENT_SECRETS_FILE}")
                print("=" * 70 + "\n")
                sys.exit(1)

            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRETS_FILE), SCOPES)
            creds = flow.run_local_server(port=0)

        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        print("Authentication token saved to token.json.")

    return build("youtube", "v3", credentials=creds)


def find_metadata_for_video(video_path: Path):
    stem = video_path.stem
    candidates = [
        video_path.with_name(f"{stem}_metadata.json"),
        video_path.with_suffix(".json"),
    ]
    for c in candidates:
        if c.exists():
            try:
                return json.loads(c.read_text(encoding="utf-8"))
            except Exception:
                pass

    clean_title = stem.replace("_", " ").title()
    return {
        "title": f"{clean_title} 📊 #shorts",
        "description": compliance_guard.enforce_description_disclaimer(
            "MacroPulse daily financial & geopolitical market briefing."
        ),
        "tags": ["shorts", "finance", "geopolitics", "markets", "india", "macropulse"],
        "privacy": "public",
    }


def delete_video_assets(video_path: Path):
    stem = video_path.stem
    if video_path.exists():
        video_path.unlink()
    thumb_prefix = stem.replace("_shorts_multiscene", "")
    for mf in [
        video_path.with_name(f"{stem}_metadata.json"),
        video_path.with_name(f"{thumb_prefix}_metadata.json"),
        video_path.with_name(f"{thumb_prefix}_thumbnail.jpg"),
        video_path.with_suffix(".json"),
    ]:
        if mf.exists():
            mf.unlink()

    output_dir = BASE_DIR / "output"
    if output_dir.exists():
        prefix = stem.replace("_shorts_multiscene", "").replace("_shorts", "")
        for f in output_dir.iterdir():
            if f.is_file() and prefix.lower() in f.name.lower():
                f.unlink()

    try:
        import asset_fetcher
        asset_fetcher.wipe_temp_scene_assets()
    except Exception as e:
        print(f"Notice: could not auto-wipe temp scenes: {e}")


def upload_video(youtube, video_path: Path, metadata: dict):
    from googleapiclient.http import MediaFileUpload

    title = metadata.get("title", f"{video_path.stem} #shorts")
    if "#shorts" not in title.lower():
        title = f"{title} #shorts"

    description = compliance_guard.enforce_description_disclaimer(
        metadata.get("description", "MacroPulse market & geopolitical briefing.\n#shorts")
    )
    tags = metadata.get("tags", ["#shorts", "finance", "macropulse"])
    clean_tags = [t.lstrip("#") for t in tags]
    privacy_status = metadata.get("privacy", "public")

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": clean_tags[:50],
            "categoryId": "27",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
            "embeddable": True,
        },
    }

    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        chunksize=1024 * 1024 * 4,
        resumable=True,
    )

    print(f"\nUploading to YouTube: {title}")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  Uploading: {int(status.progress() * 100)}% complete...", end="\r", flush=True)

    video_id = response.get("id")
    video_url = f"https://youtube.com/shorts/{video_id}"
    print(f"\nSUCCESS! Uploaded to YouTube: {video_url}")

    thumb_path = metadata.get("thumbnail_file")
    if thumb_path and Path(thumb_path).exists():
        try:
            thumb_media = MediaFileUpload(str(thumb_path), mimetype="image/jpeg")
            youtube.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
            print(f"Custom thumbnail set: {Path(thumb_path).name}")
        except Exception as e:
            print(f"Notice: could not set custom thumbnail via API ({e})")

    return video_id, video_url


def process_unuploaded_videos():
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    registry = load_registry()
    all_videos = sorted(list(FINAL_DIR.glob("*.mp4")))
    pending = [v for v in all_videos if v.name not in registry]
    if not pending:
        print("No pending .mp4 videos in /final.")
        return 0

    youtube = get_authenticated_service()
    for v in pending:
        metadata = find_metadata_for_video(v)
        video_id, video_url = upload_video(youtube, v, metadata)
        registry[v.name] = {
            "youtube_id": video_id,
            "url": video_url,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "title": metadata.get("title", v.stem),
        }
        save_registry(registry)
        delete_video_assets(v)
    return len(pending)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    if args.watch:
        while True:
            try:
                process_unuploaded_videos()
            except Exception as e:
                print(f"Watcher error: {e}")
            time.sleep(300)
    else:
        process_unuploaded_videos()
