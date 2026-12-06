#!/usr/bin/env python3
"""
Real-Time Google News RSS Scraper & Market Data Script Generator for MacroPulse
- 100% free, zero AI API keys required.
- Scrapes Google News RSS across India & Global Finance, Geopolitics, Commodities, Big Tech, and Crypto.
- Enriches stories with live yfinance market data (price, 1D %, 5D %, 30D range).
- Generates compliant, informational-only 30-38s YouTube Shorts scripts.
"""

import re
import json
import html
import hashlib
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

import compliance_guard

BASE_DIR = Path(__file__).resolve().parent
EVERGREEN_FILE = BASE_DIR / "evergreen_topics.json"

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

# Curated Google News RSS query buckets (India + Global)
NEWS_BUCKETS = [
    {
        "category": "india_markets",
        "label": "INDIA MARKETS",
        "query": '("Nifty 50" OR "Sensex" OR "RBI" OR "Indian rupee") market',
        "gl": "IN",
        "ceid": "IN:en",
        "default_ticker": "^NSEI",
        "default_ticker_name": "Nifty 50",
        "visual_queries": ["Mumbai financial district skyline", "Reserve Bank of India Mumbai", "Bombay Stock Exchange building"],
    },
    {
        "category": "geopolitics",
        "label": "GEOPOLITICS",
        "query": '(tariffs OR sanctions OR "Federal Reserve" OR "central bank" OR "oil supply") economy',
        "gl": "US",
        "ceid": "US:en",
        "default_ticker": "^GSPC",
        "default_ticker_name": "S&P 500",
        "visual_queries": ["Federal Reserve building Washington", "Container ship cargo port", "United Nations General Assembly hall"],
    },
    {
        "category": "commodities",
        "label": "COMMODITIES",
        "query": '("gold price" OR "crude oil" OR "silver price" OR "OPEC") market',
        "gl": "US",
        "ceid": "US:en",
        "default_ticker": "GC=F",
        "default_ticker_name": "Gold Futures",
        "visual_queries": ["Gold bullion bars vault", "Offshore oil rig ocean", "Oil refinery industrial"],
    },
    {
        "category": "big_companies",
        "label": "GLOBAL TECH & CORP",
        "query": '(Nvidia OR Apple OR Tesla OR Reliance OR Tata) (earnings OR revenue OR shares OR market)',
        "gl": "US",
        "ceid": "US:en",
        "default_ticker": "NVDA",
        "default_ticker_name": "Nvidia",
        "visual_queries": ["Semiconductor silicon wafer", "Wall Street New York Stock Exchange", "Modern corporate skyscraper"],
    },
    {
        "category": "crypto",
        "label": "CRYPTO & DIGITAL ASSETS",
        "query": '(Bitcoin OR Ethereum OR "crypto market") (ETF OR price OR macro)',
        "gl": "US",
        "ceid": "US:en",
        "default_ticker": "BTC-USD",
        "default_ticker_name": "Bitcoin",
        "visual_queries": ["Bitcoin cryptocurrency hardware", "Server room data center", "Digital financial chart screen"],
    },
]

# Keyword -> yfinance ticker mapping for smart chart matching
TICKER_KEYWORDS: List[Tuple[str, str, str]] = [
    ("nifty", "^NSEI", "Nifty 50"),
    ("sensex", "^BSESN", "Sensex"),
    ("rupee", "INR=X", "USD/INR"),
    ("rbi", "^NSEI", "Nifty 50"),
    ("reliance", "RELIANCE.NS", "Reliance Industries"),
    ("tata", "TCS.NS", "TCS"),
    ("hdfc", "HDFCBANK.NS", "HDFC Bank"),
    ("nvidia", "NVDA", "Nvidia"),
    ("apple", "AAPL", "Apple"),
    ("tesla", "TSLA", "Tesla"),
    ("microsoft", "MSFT", "Microsoft"),
    ("bitcoin", "BTC-USD", "Bitcoin"),
    ("btc", "BTC-USD", "Bitcoin"),
    ("ethereum", "ETH-USD", "Ethereum"),
    ("gold", "GC=F", "Gold"),
    ("silver", "SI=F", "Silver"),
    ("crude", "CL=F", "Crude Oil"),
    ("oil", "CL=F", "Crude Oil"),
    ("opec", "CL=F", "Crude Oil"),
    ("nasdaq", "^IXIC", "Nasdaq"),
    ("s&p", "^GSPC", "S&P 500"),
    ("fed", "^GSPC", "S&P 500"),
]


def _clean_headline(raw_title: str) -> Tuple[str, str]:
    """Splits Google News 'Headline - Source' into (headline, source)."""
    title = html.unescape(raw_title or "").strip()
    if " - " in title:
        parts = title.rsplit(" - ", 1)
        return parts[0].strip(), parts[1].strip()
    return title, "Global Wire"


