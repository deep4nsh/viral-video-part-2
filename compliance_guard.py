#!/usr/bin/env python3
"""
Strict Legal & Compliance Guard for MacroPulse
- Ensures 100% informational / educational framing (no stock tips, no buy/sell advice).
- Enforces permanent corner disclaimer text and full description/comment disclaimers.
- Blocks or rejects any scraped news or script containing advisory/promissory language.
"""

import re
from typing import Tuple, List, Dict, Any

CORNER_DISCLAIMER_LINE1 = "INFO ONLY • NOT FINANCIAL ADVICE"
CORNER_DISCLAIMER_LINE2 = "EDUCATIONAL • NOT SEBI REGISTERED"

FULL_LEGAL_DISCLAIMER = (
    "\n\n⚠️ DISCLAIMER: This video is strictly for informational and educational purposes only. "
    "MacroPulse is not a SEBI-registered investment advisor, broker, or financial planner. "
    "Nothing in this video constitutes financial, investment, trading, tax, or legal advice, "
    "nor a recommendation to buy, sell, or hold any security, commodity, index, or cryptocurrency. "
    "Always conduct your own research and consult a qualified, registered financial professional."
)

PINNED_COMMENT_DISCLAIMER = (
    "📊 Strictly informational & educational — NOT financial advice or a buy/sell recommendation. "
    "Which market, commodity, or macro event should MacroPulse break down next? 👇"
)

# Patterns that indicate financial advice, stock tips, or guaranteed-return claims.
FORBIDDEN_ADVISORY_PATTERNS = [
    r"\b(you should|must|need to|better)\s+(buy|sell|invest|short|long|hold|accumulate|exit)\b",
    r"\b(buy|sell)\s+(now|today|immediately|this stock|these shares)\b",
    r"\b(strong buy|strong sell|hot tip|stock tip|sure\s*shot|multibagger|jackpot)\b",
    r"\b(guaranteed|100%\s*profit|risk[\s-]*free\s*return|double your money|get rich)\b",
    r"\b(target\s*price|price\s*target|stop\s*loss\s*at|entry\s*at)\b",
    r"\b(best\s+stock\s+to\s+buy|top\s+crypto\s+to\s+buy)\b",
]

_COMPILED_FORBIDDEN = [re.compile(p, re.IGNORECASE) for p in FORBIDDEN_ADVISORY_PATTERNS]


def check_text_compliance(text: str) -> List[str]:
    """Returns a list of matched forbidden advisory pattern descriptions, empty if clean."""
    if not text:
        return []
    violations = []
    for pat in _COMPILED_FORBIDDEN:
        m = pat.search(text)
        if m:
            violations.append(f"Matched advisory phrase: '{m.group(0)}'")
    return violations


def validate_topic_compliance(topic: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validates an entire topic dict (title, hook, script, description) for strict compliance."""
    violations: List[str] = []

    for field in ("title", "hook", "description"):
        val = topic.get(field, "")
        for v in check_text_compliance(str(val)):
            violations.append(f"[{field}] {v}")

    for idx, seg in enumerate(topic.get("script", [])):
        seg_text = seg[0] if isinstance(seg, (list, tuple)) and seg else str(seg)
        for v in check_text_compliance(seg_text):
            violations.append(f"[script:{idx}] {v}")

    return (len(violations) == 0), violations


def enforce_description_disclaimer(description: str) -> str:
    """Guarantees the full legal disclaimer is present in the video description."""
    base = (description or "").strip()
    if "NOT FINANCIAL ADVICE" in base.upper() and "SEBI" in base.upper():
        return base
    return f"{base}{FULL_LEGAL_DISCLAIMER}".strip()
