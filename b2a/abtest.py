"""A/B test of the art style: "remaster" (detailed polygons), "classic" (late-90s
low-poly) and "flat2d" (flat 2D cartoon characters with black outlines on the 3D
sets, added 2026-11-30).

Each new Short gets one style, stored in its meta.json as "art_style". The
analytics loop (learn.py) then compares them on views, engagement, watch %
and the 3-second hold, and the dashboard shows the result.

Which styles take part: env AB_STYLES (default "remaster,classic,flat2d").

Modes (dashboard, saved in DATA_DIR/abtest.json; default from env AB_STYLE_MODE):
- "auto"     : the styles take turns until each has AB_MIN_POSTS Shorts with numbers;
               after that the style with the highest median views gets most Shorts and
               every other style keeps getting 1 in 4, so the test stays honest.
- "ab"       : always take turns (the style used longest ago goes next).
- "remaster" / "classic" / "flat2d": every Short in that style (test stops).
Old Shorts without "art_style" were made before the test and are not counted.
"""
from __future__ import annotations

import json
import os
from statistics import median
from typing import Any

from . import config

ALL_STYLES = ["remaster", "classic", "flat2d"]
STYLES = [x for x in (v.strip().lower() for v in os.environ.get("AB_STYLES", ",".join(ALL_STYLES)).split(","))
          if x in ALL_STYLES] or ALL_STYLES[:2]
MODES = ["auto", "ab", *ALL_STYLES]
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
    leader = runner_up = None
    if all(by[s].get("median_views") is not None for s in STYLES):
        ranked = sorted(STYLES, key=lambda s: -by[s]["median_views"])
        if by[ranked[0]]["median_views"] != by[ranked[1]]["median_views"]:
            leader, runner_up = ranked[0], ranked[1]
    if not enough:
        verdict = (f"Still testing: each style needs {MIN_POSTS} Shorts with numbers "
                   "(" + ", ".join(f"{s} {by[s]['posts']}" for s in STYLES) + ").")
    elif leader:
        ratio = by[leader]["median_views"] / max(by[runner_up]["median_views"], 1)
        verdict = f"{leader} leads: {ratio:.2f}x the median views of {runner_up}."
    else:
        verdict = "The styles do the same so far."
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
        # most Shorts to the leader: another style is due when it has under 1/4 of the test
        for other in sorted((s for s in STYLES if s != res["leader"]), key=lambda s: count[s]):
            if count[other] * 4 < len(tested) + 1:
                return other
        return res["leader"]
    # take turns: the style used longest ago (never used first), so a newly added
    # style joins the rotation instead of taking every Short until it catches up
    last = {s: next((i for i, m in enumerate(tested) if m["art_style"] == s), len(tested) + 1) for s in STYLES}
    return max(STYLES, key=lambda s: (last[s], -STYLES.index(s)))