def fetch_google_news_rss(query: str, gl: str = "US", ceid: str = "US:en", limit: int = 8) -> List[Dict[str, str]]:
    """Scrapes Google News RSS feed for a given query."""
    url = (
        f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}"
        f"&hl=en-{gl}&gl={gl}&ceid={ceid}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    items: List[Dict[str, str]] = []
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        for item in root.findall(".//item")[:limit]:
            raw_title = item.findtext("title") or ""
            link = item.findtext("link") or ""
            pub_date = item.findtext("pubDate") or ""
            headline, source = _clean_headline(raw_title)
            if not headline or len(headline) < 20:
                continue
            # Filter out any headline containing advisory/tip language
            if compliance_guard.check_text_compliance(headline):
                continue
            items.append({
                "headline": headline,
                "source": source,
                "link": link,
                "pub_date": pub_date,
            })
    except Exception as e:
        print(f"[news_fetcher] RSS fetch failed for '{query}': {e}")
    return items


def resolve_ticker(text: str, default_ticker: str, default_name: str) -> Tuple[str, str]:
    lower = text.lower()
    for kw, sym, name in TICKER_KEYWORDS:
        if kw in lower:
            return sym, name
    return default_ticker, default_name


def fetch_market_snapshot(ticker: str) -> Optional[Dict[str, Any]]:
    """Fetches live price and % moves using yfinance."""
    try:
        import yfinance as yf
        hist = yf.Ticker(ticker).history(period="1mo", interval="1d")
        if hist is None or hist.empty or len(hist) < 2:
            return None
        latest_close = float(hist["Close"].iloc[-1])
        prev_close = float(hist["Close"].iloc[-2])
        pct_1d = ((latest_close - prev_close) / prev_close) * 100.0 if prev_close else 0.0

        idx_5d = max(0, len(hist) - 6)
        close_5d = float(hist["Close"].iloc[idx_5d])
        pct_5d = ((latest_close - close_5d) / close_5d) * 100.0 if close_5d else 0.0

        high_30d = float(hist["High"].max())
        low_30d = float(hist["Low"].min())

        return {
            "ticker": ticker,
            "price": latest_close,
            "pct_1d": pct_1d,
            "pct_5d": pct_5d,
            "high_30d": high_30d,
            "low_30d": low_30d,
            "direction": "up" if pct_1d >= 0 else "down",
        }
    except Exception as e:
        print(f"[news_fetcher] yfinance failed for {ticker}: {e}")
        return None


def _extract_keywords(text: str) -> List[str]:
    words = re.findall(r"[A-Za-z0-9%.-]+", text.upper())
    stop = {"THE", "AND", "FOR", "WITH", "THAT", "THIS", "FROM", "INTO", "OVER", "WHAT", "WHY", "HOW", "ARE", "WAS"}
    kws = [w for w in words if len(w) >= 4 and w not in stop]
    return list(dict.fromkeys(kws))[:12]


def _build_news_topic(item: Dict[str, str], bucket: Dict[str, Any]) -> Dict[str, Any]:
    headline = item["headline"]
    source = item["source"]
    ticker, ticker_name = resolve_ticker(headline, bucket["default_ticker"], bucket["default_ticker_name"])
    snap = fetch_market_snapshot(ticker)

    story_hash = hashlib.md5(headline.lower().encode("utf-8")).hexdigest()[:10]
    date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
    topic_id = f"{bucket['category']}_{date_tag}_{story_hash}"

    if snap:
        sign = "+" if snap["pct_1d"] >= 0 else ""
        move_word = "climbed" if snap["pct_1d"] >= 0 else "pulled back"
        price_str = f"{snap['price']:,.2f}"
        pct_str = f"{sign}{snap['pct_1d']:.2f}%"
        pct5_sign = "+" if snap["pct_5d"] >= 0 else ""
        pct5_str = f"{pct5_sign}{snap['pct_5d']:.2f}%"
        ticker_badge = f"{ticker_name} ({pct_str})"
        data_line = f"{ticker_name} recently {move_word} {pct_str} to {price_str}, putting its 5-day move at {pct5_str}."
        range_line = f"Over the past 30 days, it has traded between {snap['low_30d']:,.2f} and {snap['high_30d']:,.2f}."
    else:
        ticker_badge = bucket["label"]
        data_line = f"Market participants across India and global desks are tracking this closely."
        range_line = "Liquidity, bond yields, and cross-border capital flows often react first to headlines like this."

    # Clean, punchy 7-segment informational script (~30-36s)
    short_title = headline if len(headline) <= 78 else headline[:75].rstrip() + "..."
    script = [
        [f"Market alert: {headline}.", 5.2, "hook", "fast_push"],
        [f"According to {source}, this development is drawing attention across {bucket['label'].lower()}.", 4.6, "chart_main", "push_in"],
        [data_line, 4.8, "scene_1", "pan_right"],
        [range_line, 4.6, "chart_zoom", "zoom_out"],
        ["When macro headlines hit, institutional desks watch currency, bond yields, and commodity spillover.", 5.2, "scene_2", "pan_left"],
        ["Understanding the data behind the headline helps separate market noise from real structural shifts.", 5.0, "scene_3", "punch_zoom"],
        ["This is strictly informational, not financial advice. Subscribe to MacroPulse for daily market briefings.", 4.6, "outro", "bounce_in"],
    ]

    v_queries = bucket["visual_queries"]
    topic = {
        "id": topic_id,
        "story_hash": story_hash,
        "category": bucket["category"],
        "badge": ticker_badge,
        "ticker": ticker,
        "ticker_name": ticker_name,
        "title": f"{short_title} 📊 #shorts",
        "hook": headline,
        "source": source,
        "source_url": item.get("link", ""),
        "script": script,
        "scene_queries": {
            "hook": v_queries[0],
            "scene_1": v_queries[1] if len(v_queries) > 1 else v_queries[0],
            "scene_2": v_queries[2] if len(v_queries) > 2 else v_queries[0],
            "scene_3": f"{ticker_name} finance market",
            "outro": "outro_macropulse",
        },
        "keywords": _extract_keywords(f"{headline} {ticker_name} MACROPULSE DATA"),
        "market_summary": data_line,
        "range_summary": range_line,
        "tags": list(dict.fromkeys([
            "#shorts", "#macropulse", "#finance", "#geopolitics", "#markets",
            "#stockmarket", "#india", "#nifty50", "#sensex", "#crypto",
            "#commodities", "#investingeducation", "#marketnews", "#tradingconcepts",
            f"#{ticker_name.lower().replace(' ', '').replace('/', '')}",
            f"#{bucket['category'].replace('_', '')}",
        ])),
    }
    return topic


