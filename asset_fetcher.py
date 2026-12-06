#!/usr/bin/env python3
"""
Smart Dynamic Asset Fetcher for MacroPulse YouTube Shorts
- Generates live dark-mode market charts via chart_generator.py
- Fetches high-res topic-specific imagery via Wikipedia, Wikimedia Commons, and Openverse
- Cleans temporary scene assets after upload verification
"""

import io
import re
import json
import time
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path
from PIL import Image

import brand_assets
import chart_generator

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
TEMP_SCENES_DIR = ASSETS_DIR / "temp_scenes"
TEMP_SCENES_DIR.mkdir(parents=True, exist_ok=True)

API_USER_AGENT = "MacroPulseFinanceBot/1.0 (https://github.com/macropulse; contact@macropulse.local)"


def clean_query(q: str) -> str:
    return re.sub(r"[^\w\s-]", "", q).strip()


def download_image_pil(img_url: str, timeout: int = 15, retries: int = 2) -> Image.Image:
    headers = {"User-Agent": API_USER_AGENT, "Accept": "image/*,*/*;q=0.8"}
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(img_url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                im = Image.open(io.BytesIO(data))
                return im.convert("RGB")
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 503) and attempt < retries:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise
    raise last_err


def search_wikipedia_page_image(query: str, exclude_urls=None):
    exclude_urls = exclude_urls or set()
    try:
        s_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote(query)}&format=json"
        req = urllib.request.Request(s_url, headers={"User-Agent": API_USER_AGENT})
        titles_to_try = []
        with urllib.request.urlopen(req, timeout=8) as r:
            s_data = json.loads(r.read().decode("utf-8"))
            for res in s_data.get("query", {}).get("search", [])[:5]:
                titles_to_try.append(res["title"])
        if not titles_to_try:
            titles_to_try = [query]

        for title in titles_to_try:
            p_url = f"https://en.wikipedia.org/w/api.php?action=query&titles={urllib.parse.quote(title)}&prop=pageimages&pithumbsize=1920&format=json"
            req_p = urllib.request.Request(p_url, headers={"User-Agent": API_USER_AGENT})
            with urllib.request.urlopen(req_p, timeout=8) as r_p:
                p_data = json.loads(r_p.read().decode("utf-8"))
                for page in p_data.get("query", {}).get("pages", {}).values():
                    src = page.get("thumbnail", {}).get("source")
                    if src and src not in exclude_urls:
                        return src, f"Wikipedia ({title})"
    except Exception:
        pass
    return None, None


def search_commons_image(query: str, exclude_urls=None):
    exclude_urls = exclude_urls or set()
    try:
        c_url = f"https://commons.wikimedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote(query)}&srnamespace=6&srlimit=10&format=json"
        req_c = urllib.request.Request(c_url, headers={"User-Agent": API_USER_AGENT})
        with urllib.request.urlopen(req_c, timeout=8) as r_c:
            c_data = json.loads(r_c.read().decode("utf-8"))
            results = c_data.get("query", {}).get("search", [])

        for res in results[:8]:
            t = res["title"]
            if any(ext in t.lower() for ext in [".pdf", ".ogg", ".oga", ".mp3", ".wav", ".webm", ".djvu", ".svg"]):
                continue
            info_url = f"https://commons.wikimedia.org/w/api.php?action=query&titles={urllib.parse.quote(t)}&prop=imageinfo&iiprop=url|size&iiurlwidth=1920&format=json"
            req_info = urllib.request.Request(info_url, headers={"User-Agent": API_USER_AGENT})
            with urllib.request.urlopen(req_info, timeout=8) as r_info:
                d_info = json.loads(r_info.read().decode("utf-8"))
                for p in d_info.get("query", {}).get("pages", {}).values():
                    imginfo = p.get("imageinfo", [{}])[0]
                    u = imginfo.get("thumburl") or imginfo.get("url")
                    if u and u not in exclude_urls:
                        return u, f"Commons ({t})"
    except Exception:
        pass
    return None, None


