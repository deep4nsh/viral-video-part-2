#!/usr/bin/env python3
"""
Dark-Mode Vertical Financial Chart Generator (1080x1920)
- Pulls live OHLCV data via yfinance
- Renders TradingView/Bloomberg-inspired dark-mode candlestick + volume + EMA charts
- Generates two distinct views: chart_main (30D overview) and chart_zoom (14D + RSI)
"""

from pathlib import Path
from typing import Dict, Any, Optional
import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


def _render_candlestick_chart(
    hist,
    ticker_name: str,
    ticker_sym: str,
    out_path: Path,
    subtitle: str,
    show_rsi: bool = False,
):
    bg_color = "#0A0F1A"
    panel_color = "#101828"
    grid_color = "#1D2939"
    up_color = "#00E676"
    down_color = "#FF4D4F"
    accent_gold = "#FFE600"

    fig = plt.figure(figsize=(10.8, 19.2), dpi=100, facecolor=bg_color)
    if show_rsi:
        gs = fig.add_gridspec(3, 1, height_ratios=[3.2, 1.0, 1.2], hspace=0.14, left=0.08, right=0.94, top=0.80, bottom=0.16)
        ax_price = fig.add_subplot(gs[0])
        ax_vol = fig.add_subplot(gs[1], sharex=ax_price)
        ax_rsi = fig.add_subplot(gs[2], sharex=ax_price)
    else:
        gs = fig.add_gridspec(2, 1, height_ratios=[3.6, 1.1], hspace=0.12, left=0.08, right=0.94, top=0.80, bottom=0.18)
        ax_price = fig.add_subplot(gs[0])
        ax_vol = fig.add_subplot(gs[1], sharex=ax_price)
        ax_rsi = None

    for ax in [a for a in (ax_price, ax_vol, ax_rsi) if a is not None]:
        ax.set_facecolor(panel_color)
        ax.grid(True, color=grid_color, linestyle="--", linewidth=0.8, alpha=0.7)
        ax.tick_params(colors="#98A2B3", labelsize=16)
        for spine in ax.spines.values():
            spine.set_color("#29384D")

    closes = hist["Close"].values
    opens = hist["Open"].values
    highs = hist["High"].values
    lows = hist["Low"].values
    vols = hist["Volume"].values if "Volume" in hist else np.zeros_like(closes)
    x = np.arange(len(closes))

    # Plot candlesticks
    width = 0.58
    for i in range(len(closes)):
        c = up_color if closes[i] >= opens[i] else down_color
        ax_price.plot([x[i], x[i]], [lows[i], highs[i]], color=c, linewidth=2.2, zorder=2)
        body_low = min(opens[i], closes[i])
        body_h = max(abs(closes[i] - opens[i]), (highs[i] - lows[i]) * 0.02 + 1e-6)
        rect = Rectangle((x[i] - width / 2, body_low), width, body_h, facecolor=c, edgecolor=c, zorder=3)
        ax_price.add_patch(rect)

        # Volume bar
        ax_vol.bar(x[i], vols[i], width=width, color=c, alpha=0.55)

    # 7-period EMA overlay
    if len(closes) >= 5:
        alpha = 2 / (min(7, len(closes)) + 1)
        ema = [closes[0]]
        for val in closes[1:]:
            ema.append(alpha * val + (1 - alpha) * ema[-1])
        ax_price.plot(x, ema, color=accent_gold, linewidth=2.8, alpha=0.9, label="7D EMA", zorder=4)
        ax_price.legend(loc="upper left", facecolor="#101828", edgecolor="#29384D", labelcolor="white", fontsize=16)

    ax_price.set_xlim(-0.8, len(closes) - 0.2)
    plt.setp(ax_price.get_xticklabels(), visible=False)
    ax_vol.set_ylabel("VOL", color="#98A2B3", fontsize=16, fontweight="bold")

    # Optional RSI(14) panel
    if ax_rsi is not None and len(closes) >= 6:
        plt.setp(ax_vol.get_xticklabels(), visible=False)
        deltas = np.diff(closes, prepend=closes[0])
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)
        period = min(14, max(3, len(closes) // 2))
        avg_gain = np.convolve(gains, np.ones(period) / period, mode="same")
        avg_loss = np.convolve(losses, np.ones(period) / period, mode="same") + 1e-9
        rs = avg_gain / avg_loss
        rsi = 100.0 - (100.0 / (1.0 + rs))
        ax_rsi.plot(x, rsi, color="#38BDF8", linewidth=2.6)
        ax_rsi.axhline(70, color=down_color, linestyle=":", linewidth=1.6, alpha=0.8)
        ax_rsi.axhline(30, color=up_color, linestyle=":", linewidth=1.6, alpha=0.8)
        ax_rsi.set_ylim(10, 90)
        ax_rsi.set_ylabel("RSI", color="#98A2B3", fontsize=16, fontweight="bold")

    # Date labels on bottom axis
    bottom_ax = ax_rsi if ax_rsi is not None else ax_vol
    step = max(1, len(closes) // 5)
    tick_idx = list(range(0, len(closes), step))
    tick_lbls = [hist.index[i].strftime("%b %d") for i in tick_idx]
    bottom_ax.set_xticks(tick_idx)
    bottom_ax.set_xticklabels(tick_lbls, color="#98A2B3", fontsize=15)

    # Header text
    latest = float(closes[-1])
    prev = float(closes[-2]) if len(closes) >= 2 else latest
    pct = ((latest - prev) / prev) * 100.0 if prev else 0.0
    sign = "+" if pct >= 0 else ""
    badge_color = up_color if pct >= 0 else down_color

    fig.text(0.08, 0.905, f"{ticker_name.upper()}  ({ticker_sym})", color="white", fontsize=34, fontweight="bold")
    fig.text(0.08, 0.862, f"{latest:,.2f}   {sign}{pct:.2f}%", color=badge_color, fontsize=42, fontweight="bold")
    fig.text(0.08, 0.830, subtitle, color="#98A2B3", fontsize=22, fontweight="bold")

    fig.savefig(str(out_path), facecolor=bg_color, dpi=100)
    plt.close(fig)


def generate_charts_for_topic(topic: Dict[str, Any], temp_dir: Path) -> Dict[str, Path]:
    """Generates chart_main and chart_zoom images for the topic's ticker."""
    temp_dir.mkdir(parents=True, exist_ok=True)
    ticker = topic.get("ticker", "^GSPC")
    ticker_name = topic.get("ticker_name", ticker)
    tid = topic.get("id", "chart")

    out_paths: Dict[str, Path] = {}
    try:
        import yfinance as yf
        hist = yf.Ticker(ticker).history(period="1mo", interval="1d")
        if hist is not None and not hist.empty and len(hist) >= 5:
            p_main = temp_dir / f"{tid}_chart_main.jpg"
            _render_candlestick_chart(
                hist,
                ticker_name,
                ticker,
                p_main,
                subtitle="30-DAY DAILY PRICE ACTION & 7D EMA",
                show_rsi=False,
            )
            out_paths["chart_main"] = p_main

            p_zoom = temp_dir / f"{tid}_chart_zoom.jpg"
            _render_candlestick_chart(
                hist.tail(14),
                ticker_name,
                ticker,
                p_zoom,
                subtitle="14-DAY MOMENTUM & RSI(14) STRUCTURE",
                show_rsi=True,
            )
            out_paths["chart_zoom"] = p_zoom
    except Exception as e:
        print(f"[chart_generator] Could not generate live chart for {ticker}: {e}")

    return out_paths
