"""Long videos after they are finished: packaging for the A/B test and learning from the numbers.

The Studio dashboard (stream-clipper) uploads a finished long video to the long-form YouTube
channel, rotates its title and thumbnail versions day by day, and reports back every few hours.
This module is the book app's half of that loop:

- package(): what the dashboard uploads. The video, the description with chapters, and up to three
  versions of title + thumbnail ("A" is the outline's own title and thumbnail, "B" and "C" use the
  outline's title_options / thumbnail_options on a frame from a later part). Thumbnails that do not
  exist yet are made on the first call, so videos finished before this module also get versions.
- save_feedback(): the numbers the dashboard reports (views, watch %, retention curve, the A/B test
  per version), kept in long.json under "analytics" and "ab".
- dips(): where viewers leave, traced back to the part and the line being spoken at that moment.
- the long-form playbook (DATA_DIR/long_playbook.json): rules Claude writes from those numbers once
  at least LONG_PLAYBOOK_MIN videos have them; text() hands it, plus the raw findings, to the outline
  and part writers in longform.py.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from statistics import median
from typing import Any

from . import config

ARMS = ("A", "B", "C")
LONG_PLAYBOOK_MIN = int(os.environ.get("LONG_PLAYBOOK_MIN", "2"))
PLAYBOOK_EVERY = 86400
_lock = threading.Lock()


# --- packaging ------------------------------------------------------------------------

def _clean(items: Any) -> list[str]:
    return [str(x).strip() for x in items or [] if str(x or "").strip()] if isinstance(items, list) else []


def variant_plan(outline: dict[str, Any]) -> list[dict[str, str]]:
    """[{arm, title, thumb_text}] for up to three versions; duplicates are dropped."""
    titles = [outline.get("title") or ""] + _clean(outline.get("title_options"))
    texts = [outline.get("thumbnail_text") or ""] + _clean(outline.get("thumbnail_options"))
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for i, arm in enumerate(ARMS):
        title = (titles[i] if i < len(titles) else titles[0]).strip()[:100]
        text = (texts[i] if i < len(texts) else texts[0]).strip()[:40]
        key = (title.lower(), text.lower())
        if not title or key in seen:
            continue
        seen.add(key)
        out.append({"arm": arm, "title": title, "thumb_text": text})
    return out


def _thumb_name(arm: str) -> str:
    return "thumb.jpg" if arm == "A" else f"thumb_{arm.lower()}.jpg"


def package(long_id: str, make_thumb=None) -> dict[str, Any]:
    """What the dashboard needs to upload a finished long video. Raises ValueError before it is finished."""
    from . import longform
    data = longform.load(long_id)
    final = data.get("final")
    if not final:
        raise ValueError("this long video is not finished yet")
    folder = longform.longs_dir() / data["id"]
    make_thumb = make_thumb or longform.make_thumbnail
    variants = []
    parts = data.get("parts") or []
    for n, v in enumerate(variant_plan(data.get("outline") or {})):
        name = _thumb_name(v["arm"])
        if not (folder / name).exists():
            # B and C show another moment: the start of the part about two thirds in (the big reveal).
            source = None if n == 0 or len(parts) < 2 else max(1, round((len(parts) - 1) * (0.66 if n == 1 else 0.4)))
            make_thumb(data, folder / name, text=v["thumb_text"], part=source)
        variants.append({**v, "thumb": name})
    outline = data.get("outline") or {}
    return {"id": data["id"], "book": data["book"], "title": final.get("title") or outline.get("title"),
            "description": final.get("description", ""), "chapters": final.get("chapters") or [],
            "duration": final.get("duration"), "video": final.get("video", "long.mp4"), "variants": variants,
            "tags": _clean(outline.get("tags"))[:15], "published": data.get("published"),
            "made_at": final.get("made_at")}


# --- feedback from the dashboard -------------------------------------------------------

def save_feedback(long_id: str, analytics: dict[str, Any] | None, ab: dict[str, Any] | None) -> dict[str, Any]:
    from . import longform

    def change(d: dict[str, Any]) -> None:
        if analytics:
            d["analytics"] = {**(d.get("analytics") or {}), **analytics, "updated_at": time.time()}
        if ab:
            d["ab"] = ab
    return longform.update(long_id, change)


def mark_published(long_id: str, sent: dict[str, Any]) -> dict[str, Any]:
    from . import longform
    keep = {k: sent.get(k) for k in ("url", "video_id", "channel", "privacy", "at") if sent.get(k) is not None}
    return longform.update(long_id, lambda d: d.update(published={**keep, "at": keep.get("at") or time.time()}))


# --- where viewers leave ----------------------------------------------------------------

def _curve(analytics: dict[str, Any]) -> list[tuple[float, float]]:
    pts = []
    for p in analytics.get("retention") or []:
        try:
            pts.append((float(p[0]), float(p[1])))
        except (TypeError, ValueError, IndexError):
            continue
    return sorted(pts)


def watch_at(points: list[tuple[float, float]], ratio: float) -> float | None:
    if not points:
        return None
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= ratio <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (ratio - x0) / (x1 - x0)
    return points[-1][1] if ratio > points[-1][0] else points[0][1]


def _line_at(data: dict[str, Any], seconds: float) -> dict[str, Any]:
    """The part and the line spoken around this moment of the final video (estimated from word counts)."""
    chapters = (data.get("final") or {}).get("chapters") or []
    parts = data.get("parts") or []
    if not chapters or not parts:
        return {}
    total = (data.get("final") or {}).get("duration") or 0
    idx = 0
    for i, (start, _title) in enumerate(chapters):
        if seconds >= float(start):
            idx = i
    start = float(chapters[idx][0])
    end = float(chapters[idx + 1][0]) if idx + 1 < len(chapters) else float(total or start + 1)
    out = {"part": idx + 1, "part_title": chapters[idx][1]}
    scenes = ((parts[idx] if idx < len(parts) else {}).get("script") or {}).get("scenes") or []
    words = [max(1, len(str(s.get("narration") or "").split())) for s in scenes]
    if not words or end <= start:
        return out
    target = (seconds - start) / (end - start) * sum(words)
    run = 0
    for n, (s, w) in enumerate(zip(scenes, words), 1):
        run += w
        if run >= target:
            from .voice import strip_tags
            return {**out, "scene": n, "speaker": s.get("speaker"), "line": strip_tags(str(s.get("narration") or ""))[:200]}
    return out


def dips(data: dict[str, Any], top: int = 3) -> list[dict[str, Any]]:
    """The steepest drops after the first 30 seconds: where, how many viewers left, and what was said."""
    a = data.get("analytics") or {}
    pts = _curve(a)
    total = a.get("duration") or (data.get("final") or {}).get("duration")
    if len(pts) < 10 or not total:
        return []
    drops = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 * total < 30 or x1 > 0.97 or x1 <= x0:
            continue
        drops.append(((y0 - y1) / (x1 - x0), x0, y0 - y1))
    drops.sort(reverse=True)
    out: list[dict[str, Any]] = []
    for _slope, x, lost in drops:
        if lost <= 0 or any(abs(x - d["ratio"]) < 0.05 for d in out):
            continue
        at = x * total
        out.append({"ratio": round(x, 3), "at": round(at), "lost": round(lost * 100, 1), **_line_at(data, at)})
        if len(out) >= top:
            break
    return out


def findings(data: dict[str, Any]) -> dict[str, Any] | None:
    """What one posted long video teaches: watch %, the first 30 s, dips per part, the A/B result."""
    a = data.get("analytics") or {}
    if a.get("views") is None:
        return None
    pts = _curve(a)
    total = a.get("duration") or (data.get("final") or {}).get("duration")
    intro = watch_at(pts, 30 / total) if pts and total else None
    ab = data.get("ab") or {}
    return {"id": data["id"], "title": (data.get("outline") or {}).get("title"), "views": a.get("views"),
            "watch_pct": a.get("watch_pct"), "avg_watch": a.get("avg_watch"), "duration": total,
            "intro_30s": round(intro * 100, 1) if intro is not None else None,
            "dips": dips(data), "ab": ab, "sources": a.get("sources") or {}}


def _ab_text(ab: dict[str, Any]) -> str:
    arms = ab.get("arms") or []
    if not arms:
        return ""
    scored = [a for a in arms if a.get("score") is not None]
    bits = [f"{a['arm']} \"{a.get('title', '')}\" / thumbnail \"{a.get('thumb_text', '')}\": "
            + (f"{a['score']:.1f} {ab.get('score_unit', '')}" if a.get("score") is not None else "no data")
            + (f", CTR {a['ctr']:.1f}%" if a.get("ctr") is not None else "") for a in arms]
    head = (f"winner {ab['winner']}" if ab.get("winner") else "still running") if scored else "no data yet"
    return f"title/thumbnail test ({head}): " + "; ".join(bits)


def findings_text(rows: list[dict[str, Any]]) -> str:
    lines = []
    for f in rows:
        head = (f"- \"{f['title']}\": {int(f['views'] or 0)} views"
                + (f", watched {f['watch_pct']:.0f}%" if f.get("watch_pct") is not None else "")
                + (f", {f['intro_30s']:.0f}% still there after 30 s" if f.get("intro_30s") is not None else ""))
        lines.append(head)
        for d in f.get("dips") or []:
            lines.append(f"    dip at {d['at'] // 60}:{d['at'] % 60:02d} (-{d['lost']:.0f}% of viewers)"
                         + (f", part {d['part']} \"{d.get('part_title', '')}\"" if d.get("part") else "")
                         + (f", {d.get('speaker') or '?'}: \"{d['line']}\"" if d.get("line") else ""))
        if f.get("ab"):
            t = _ab_text(f["ab"])
            if t:
                lines.append("    " + t)
    return "\n".join(lines)


# --- the long-form playbook ----------------------------------------------------------------

PLAYBOOK_SYSTEM = """You coach the writers of a YouTube channel with 10 to 20 minute animated \
story videos about philosophy and psychology books (late-90s low-poly 3D, a calm guide and a \
main character with an everyday problem). From the channel's own posted long videos you get the \
watch %, how many viewers are still there after 30 seconds, the biggest drop-off points with the \
line that was spoken there, and the result of the title/thumbnail test. Write at most 8 short, \
concrete rules for the next outlines and parts: how to open, what kind of moment makes viewers \
leave, how long parts should be, and which kind of title and thumbnail text wins. Only claim what \
the numbers support; with one or two videos say "test". The owner's notes always win. Return only \
the rules, one per line, each starting with "- "."""


def _all_findings() -> list[dict[str, Any]]:
    from . import longform
    out = []
    for data in longform.list_longs():
        f = findings(data)
        if f:
            out.append(f)
    return out


def playbook() -> dict[str, Any]:
    try:
        return json.loads((config.DATA_DIR / "long_playbook.json").read_text())
    except (OSError, ValueError):
        return {}


def refresh_playbook(force: bool = False) -> dict[str, Any] | None:
    rows = _all_findings()
    old = playbook()
    if len(rows) < LONG_PLAYBOOK_MIN:
        return None
    if not force and old and time.time() - old.get("at", 0) < PLAYBOOK_EVERY:
        return None
    from . import learn, llm
    owner = "\n".join(f"- {n['text']}" for n in learn.notes()) or "(none)"
    text = llm.ask(PLAYBOOK_SYSTEM, [{"role": "user", "content":
                   f"Our posted long videos:\n{findings_text(rows)}\n\nThe owner's notes:\n{owner}"}], 3000,
                   model=config.ANALYSIS_MODEL, effort=config.ANALYSIS_EFFORT, step="long_playbook")
    rules = [line.strip() for line in text.splitlines() if line.strip().startswith("- ")][:8]
    if not rules:
        return None
    new = {"at": time.time(), "videos": len(rows), "rules": rules}
    with _lock:
        p = config.DATA_DIR / "long_playbook.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(new, indent=1, ensure_ascii=False))
        tmp.replace(p)
    return new


def refresh_in_background() -> None:
    def run():
        try:
            refresh_playbook()
        except Exception as exc:  # noqa: BLE001 - a missing key or a failed call only skips this round
            print(f"long playbook refresh skipped: {exc}")
    threading.Thread(target=run, daemon=True).start()


def text() -> str:
    """What the outline and part writers are told about earlier long videos ('' before any numbers)."""
    rows = _all_findings()
    if not rows:
        return ""
    parts = []
    pb = playbook()
    if pb.get("rules"):
        parts.append(f"Rules from the results of our last {pb['videos']} long videos:\n" + "\n".join(pb["rules"]))
    watched = [r["watch_pct"] for r in rows if r.get("watch_pct") is not None]
    head = (f"Our posted long videos ({len(rows)}"
            + (f", median {median(watched):.0f}% watched" if watched else "") + "). A signal, not a rule:")
    parts.append(head + "\n" + findings_text(rows[-6:]))
    return "\n\n".join(parts)


def summary() -> dict[str, Any]:
    return {"text": text(), "playbook": playbook(), "findings": _all_findings(), "min_videos": LONG_PLAYBOOK_MIN}


# --- making the next long video on its own ------------------------------------------------

# The first episode the long-form plan proposed (Third Night, separation of tasks).
FIRST_TOPICS = {
    "courage-to-be-disliked": ("Why you can't stop caring what people think",
                               "Third Night: the separation of tasks. Whose task is it? Their opinion of you is their task."),
}
TOPIC_SYSTEM = """You pick the next topic for a YouTube channel with 10 to 20 minute animated \
story videos about one philosophy book. A topic is one everyday problem the viewer has, answered \
with one idea from the book, written as a curiosity title (max 70 characters, no clickbait lies). \
Never repeat or closely echo a topic that was already made. Answer with one line: the topic, then \
" || ", then one sentence naming the book idea and where it is in the book."""


def _busy(longs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A long video still being made, or finished but not on YouTube yet."""
    for d in longs:
        if d.get("status") == "done" and not d.get("published"):
            return d
        if d.get("status") not in ("done", "failed") or (d.get("status") == "failed" and not d.get("given_up")):
            return d
    return None