# Weekday-wise primary category mapping (0=Monday .. 6=Sunday)
WEEKDAY_CATEGORY_MAP = {
    0: "india_markets",   # Monday: Week-ahead macro & India/Global policy triggers
    1: "big_companies",   # Tuesday: Big companies & corporate moves
    2: "commodities",     # Wednesday: Commodities & geopolitics
    3: "geopolitics",     # Thursday: Global indexes, central banks & geopolitics
    4: "india_markets",   # Friday: Weekly market recap & spillover
    5: "crypto",          # Saturday: Crypto & 24/7 digital assets
    6: "evergreen",       # Sunday: Educational chart & trading mechanics
}


def get_next_topic(registry: Dict[str, Any], category_override: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Finds the next fresh, compliant topic following the weekday-wise schedule:
    - Mon/Fri: India & Global Macro | Tue: Big Companies | Wed: Commodities
    - Thu: Geopolitics & Indexes | Sat: Crypto | Sun: Educational Chart Mechanics
    Falls back to other buckets or evergreen_topics.json if needed.
    """
    used_hashes = {
        v.get("story_hash") for v in registry.values() if isinstance(v, dict) and v.get("story_hash")
    }

    weekday = datetime.now(timezone.utc).weekday()
    target_cat = (category_override or "").strip().lower()
    if not target_cat or target_cat == "auto":
        target_cat = WEEKDAY_CATEGORY_MAP.get(weekday, "india_markets")

    # Sunday (or explicit evergreen): prioritize educational chart/trading mechanics first
    if target_cat == "evergreen" and EVERGREEN_FILE.exists():
        evergreen = json.loads(EVERGREEN_FILE.read_text(encoding="utf-8"))
        for t in evergreen:
            video_name = f"{t['id']}_shorts_multiscene.mp4"
            if video_name not in registry and t.get("id") not in used_hashes:
                ok, _ = compliance_guard.validate_topic_compliance(t)
                if ok:
                    return t

    # Order buckets with today's weekday category first
    bucket_by_cat = {b["category"]: b for b in NEWS_BUCKETS}
    ordered_buckets = []
    if target_cat in bucket_by_cat:
        ordered_buckets.append(bucket_by_cat[target_cat])
    for b in NEWS_BUCKETS:
        if b["category"] != target_cat:
            ordered_buckets.append(b)

    for bucket in ordered_buckets:
        items = fetch_google_news_rss(bucket["query"], gl=bucket["gl"], ceid=bucket["ceid"], limit=8)
        for item in items:
            story_hash = hashlib.md5(item["headline"].lower().encode("utf-8")).hexdigest()[:10]
            if story_hash in used_hashes:
                continue
            topic = _build_news_topic(item, bucket)
            ok, violations = compliance_guard.validate_topic_compliance(topic)
            if ok:
                return topic
            else:
                print(f"[news_fetcher] Rejected story due to compliance guard: {violations}")

    # Fallback: Evergreen educational market/trading-mechanics topics
    if EVERGREEN_FILE.exists():
        evergreen = json.loads(EVERGREEN_FILE.read_text(encoding="utf-8"))
        for t in evergreen:
            video_name = f"{t['id']}_shorts_multiscene.mp4"
            if video_name not in registry and t.get("id") not in used_hashes:
                ok, violations = compliance_guard.validate_topic_compliance(t)
                if ok:
                    return t
    return None


if __name__ == "__main__":
    t = get_next_topic({})
    if t:
        print("Selected:", t["id"], "|", t["title"], "| Ticker:", t.get("ticker"))
    else:
        print("No topic found.")
