"""A/B test of the art style: "remaster" (detailed polygons) against "classic" (late-90s low-poly).

Each new Short gets one style, stored in its meta.json as "art_style". The
analytics loop (learn.py) then compares the two on views, engagement, watch %
and the 3-second hold, and the dashboard shows the result.

Modes (dashboard, saved in DATA_DIR/abtest.json; default from env AB_STYLE_MODE):
- "auto"     : 50/50 until both styles have AB_MIN_POSTS Shorts with numbers; after that
               the style with the higher median views gets 3 of every 4 Shorts, the other
               keeps getting 1 in 4 so the test stays honest as the channel grows.
- "ab"       : always 50/50 (the style with fewer test Shorts goes next).
- "remaster" / "classic": every Short in that style (test stops).
Old Shorts without "art_style" were made before the test and are not counted.
"""
from __future__ import annotations

import json
import os
from statistics import median
from typing import Any

from . import config

STYLES = ["remaster", "classic"]
MODES = ["auto", "ab", "remaster", "classic"]
MIN_POSTS = int(os.environ.get("AB_MIN_POSTS", "6"))
DEFAULT_MODE = os.environ.get("AB_STYLE_MODE", "auto").strip().lower()
if DEFAULT_MODE not in MODES:
    DEFAULT_MODE = "auto"


def _path():
    return config.DATA_DIR / "abtest.json"


def mode() -> str:
    try:
        value = json.loads(_path().read_text()).get("mode")
    except (OSError, ValueError, AttributeError):
        value = None
    return value if value in MODES else DEFAULT_MODE


def set_mode(value: str) -> str:
    if value not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    _path().parent.mkdir(parents=True, exist_ok=True)
    _path().write_text(json.dumps({"mode": value}))
    return value


def _tested(shorts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [m for m in shorts if m.get("art_style") in STYLES]


def _views(m: dict[str, Any]) -> float | None:
    v = (m.get("analytics") or {}).get("views")
    return v if isinstance(v, (int, float)) else None


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def results(shorts: list[dict[str, Any]]) -> dict[str, Any]:
    """Per style: Shorts made, Shorts with numbers, median views, engagement, watch % and 3 s hold."""
    tested = _tested(shorts)
    out = []
    for style in STYLES:
        made = [m for m in tested if m["art_style"] == style]
        rows = [m for m in made if _views(m) is not None]
        g: dict[str, Any] = {"style": style, "made": len(made), "posts": len(rows)}
        if rows:
            g["median_views"] = int(median(_views(m) for m in rows))
            eng = [100 * ((m["analytics"].get("likes") or 0) + 2 * (m["analytics"].get("comments") or 0)
                          + 3 * (m["analytics"].get("shares") or 0)) / max(_views(m), 1) for m in rows]
            g["engagement"] = round(median(eng), 1)
            watched = [x for m in rows if (x := _num(m["analytics"].get("avg_view_percentage")))]  # 0 = no data yet
            if watched:
                g["watched"] = round(median(watched), 1)
            hold = [x for m in rows if (x := _num(m["analytics"].get("hold_3s"))) is not None]
            if hold:
                g["hold_3s"] = round(median(hold), 1)
        out.append(g)
    by = {g["style"]: g for g in out}
    enough = all(by[s]["posts"] >= MIN_POSTS for s in STYLES)
    leader = None
    if all(by[s].get("median_views") is not None for s in STYLES):
        a, b = (by[s]["median_views"] for s in STYLES)
        if a != b:
            leader = STYLES[0] if a > b else STYLES[1]
    if not enough:
        verdict = (f"Still testing: each style needs {MIN_POSTS} Shorts with numbers "
                   "(" + ", ".join(f"{s} {by[s]['posts']}" for s in STYLES) + ").")
    elif leader:
        other = STYLES[1] if leader == STYLES[0] else STYLES[0]
        ratio = by[leader]["median_views"] / max(by[other]["median_views"], 1)
        verdict = f"{leader} leads: {ratio:.2f}x the median views of {other}."
    else:
        verdict = "Both styles do the same so far."
    return {"mode": mode(), "modes": MODES, "min_posts": MIN_POSTS, "styles": out,
            "enough": enough, "leader": leader if enough else None, "verdict": verdict}


def choose(shorts: list[dict[str, Any]]) -> str:
    """The art style for the next Short."""
    current = mode()
    if current in STYLES:
        return current
    tested = _tested(shorts)        # newest first (pipeline.list_shorts order)
    count = {s: sum(1 for m in tested if m["art_style"] == s) for s in STYLES}
    res = results(shorts) if current == "auto" else None
    if res and res["enough"] and res["leader"]:
        # 3 of every 4 to the leader: the other style is due when it has under 1/4 of the test
        other = STYLES[1] if res["leader"] == STYLES[0] else STYLES[0]
        return other if count[other] * 4 < len(tested) + 1 else res["leader"]
    if count[STYLES[0]] != count[STYLES[1]]:
        return min(STYLES, key=lambda s: count[s])
    if tested:                      # even: the other one than last time
        return STYLES[1] if tested[0]["art_style"] == STYLES[0] else STYLES[0]
    return STYLES[0]