def search_openverse_image(query: str, exclude_urls=None):
    exclude_urls = exclude_urls or set()
    try:
        ov_url = f"https://api.openverse.org/v1/images/?q={urllib.parse.quote(query)}&page_size=8&mature=false"
        req = urllib.request.Request(ov_url, headers={"User-Agent": API_USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
        for item in data.get("results", []):
            u = item.get("url")
            w = item.get("width") or 0
            if u and u not in exclude_urls and w >= 600:
                if not any(u.lower().endswith(ext) for ext in (".svg", ".gif", ".webp")):
                    return u, f"Openverse ({item.get('source', 'cc')})"
    except Exception:
        pass
    return None, None


def fetch_single_scene_image(query: str, out_path: Path, exclude_urls=None) -> str | None:
    clean_q = clean_query(query)
    exclude_urls = exclude_urls if exclude_urls is not None else set()

    img_url, src = search_wikipedia_page_image(clean_q, exclude_urls)
    if not img_url:
        img_url, src = search_commons_image(clean_q, exclude_urls)
    if not img_url:
        img_url, src = search_openverse_image(clean_q, exclude_urls)

    if not img_url and len(clean_q.split()) > 2:
        short_q = " ".join(clean_q.split()[:2])
        img_url, src = search_wikipedia_page_image(short_q, exclude_urls)
        if not img_url:
            img_url, src = search_commons_image(short_q, exclude_urls)

    if not img_url:
        return None

    try:
        im = download_image_pil(img_url)
        im.save(out_path, "JPEG", quality=92)
        print(f"  [AssetFetcher] Downloaded '{query}' from {src}")
        return img_url
    except Exception as e:
        print(f"  [AssetFetcher] Failed to save {img_url}: {e}")
        return None


def wipe_temp_scene_assets():
    if TEMP_SCENES_DIR.exists():
        for f in TEMP_SCENES_DIR.iterdir():
            if f.is_file():
                try:
                    f.unlink()
                except Exception:
                    pass


def fetch_scene_assets(topic: dict) -> dict:
    """
    Stages all visual assets for a MacroPulse topic:
    - Live dark-mode charts (chart_main, chart_zoom)
    - Topic-specific news/macro photography
    - Branded avatar_face and outro_macropulse
    """
    brand_assets.ensure_brand_assets()
    TEMP_SCENES_DIR.mkdir(parents=True, exist_ok=True)

    tid = topic["id"]
    queries = topic.get("scene_queries", {})
    default_bg = ASSETS_DIR / "default_bg.jpg"

    staged = {
        "avatar_face": ASSETS_DIR / "avatar_face.jpg",
        "outro": ASSETS_DIR / "outro_macropulse.jpg",
    }

    # 1. Generate live financial charts
    charts = chart_generator.generate_charts_for_topic(topic, TEMP_SCENES_DIR)
    staged.update(charts)

    # 2. Fetch web imagery for photographic scenes
    used_urls = set()
    for scene_key, query in queries.items():
        if scene_key == "outro" or query == "outro_macropulse":
            staged[scene_key] = ASSETS_DIR / "outro_macropulse.jpg"
            continue

        out_path = TEMP_SCENES_DIR / f"{tid}_{scene_key}.jpg"
        fetched = fetch_single_scene_image(query, out_path, exclude_urls=used_urls)
        if fetched:
            used_urls.add(fetched)
            staged[scene_key] = out_path
        else:
            # Fall back to generated chart or dark grid background
            staged[scene_key] = charts.get("chart_main", default_bg)

    if "chart_main" not in staged:
        staged["chart_main"] = staged.get("hook", default_bg)
    if "chart_zoom" not in staged:
        staged["chart_zoom"] = staged.get("scene_1", staged["chart_main"])

    return staged
