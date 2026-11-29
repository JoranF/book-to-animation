"""Free clarity checks on the lines of a script, before any Claude check.

These catch the mistakes that made earlier Shorts hard to follow on the first
listen: theory words, long lines, long words, a line that opens with "it" or
"that" right after the other person spoke, and a cast that does not fit the
book's style. The problems go to the writer together with the clarity check
of the test viewer (script.check_clarity).
"""
from __future__ import annotations

import re
from typing import Any

from .voice import strip_tags

# Words a scrolling viewer does not use. The writer must say what they mean.
JARGON = {
    "teleology", "teleological", "aetiology", "etiology", "etiological", "inferiority", "superiority",
    "ego", "dichotomy", "virtue", "virtuous", "stoic", "stoicism", "stoics", "adlerian",
    "paradigm", "cognitive", "framework", "construct", "perception", "perceive", "judgment",
    "judgement", "impression", "impressions", "externals", "indifferent", "indifferents", "rational",
    "rationality", "faculty", "providence", "logos", "eudaimonia", "nihilism", "nihilist", "ressentiment",
    "morality", "metaphysics", "metaphysical", "ontology", "existential", "dialectic", "phenomenon",
    "psyche", "subconscious", "validation", "interpersonal", "autonomy", "mindset", "narrative", "concept", "principle", "fortuna", "virtu", "plasticity", "volition", "neural",
}
OPENERS = ("it", "that", "this", "those", "these")
MAX_WORDS = {"narrator": 18}
MAX_CHARACTER_WORDS = 13
LONG_WORD = 12   # letters


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-z][A-Za-z'\-]*", text)]


def lint(script: dict[str, Any], book: dict[str, Any] | None = None, story: bool = False) -> list[dict[str, Any]]:
    """Problems as {"line": n or None, "severity": "major"|"minor", "problem": text}."""
    from . import cast
    scenes = script.get("scenes") or []
    extra = {w.lower() for w in (book or {}).get("avoid_words", [])}
    banned = JARGON | extra
    out: list[dict[str, Any]] = []
    prev_speaker = None
    for n, scene in enumerate(scenes, 1):
        line = strip_tags(str(scene.get("voice_text") or scene.get("narration") or ""))
        speaker = scene.get("speaker") or "narrator"
        words = _words(line)
        lower = [w.lower().strip("'") for w in words]
        hard = sorted({w for w in lower if w in banned})
        if hard:
            out.append({"line": n, "severity": "major",
                        "problem": f"theory word(s) {', '.join(hard)}: say what it means in everyday words"})
        limit = MAX_WORDS.get(speaker, MAX_CHARACTER_WORDS)
        if len(words) > limit:
            out.append({"line": n, "severity": "minor",
                        "problem": f"{len(words)} words; a {speaker} line has at most {limit}, split it or cut"})
        for sentence in re.split(r"[.!?]+", line):
            if len(_words(sentence)) > 14:
                out.append({"line": n, "severity": "minor",
                            "problem": "a sentence of more than 14 words is hard to follow by ear"})
                break
        long = [w for w in words if len(w) >= LONG_WORD]
        if long:
            out.append({"line": n, "severity": "minor",
                        "problem": f"long word(s) {', '.join(long)}: use a shorter, everyday word"})
        if n > 1 and lower and lower[0] in OPENERS and speaker != prev_speaker:
            out.append({"line": n, "severity": "minor",
                        "problem": f"starts with \"{words[0]}\" right after the other speaker: name the thing"})
        prev_speaker = speaker
    if book:
        out += _style_problems(scenes, book, cast, story)
    return out


def _style_problems(scenes: list[dict[str, Any]], book: dict[str, Any], cast,
                    story: bool = False) -> list[dict[str, Any]]:
    style = "story_arc" if story else cast.style(book)
    count: dict[str, int] = {}
    for scene in scenes:
        count[scene.get("speaker") or "narrator"] = count.get(scene.get("speaker") or "narrator", 0) + 1
    total = max(len(scenes), 1)
    narrator = count.get("narrator", 0)
    chars = [k for k in cast.characters(book) if count.get(k)]
    problems = []
    if style == "dialogue":
        if len(chars) < 2 or narrator > 3:
            problems.append("this book is a dialogue: the two characters must talk to each other "
                            f"(narrator {narrator} lines, characters speaking: {chars or 'none'})")
    elif style == "story":
        if narrator < total * 0.4 or not chars:
            problems.append("this book is a story: the narrator tells it and the main character has 2 to 4 lines")
    elif style == "story_arc":         # a plot told by the narrator, whatever the book's style
        if narrator < total * 0.5:
            problems.append("this Short is a story: the narrator tells it; the cast speaks at most 4 lines")
    elif style == "solo":
        if narrator > 2 or not chars:
            problems.append("this book has one host who talks to the viewer: at most 2 narrator lines")
    return [{"line": None, "severity": "major", "problem": p} for p in problems]


def as_text(problems: list[dict[str, Any]]) -> list[str]:
    return [(f"line {p['line']}: " if p.get("line") else "") + p["problem"] + f" ({p['severity']})" for p in problems]
