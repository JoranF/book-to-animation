"""Episode plan: one narrow idea per Short, grouped by chapter of the book.

books/<slug>/episodes.json holds the plan. Every episode has its own hook,
angle and format, so the Shorts of one book do not all feel the same.
"""
from __future__ import annotations

import json
import re
from typing import Any

from . import config, llm

FORMATS = {
    "myth_buster": "Open with a belief most people hold, then flip it.",
    "mini_story": "Tell one tiny story about one person from start to finish; the idea lands in the last scenes.",
    "one_question": "Build the whole Short around one question the viewer has to answer for themselves.",
    "dialogue": "Pure back-and-forth: one character arrives with a complaint and the other takes it apart in quick lines. No narrator after the hook.",
    "challenge": "Give the viewer one small thing to try today.",
    "reframe": "Take an everyday situation and show it from a surprising second angle.",
    "story_arc": "Tell ONE real plot with a beginning, middle and end (a strange hook, stakes, a conflict, a low point, a twist, a payoff) that proves the idea without explaining it; many short shots.",
}

# Free topics take turns over these; a story_arc is only made when chosen
# (it is longer and has many more shots).
ROTATION = [f for f in FORMATS if f != "story_arc"]


# The "dialogue" format in a book whose style has no second speaking character.
SOLO_FORMATS = {
    "story": "The main character argues with the narrator: they make excuses out loud, the narrator answers each one in a short line.",
    "solo": "The host argues with the viewer: says out loud what the viewer thinks, answers it, back and forth in quick lines.",
}


def format_text(fmt: str, style: str = "dialogue") -> str:
    """What a format means for a book with this style (see cast.py)."""
    if fmt == "dialogue" and style in SOLO_FORMATS:
        return SOLO_FORMATS[style]
    return FORMATS.get(fmt, FORMATS["reframe"])


def plan_path(book_slug: str):
    return config.BOOKS_DIR / book_slug / "episodes.json"


def load_plan(book_slug: str) -> dict[str, Any] | None:
    path = plan_path(book_slug)
    return json.loads(path.read_text()) if path.exists() else None


def episodes(book_slug: str) -> list[dict[str, Any]]:
    """All episodes in order, each with the chapter it belongs to."""
    plan = load_plan(book_slug) or {"chapters": []}
    return [{**ep, "chapter": ch["title"], "chapter_id": ch["id"]}
            for ch in plan["chapters"] for ep in ch["episodes"]]


def find_episode(book_slug: str, episode_id: str) -> dict[str, Any]:
    for episode in episodes(book_slug):
        if episode["id"] == episode_id:
            return episode
    raise KeyError(f"Unknown episode '{episode_id}' for book '{book_slug}'")


def next_episode(book_slug: str, made: set[str], scores: dict[str, float] | None = None) -> dict[str, Any]:
    """The next episode that has no Short yet, taking turns between chapters.
    Within the chapter whose turn it is, the episode that fits current trends best
    goes first (scores from trends.py); without scores it is plan order."""
    # a later part of a story series waits until the part before it is made
    todo = [ep for ep in episodes(book_slug) if ep["id"] not in made
            and (not ep.get("continues") or ep["continues"] in made)]
    if not todo:
        raise KeyError(f"Every episode of '{book_slug}' has been made")
    counts: dict[str, int] = {}
    for ep in episodes(book_slug):
        counts.setdefault(ep["chapter_id"], 0)
        counts[ep["chapter_id"]] += ep["id"] in made
    scores = scores or {}
    return min(todo, key=lambda ep: (counts[ep["chapter_id"]], -scores.get(ep["id"], 0.0)))


def next_book(books: list[str], shorts: list[dict[str, Any]], busy: list[str] | None = None) -> str:
    """For book "auto": the book with the fewest Shorts (made or being made) that still has
    unmade episodes, so the channel takes turns between books. Ties go in list order."""
    count = {b: 0 for b in books}
    for slug in [m.get("book") for m in shorts] + list(busy or []):
        if slug in count:
            count[slug] += 1
    made = {b: {m["episode"] for m in shorts if m.get("book") == b and m.get("episode")} for b in books}
    open_books = [b for b in books if any(ep["id"] not in made[b] for ep in episodes(b))]
    if not open_books:
        raise KeyError("Every episode of every book has been made")
    return min(open_books, key=lambda b: (count[b], books.index(b)))


def adhoc_episode(topic: str, idea: str, number: int, fmt: str | None = None) -> dict[str, Any]:
    """A free topic typed by the owner, shaped like an episode. Without a chosen
    format the formats take turns."""
    return {"id": None, "title": topic, "hook": "", "angle": idea, "chapter": None,
            "format": fmt if fmt in FORMATS else ROTATION[number % len(ROTATION)]}


PLAN_SYSTEM = """You plan a YouTube Shorts series about one non-fiction book. \
Split the book into its chapters or parts and list 6 to 10 episodes per chapter. \
Each episode covers ONE narrow idea, never the whole book.

Rules:
- Everything in your own words. Never quote or closely paraphrase the book.
- "hook": the first spoken sentence, under 14 words, tension or curiosity.
- "angle": 1 to 3 sentences: the single idea plus one fresh modern example \
that is NOT from the book.
- "format": one of {formats}. Spread them evenly.
- No two episodes may share a hook pattern or an example.

Return ONLY JSON: {{"chapters": [{{"id": "c1", "title": "...", "episodes": \
[{{"id": "c1-01", "title": "...", "hook": "...", "angle": "...", "format": "..."}}]}}]}}"""


def generate_plan(book: dict[str, Any]) -> dict[str, Any]:
    """Let Claude draft the episode plan for a new book. Review it before use."""
    user = f"Book: {book['title']} by {book.get('authors', '?')}.\nAbout: {book['summary']}"
    text = llm.ask(PLAN_SYSTEM.format(formats=", ".join(FORMATS)), [{"role": "user", "content": user}], 32000)
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise RuntimeError("Claude did not return a plan")
    plan = json.loads(match.group(0))
    for chapter in plan["chapters"]:
        for episode in chapter["episodes"]:
            if episode.get("format") not in FORMATS:
                episode["format"] = "reframe"
    return {"book": book["slug"], **plan}