def next_topic(book: str, made: list[str]) -> tuple[str, str]:
    from . import llm, longform
    seen = {t.strip().lower() for t in made}
    first = FIRST_TOPICS.get(book)
    if first and first[0].lower() not in seen:
        return first
    for idea in longform.IDEAS.get(book, []):
        if idea.lower() not in seen:
            return idea, ""
    answer = llm.ask(TOPIC_SYSTEM, [{"role": "user", "content": f"Book: {book}\nAlready made:\n"
                                     + "\n".join(f"- {t}" for t in made) + "\n\n" + text()}],
                     max_tokens=2000, model=config.ANALYSIS_MODEL, step="long-topic")
    line = next((x for x in answer.splitlines() if x.strip()), "").strip()
    topic, _, idea = line.partition("||")
    return topic.strip().strip('"')[:120], idea.strip()


def auto_next(book: str | None = None, minutes: int | None = None) -> dict[str, Any]:
    """Start the next long video when nothing is in the pipeline. Made without owner checks
    (auto_approve): the editor still checks every step and only passing steps go on."""
    from . import longform
    book = book or os.environ.get("LONG_BOOK", "courage-to-be-disliked")
    minutes = minutes or int(os.environ.get("LONG_MINUTES", "14"))
    longs = longform.list_longs()
    busy = _busy(longs)
    if busy and busy.get("status") == "failed":
        tries = int(busy.get("auto_retries") or 0)
        if tries < 3:          # a failed step is tried again a few times, then given up on
            longform.update(busy["id"], lambda d: d.update(auto_retries=tries + 1))
            longform.retry(busy["id"])
            return {"started": False, "retried": True, "id": busy["id"], "status": "failed"}
        longform.update(busy["id"], lambda d: d.update(given_up=True))
        busy = _busy(longform.list_longs())
    if busy:
        return {"started": False, "id": busy["id"], "status": busy.get("status")}
    topic, idea = next_topic(book, [d.get("topic", "") for d in longs if d.get("book") == book])
    data = longform.create(book, topic, idea, minutes, auto_approve=True)
    return {"started": True, "id": data["id"], "status": data["status"], "topic": topic}
