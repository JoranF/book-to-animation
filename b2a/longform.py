"""Long-form videos: one 10 to 20 minute story in 16:9, made in parts.

Why parts: a 15-minute script written in one go has mistakes that nobody
catches until the render is done, and one wrong line means redoing hours of
work. Here every step is small and checked before the next one:

1. Outline (LONG_WRITER_MODEL): title, promise, the story, 5 to 8 parts with
   their beats, a teaser at the end of every part, the lessons and sources.
   A strict editor (LONG_REVIEW_MODEL) checks it; the writer fixes it once.
   Then the owner approves it or asks for changes.
2. Per part: the dialogue is written (with every earlier part as context), the
   editor checks it for wrong facts, made-up quotes, continuity, clarity and
   pacing (one rewrite when it fails), the scenes are staged in 3D, voiced and
   rendered as a 2 to 3 minute video. The owner watches the part and approves it
   or gives feedback: only that part is made again (the old one is kept).
3. When every part is approved: title cards between the parts, chapters for
   the YouTube description, a thumbnail, and the final long.mp4.

A long video is a folder in DATA_DIR/longs/<id> with long.json (the state) and
one folder per part. step() does one unit of work and returns, so the server's
single worker can interleave Shorts with a long video that takes hours.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import cast as cast_mod, config, llm, music, render, script as script_mod, sfx, visuals, voice as voice_mod
from .voice import strip_tags

STAGE_CHUNK = 12        # scenes per staging call, so the JSON answer stays small
_lock = threading.Lock()

# Good first topics per book (from the research for this channel). Shown in the
# form; any free topic works too.
IDEAS = {
    "enchiridion": ["Why you overthink everything (and what Epictetus would tell you)",
                    "The psychology of people-pleasing and the Stoic cure"],
    "on-the-shortness-of-life": ["Seneca on why you never have enough time",
                                 "Why your weekends disappear: busy is not the same as alive"],
    "wisdom-of-life": ["Schopenhauer: why comparing yourself ruins you",
                       "Why more money did not make you happier"],
    "habit-william-james": ["William James on breaking a bad habit for good",
                            "Why you can't stop scrolling: the psychology of habit"],
    "meditations": ["How to stay calm when people are rude to you",
                    "The emperor's notebook: what to do with anxiety at night"],
    "beyond-good-and-evil": ["Nietzsche: why you are not as good as you think (and why that's fine)"],
    "the-prince": ["Machiavelli at work: why nice people get ignored"],
    "art-of-war": ["Sun Tzu for arguments: how to win without fighting"],
    "courage-to-be-disliked": ["The courage to be disliked: why you live for other people's approval"],
}

# ---------------------------------------------------------------------------
# prompts

RULES = """What makes long animated explainer videos hold viewers (use all of it):
- The opening proves the title within 10 seconds with one concrete moment, then \
says in 10 seconds why it matters to the viewer, then gives a one-line promise \
of where the video goes. No greeting, no "in this video", no channel name.
- One story carries the whole video: the main character lives a real, everyday \
problem (the viewer's problem) and finds a way through it with one idea from \
the book (helped by the guide of the cast, or by the narrator). Ideas are shown \
happening in that story, not lectured.
- Every part opens with why it matters now and ends with a teaser for the next \
part (an open loop: a question, a hint at a twist). The last part ends warm \
and closes every loop.
- Something changes every 60 to 90 seconds: a twist, a mistake, a joke, a new \
place, a mini-story, a question to the viewer. The content changes, not only \
the picture.
- Give one useful insight early (in the first two minutes); keep the biggest \
reveal for about two thirds into the video; end with 3 concrete things the \
viewer can do this week and one question for the comments.
- Plain spoken English at about 140 words per minute: short common words, \
short sentences, "you". Explain every term in everyday words the first time.
- Honest: say what the author actually taught, in our own words. Never \
invent a quote or put words in a real person's mouth; when you paraphrase, say \
"he taught that..." not "he said ...". No wrong dates or facts. The \
characters are cartoon guides, not therapists: no medical or diagnostic \
claims; when a topic touches mental health, keep it everyday and kind."""

OUTLINE_SYSTEM = """You are the head writer of a YouTube channel that teaches \
psychology and philosophy through animated stories of 10 to 20 minutes, in a \
late-90s low-poly 3D game style. The recurring cast of this book:
{characters}
Others may appear without speaking.

{rules}

Plan ONE video as an outline. Return ONLY JSON:
{{"title": "YouTube title under 70 chars: a named concept or problem plus what it does to you",
"title_options": ["2 other titles"],
"thumbnail_text": "2 to 4 words for the thumbnail",
"thumbnail_options": ["2 other thumbnail texts of 2 to 4 words, a different angle each (they are A/B tested with the other titles)"],
"promise": "what the viewer gets, one sentence",
"idea": "the core idea in one plain sentence",
"story": "the main character's situation and how it changes, 2 to 3 sentences",
"music_mood": "one of {moods}",
"parts": [{{"title": "chapter title, 2 to 5 words", "seconds": 90-200,
  "purpose": "what this part does for the viewer",
  "beats": ["what happens, in order, 3 to 6 beats"],
  "teaser": "the open loop at the end that pulls into the next part (empty for the last part)"}}],
"lessons": ["3 concrete things to do"],
"question": "the question for the comments",
"description": "YouTube description, 2 to 4 sentences, may name the book and author",
"sources": ["what in the book this is based on, e.g. 'Enchiridion, ch. 1 and 5'"],
"tags": ["5 to 10 YouTube search tags"]}}
Make {parts} parts that add up to about {minutes} minutes. Part 1 is the cold \
open and hook (60 to 100 seconds)."""

PART_SYSTEM = """You write one part of an animated YouTube story video (16:9, \
10 to 20 minutes in total) that teaches psychology and philosophy. Late-90s \
low-poly 3D game style. The recurring cast of this book:
{characters}
The narrator sets scenes and bridges time; warm, never preachy. Others may \
appear on screen but do not speak.

{rules}

Writing a part:
- Follow the outline and this part's beats exactly; continue from where the \
previous part stopped (same names, places, facts, what the main character already learned). \
Do not repeat a point or a joke an earlier part already made.
- About {words} words of spoken lines (+/- 15%). Tags do not count.
- One scene = one shot, 5 to 12 seconds: 1 to 3 short sentences by ONE speaker. \
A character line is at most 25 words. Mix: narrator for storytelling and the \
characters talking (the main character objects, jokes, gets it wrong; a guide \
answers calmly, often with a question).
- "narration" is acted by a voice model: start a line with one delivery tag \
when it helps ([sighs], [laughs], [whispers], [curious], [annoyed], [deadpan]) \
and use [pause] before a line that must land. At most 2 tags per line.
- "image": one sentence saying what we see, built from this kit: {kit}. When the \
story needs a concrete thing, place or extra person that is not in the kit, \
name it plainly: it is built once and reused. Whoever speaks is in the picture \
(the narrator speaks over any picture). Change the place or the shot often; \
show ideas as simple pictures (a weight, a door, a path, a tower of papers).
{position}
Return ONLY JSON: {{"scenes": [{{"speaker": "{speakers}", "narration": "...", "image": "..."}}]}}"""

REVIEW_SYSTEM = """You are the strict editor of an animated YouTube channel that \
teaches psychology and philosophy. Nothing goes to the 3D render before you \
pass it, and a mistake you miss costs hours of rendering and the channel's \
trust. Check what you get against the outline and everything before it.

Look for, in this order:
1. fact: wrong statements about the author, the book, history or psychology; \
an idea credited to the wrong person.
2. quote: anything presented as a real quote that is not exact, or invented words \
put in a real person's mouth.
3. safety: medical or diagnostic claims, advice that could hurt someone.
4. continuity: contradicts an earlier part (names, places, what happened, what \
the main character already knows); a character in a place he cannot be.
5. logic: a step missing, an argument that does not follow, a payoff that is not earned.
6. clarity: a line a first-time viewer would not get when heard once (jargon, \
unclear "it"/"that", sentences too long to say).
7. repetition: a point, example or joke already made earlier.
8. pacing: nothing changes for over 90 seconds, no teaser at the end of a part, \
the hook does not prove the title fast.
9. visual: an "image" that cannot be shown or does not show the speaker.

Return ONLY JSON:
{"score": 1-10 (10 = ready to render; 8 = fine with small notes; 5 or less = must be rewritten),
"problems": [{"scene": scene number or null, "type": "fact|quote|safety|continuity|logic|clarity|repetition|pacing|visual",
  "severity": "error|note", "issue": "what is wrong", "fix": "what to write instead"}],
"summary": "one sentence verdict"}
An error is anything in types 1 to 4, or anything a viewer would notice as wrong."""


# ---------------------------------------------------------------------------
# storage

def longs_dir() -> Path:
    return config.DATA_DIR / "longs"


def _path(long_id: str) -> Path:
    return longs_dir() / Path(long_id).name / "long.json"


def load(long_id: str) -> dict[str, Any]:
    path = _path(long_id)
    if not path.exists():
        raise FileNotFoundError(f"Unknown long video '{long_id}'")
    return json.loads(path.read_text())


def _save(data: dict[str, Any]) -> None:
    path = _path(data["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    tmp.replace(path)


def update(long_id: str, change: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    """Load, change and save under a lock, so the owner's clicks and the worker
    never overwrite each other."""
    with _lock:
        data = load(long_id)
        change(data)
        data["updated_at"] = _now()
        _save(data)
        return data


def list_longs() -> list[dict[str, Any]]:
    out = []
    for path in sorted(longs_dir().glob("*/long.json"), reverse=True):
        try:
            out.append(json.loads(path.read_text()))
        except (OSError, ValueError):
            continue
    return out


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "long"


def part_dir(long_id: str, index: int) -> Path:
    return longs_dir() / Path(long_id).name / f"part_{index + 1:02d}"


def create(book: str, topic: str, idea: str = "", minutes: int = 12, auto_approve: bool = False) -> dict[str, Any]:
    script_mod.load_book(book)      # unknown book -> FileNotFoundError
    topic = topic.strip()
    if not topic:
        raise ValueError("Give a topic")
    minutes = max(6, min(int(minutes or 12), 25))
    long_id = f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{_slug(topic)}-{uuid.uuid4().hex[:4]}"
    data = {"id": long_id, "book": book, "topic": topic, "idea": idea.strip(), "minutes": minutes,
            "auto_approve": bool(auto_approve), "status": "outline", "created_at": _now(), "updated_at": _now(),
            "outline": None, "outline_status": "todo", "outline_feedback": "", "outline_history": [],
            "parts": [], "llm": {}, "voice_chars": 0, "final": None, "error": None, "review": "pending"}
    with _lock:
        _save(data)
    return data


# ---------------------------------------------------------------------------
# helpers

def _characters(book: dict[str, Any]) -> str:
    return cast_mod.describe(book)


def _add_usage(data: dict[str, Any], used: dict[str, Any]) -> None:
    for step, per in used.items():
        for model, tok in per.items():
            into = data["llm"].setdefault(step, {}).setdefault(model, {"input_tokens": 0, "output_tokens": 0})
            for key, value in tok.items():
                into[key] = into.get(key, 0) + value


def cost(data: dict[str, Any]) -> dict[str, float]:
    out = {step: round(usd, 3) for step, usd in llm.cost(data.get("llm") or {}).items()}
    out["voice"] = round(data.get("voice_chars", 0) / 1000 * config.PRICES["tts_per_1k_chars"], 3)
    return out


def _learned() -> str:
    """The long-form playbook and findings from posted long videos (longlearn.py); '' when none."""
    try:
        from . import longlearn
        return longlearn.text()
    except Exception as exc:  # noqa: BLE001 - learning is a bonus, never a reason to fail a script
        print(f"long-form learnings skipped: {exc}")
        return ""


def _ask(system: str, user: str | list[dict[str, Any]], check, *, model: str, effort: str, step: str,
         max_tokens: int = 32000) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    messages = [{"role": "user", "content": user}] if isinstance(user, str) else user
    return script_mod._ask_json(system, messages, check, model=model, effort=effort, step=step,
                                max_tokens=max_tokens)


def check_outline(data: dict[str, Any]) -> dict[str, Any]:
    parts = data.get("parts")
    if not isinstance(parts, list) or not 3 <= len(parts) <= 10:
        raise ValueError("'parts' must be a list of 3 to 10 parts")
    for n, part in enumerate(parts, 1):
        if not isinstance(part, dict) or not str(part.get("title") or "").strip():
            raise ValueError(f"part {n} needs a 'title'")
        if not isinstance(part.get("beats"), list) or not part["beats"]:
            raise ValueError(f"part {n} needs 'beats'")
        try:
            part["seconds"] = max(45, min(int(part.get("seconds") or 120), 300))
        except (TypeError, ValueError):
            raise ValueError(f"part {n}: 'seconds' must be a number") from None
        part.setdefault("teaser", "")
    for key in ("title", "idea", "promise"):
        if not str(data.get(key) or "").strip():
            raise ValueError(f"'{key}' is missing")
    if data.get("music_mood") not in music.MOODS:
        data["music_mood"] = "warm"
    data.setdefault("thumbnail_text", data["title"][:24])
    data.setdefault("lessons", [])
    data.setdefault("sources", [])
    data.setdefault("description", data["promise"])
    for key in ("title_options", "thumbnail_options", "tags"):
        data[key] = [str(x).strip() for x in data.get(key) or [] if str(x or "").strip()] \
            if isinstance(data.get(key), list) else []
    return data


def check_review(data: dict[str, Any]) -> dict[str, Any]:
    score = data.get("score")
    if not isinstance(score, (int, float)) or isinstance(score, bool):
        raise ValueError("'score' must be a number from 1 to 10")
    problems = data.get("problems") or []
    if not isinstance(problems, list):
        raise ValueError("'problems' must be a list")
    clean = []
    for p in problems[:20]:
        if isinstance(p, dict) and p.get("issue"):
            clean.append({"scene": p.get("scene") if isinstance(p.get("scene"), int) else None,
                          "type": str(p.get("type") or "note"),
                          "severity": "error" if p.get("severity") == "error" else "note",
                          "issue": str(p["issue"]), "fix": str(p.get("fix") or "")})
    return {"score": max(1, min(int(round(score)), 10)), "problems": clean,
            "summary": str(data.get("summary") or "")}


def passes(review: dict[str, Any]) -> bool:
    return review["score"] >= config.LONG_REVIEW_MIN and not any(p["severity"] == "error" for p in review["problems"])


def _review_text(review: dict[str, Any]) -> str:
    lines = [f"Editor's score: {review['score']}/10. {review['summary']}"]
    for p in review["problems"]:
        where = f"scene {p['scene']}" if p["scene"] else "overall"
        lines.append(f"- [{p['severity']}, {p['type']}] {where}: {p['issue']}" + (f" Fix: {p['fix']}" if p["fix"] else ""))
    return "\n".join(lines)


def _outline_text(outline: dict[str, Any]) -> str:
    keep = {k: outline.get(k) for k in ("title", "promise", "idea", "story", "parts", "lessons", "question", "sources")}
    return json.dumps(keep, ensure_ascii=False, indent=1)


def _lines(scenes: list[dict[str, Any]]) -> str:
    return "\n".join(f"{i}. {s.get('speaker')}: {s.get('voice_text') or s.get('narration')}  [image: {s.get('image', '')}]"
                     for i, s in enumerate(scenes, 1))


def _spoken(scenes: list[dict[str, Any]]) -> int:
    return sum(len(strip_tags(str(s.get("voice_text") or s.get("narration") or "")).split()) for s in scenes)


def target_words(part: dict[str, Any]) -> int:
    return max(int(part["seconds"] * config.LONG_WPM / 60), 60)


def scene_range(words: int) -> tuple[int, int]:
    return max(4, words // 40), max(8, words // 9 + 4)


def word_range(words: int) -> tuple[int, int]:
    return int(words * 0.65), int(words * 1.45)


# ---------------------------------------------------------------------------
# step 1: the outline

def write_outline(data: dict[str, Any]) -> dict[str, Any]:
    book = script_mod.load_book(data["book"])
    parts = max(4, min(round(data["minutes"] / 2.2), 8))
    system = OUTLINE_SYSTEM.format(characters=_characters(book), rules=RULES, moods="|".join(music.MOODS),
                                   parts=parts, minutes=data["minutes"])
    user = (f"Book: {book['title']} by {book.get('authors', '')} ({book.get('school', '')}).\n"
            f"What the book is about: {book['summary']}\n\nVideo topic: {data['topic']}\n")
    if data.get("idea"):
        user += f"Angle from the owner: {data['idea']}\n"
    learned = _learned()
    if learned:
        user += f"\nWhat our earlier long videos taught us (YouTube numbers):\n{learned}\n"
    if data.get("outline") and data.get("outline_feedback"):
        user += ("\nThis is a REDO. The earlier outline:\n" + _outline_text(data["outline"]) +
                 f"\n\nThe channel owner wants this changed:\n{data['outline_feedback']}\n"
                 "Keep what the feedback does not mention.\n")
    outline, convo = _ask(system, user, check_outline, model=config.LONG_WRITER_MODEL,
                          effort=config.LONG_WRITER_EFFORT, step="long_outline", max_tokens=24000)
    review = review_outline(book, data, outline)
    if not passes(review):
        fix = ("The editor checked your outline:\n" + _review_text(review) +
               "\nFix every error and every note you agree with. Return the full JSON only.")
        outline, _ = _ask(system, convo + [{"role": "user", "content": fix}], check_outline,
                          model=config.LONG_WRITER_MODEL, effort=config.LONG_WRITER_EFFORT,
                          step="long_outline_fix", max_tokens=24000)
        review = {**review_outline(book, data, outline), "before": review["score"]}
    outline["review"] = review
    return outline


def review_outline(book: dict[str, Any], data: dict[str, Any], outline: dict[str, Any]) -> dict[str, Any]:
    user = (f"Book: {book['title']} by {book.get('authors', '')}. About: {book['summary']}\n"
            f"Planned length: {data['minutes']} minutes.\n\nThe OUTLINE to check:\n{_outline_text(outline)}\n\n"
            "Check the facts and quotes, the structure (hook proves the title fast, teasers, a change every "
            "60 to 90 seconds, biggest reveal about two thirds in) and whether the story can carry the idea. "
            "Use null for the scene number.")
    review, _ = _ask(REVIEW_SYSTEM, user, check_review, model=config.LONG_REVIEW_MODEL,
                     effort=config.LONG_REVIEW_EFFORT, step="long_review", max_tokens=16000)
    return review


# ---------------------------------------------------------------------------
# step 2: a part

def write_part(data: dict[str, Any], index: int) -> dict[str, Any]:
    """Write, check (and fix once) and stage one part. Returns its script."""
    book = script_mod.load_book(data["book"])
    outline = data["outline"]
    plan = outline["parts"][index]
    words = target_words(plan)
    count = len(outline["parts"])
    if index == 0:
        position = "This is PART 1, the cold open: start in the middle of the main character's problem; follow the opening rules."
    elif index == count - 1:
        position = (f"This is the LAST part ({index + 1} of {count}): pay off every open loop, then the "
                    f"lessons ({'; '.join(outline.get('lessons') or [])}) said simply, then the question for "
                    f"the comments: {outline.get('question', '')}")
    else:
        position = f"This is part {index + 1} of {count}. End on its teaser: {plan.get('teaser', '')}"
    system = PART_SYSTEM.format(characters=_characters(book), rules=RULES, words=words,
                                kit=script_mod.KIT_SUMMARY, position=position,
                                speakers="|".join(cast_mod.speakers(book)))
    earlier = [p for p in data["parts"][:index] if p.get("script")]
    user = (f"Book: {book['title']} by {book.get('authors', '')}. About: {book['summary']}\n\n"
            f"The OUTLINE of the whole video:\n{_outline_text(outline)}\n\n")
    for p in earlier:
        user += f"PART {p['index'] + 1} ({p['title']}), already written:\n{_lines(p['script']['scenes'])}\n\n"
    learned = _learned()
    if learned:
        user += f"What our earlier long videos taught us (YouTube numbers):\n{learned}\n\n"
    user += f"Now write PART {index + 1}: {plan['title']}\nPurpose: {plan.get('purpose', '')}\nBeats:\n"
    user += "\n".join(f"- {b}" for b in plan["beats"]) + "\n"
    part = data["parts"][index]
    if part.get("feedback") and part.get("history"):
        old = part["history"][-1].get("script") or {}
        user += ("\nThis is a REDO. Your earlier version of this part:\n" + _lines(old.get("scenes") or []) +
                 f"\n\nThe channel owner watched it and wants this changed:\n{part['feedback']}\n"
                 "Keep what the feedback does not mention when it worked.\n")
    lo, hi = scene_range(words)
    wlo, whi = word_range(words)

    def check(result: dict[str, Any]) -> dict[str, Any]:
        scenes = result.get("scenes")
        if not isinstance(scenes, list) or not lo <= len(scenes) <= hi:
            raise ValueError(f"'scenes' must be a list of {lo} to {hi} scenes")
        for n, scene in enumerate(scenes, 1):
            if not isinstance(scene, dict) or not strip_tags(str(scene.get("narration") or "")):
                raise ValueError(f"scene {n} is missing 'narration'")
            if scene.get("speaker") not in cast_mod.speakers(book):
                scene["speaker"] = "narrator"
        spoken = _spoken(scenes)
        if not wlo <= spoken <= whi:
            raise ValueError(f"the part has {spoken} spoken words, it needs about {words} ({wlo} to {whi})")
        return {"scenes": scenes}

    script, convo = _ask(system, user, check, model=config.LONG_WRITER_MODEL,
                         effort=config.LONG_WRITER_EFFORT, step="long_part")
    review = review_part(data, index, script)
    if not passes(review):
        fix = ("The editor checked your part:\n" + _review_text(review) +
               "\nFix every error and every note you agree with. Return the full JSON only.")
        script, _ = _ask(system, convo + [{"role": "user", "content": fix}], check,
                         model=config.LONG_WRITER_MODEL, effort=config.LONG_WRITER_EFFORT, step="long_part_fix")
        review = {**review_part(data, index, script), "before": review["score"]}
    script["review"] = review
    return stage(script, book, words, data["id"], index)


def review_part(data: dict[str, Any], index: int, script: dict[str, Any]) -> dict[str, Any]:
    outline = data["outline"]
    user = f"The OUTLINE of the whole video:\n{_outline_text(outline)}\n\n"
    for p in data["parts"][:index]:
        if p.get("script"):
            user += f"PART {p['index'] + 1} ({p['title']}), already approved:\n{_lines(p['script']['scenes'])}\n\n"
    plan = outline["parts"][index]
    user += (f"The PART to check: part {index + 1} of {len(outline['parts'])}, \"{plan['title']}\", planned "
             f"{plan['seconds']} seconds (about {target_words(plan)} words).\nIts beats: {'; '.join(plan['beats'])}\n"
             f"Its teaser: {plan.get('teaser') or '(last part: close every loop)'}\n\n{_lines(script['scenes'])}")
    review, _ = _ask(REVIEW_SYSTEM, user, check_review, model=config.LONG_REVIEW_MODEL,
                     effort=config.LONG_REVIEW_EFFORT, step="long_review", max_tokens=16000)
    return review


def stage(script: dict[str, Any], book: dict[str, Any], words: int, long_id: str, index: int) -> dict[str, Any]:
    """3D staging in chunks (one Claude call per STAGE_CHUNK scenes), then the usual checks."""
    cast_mod.ensure_assets(book)         # the book's recurring characters exist and are locked
    scenes = script["scenes"]
    for start in range(0, len(scenes), STAGE_CHUNK):
        chunk = {"id": f"{long_id}-p{index + 1}", "scenes": scenes[start:start + STAGE_CHUNK]}
        staged = script_mod.stage_scenes(chunk, book)
        if staged.get("assets_made"):
            script.setdefault("assets_made", []).extend(staged["assets_made"])
    lo, hi = scene_range(words)
    wlo, whi = word_range(words)
    return script_mod.validate(script, book, scene_range=(lo, hi), word_range=(wlo, whi))


def render_part(data: dict[str, Any], index: int, progress: Callable[[str], None] = print) -> dict[str, Any]:
    """Voice, 3D scenes, music, sound and the 16:9 edit of one part."""
    part = data["parts"][index]
    script = part["script"]
    job = part_dir(data["id"], index)
    job.mkdir(parents=True, exist_ok=True)
    started = time.time()
    progress(f"part {index + 1}: voice")
    words = json.loads((job / "words.json").read_text()) if (job / "words.json").exists() else None
    voice = next(iter(job.glob("voice.*")), None)
    used_voice = part.get("voice")
    if not (words and voice):
        voice, words, used_voice = voice_mod.make_voice(script, job, render.duration)
        (job / "words.json").write_text(json.dumps(words))
    total = render.duration(voice) + config.TAIL_SECONDS
    line_times = voice_mod.scene_times(script, words, total)
    shot_script, times = voice_mod.expand_shots(script, words, line_times)
    style = config.ART_STYLE
    res = (960, 540) if style != "classic" else config.LONG_RENDER_RES   # same pixel count as the Shorts
    progress(f"part {index + 1}: 3D scenes ({len(shot_script['scenes'])})")
    scenes = visuals.make_visuals(shot_script, times, job, words, art_style=style, res=res)
    mood = data["outline"].get("music_mood")
    track, music_info = visuals.make_music(job, total, data["id"], mood)
    effects, _ = sfx.make_track(shot_script, times, total, job / "sfx.wav", f"{data['id']}-{index}", words)
    progress(f"part {index + 1}: edit")
    video = render.render(scenes, times, voice, words, track, job / "work", job / "part.mp4", sfx=effects,
                          style=style, size=render.LANDSCAPE, captions_on=config.LONG_SUBTITLES,
                          music_volume=config.LONG_MUSIC_VOLUME)
    render.thumbnail(video, job / "thumb.jpg", at=min(2.0, total / 2))
    shutil.rmtree(job / "work", ignore_errors=True)
    return {"video": str(video.relative_to(longs_dir() / data["id"])), "duration": round(total, 1),
            "scene_times": [[round(a, 2), round(b, 2)] for a, b in line_times], "voice": used_voice,
            "voice_chars": pipeline_voice_chars(script) if used_voice == "elevenlabs" else 0,
            "music": music_info, "render_seconds": round(time.time() - started)}


def pipeline_voice_chars(script: dict[str, Any]) -> int:
    acting = voice_mod.acts(config.ELEVENLABS_MODEL)
    return sum(len(((s.get("voice_text") if acting else None) or s["narration"]).strip()) for s in script["scenes"])


# ---------------------------------------------------------------------------
# step 3: the final video

def _drawtext(text: str) -> str:
    return text.replace("\\", "\\\\").replace("'", "’").replace(":", "\\:").replace("%", "\\%")


def title_card(number: int, title: str, dest: Path, seconds: float = 2.5) -> Path:
    """'PART 2' and the chapter title on a dark screen, same format as the parts."""
    w, h = render.LANDSCAPE
    font = render._esc(config.FONT_FILE)
    vf = (f"drawtext=fontfile='{font}':text='PART {number}':fontcolor=#ffe500:fontsize={h // 18}:"
          f"x=(w-text_w)/2:y=h/2-{h // 9},"
          f"drawtext=fontfile='{font}':text='{_drawtext(title.upper())}':fontcolor=white:fontsize={h // 24}:"
          f"x=(w-text_w)/2:y=h/2+{h // 40},fade=t=in:d=0.3,fade=t=out:st={seconds - 0.3}:d=0.3")
    render.ffmpeg("-f", "lavfi", "-i", f"color=c=#14121f:s={w}x{h}:r={render.FPS}:d={seconds}",
                  "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-vf", vf, "-t", f"{seconds}",
                  *render.X264, "-crf", "18", "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k",
                  "-ar", "48000", str(dest))
    return dest


def _clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def assemble(data: dict[str, Any], progress: Callable[[str], None] = print) -> dict[str, Any]:
    folder = longs_dir() / data["id"]
    work = folder / "final_work"
    work.mkdir(parents=True, exist_ok=True)
    clips: list[Path] = []
    chapters: list[tuple[float, str]] = []
    at = 0.0
    for part in data["parts"]:
        if part["index"] > 0:
            card = title_card(part["index"] + 1, part["title"], work / f"card_{part['index'] + 1:02d}.mp4")
            chapters.append((at, part["title"]))
            clips.append(card)
            at += render.duration(card)
        else:
            chapters.append((0.0, part["title"]))
        video = folder / part["video"]
        clips.append(video)
        at += render.duration(video)
    progress("final: joining the parts")
    inputs: list[str] = []
    for clip in clips:
        inputs += ["-i", str(clip)]
    graph = "".join(f"[{i}:v]fps={render.FPS},format=yuv420p,setsar=1[v{i}];"
                    f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}];" for i in range(len(clips)))
    graph += "".join(f"[v{i}][a{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1:a=1[v][a]"
    dest = folder / "long.mp4"
    render.ffmpeg(*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *render.X264,
                  "-crf", "18", "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                  "-movflags", "+faststart", str(dest))
    progress("final: thumbnail")
    thumb = make_thumbnail(data, folder / "thumb.jpg")
    outline = data["outline"]
    chapter_lines = "\n".join(f"{_clock(t)} {title}" for t, title in chapters)
    description = "\n\n".join(x for x in [
        outline.get("description", ""),
        "Chapters\n" + chapter_lines,
        ("What to try this week:\n" + "\n".join(f"- {x}" for x in outline.get("lessons") or [])) if outline.get("lessons") else "",
        ("Based on: " + "; ".join(outline.get("sources") or [])) if outline.get("sources") else "",
    ] if x).strip()
    shutil.rmtree(work, ignore_errors=True)
    return {"video": "long.mp4", "thumbnail": thumb.name, "duration": round(render.duration(dest), 1),
            "chapters": [[round(t, 1), title] for t, title in chapters], "description": description,
            "title": outline["title"], "made_at": _now()}


def make_thumbnail(data: dict[str, Any], dest: Path, text: str | None = None, part: int | None = None) -> Path:
    """A frame of the cold open (or of another part, for the A/B versions) with 2 to 4 words in big letters."""
    folder = longs_dir() / data["id"]
    parts = data["parts"]
    first = folder / parts[min(part or 0, len(parts) - 1)]["video"]
    text = _drawtext(str(text if text is not None else data["outline"].get("thumbnail_text") or "").upper())
    font = render._esc(config.FONT_FILE)
    at = min(4.0, render.duration(first) / 2)
    vf = (f"scale=1280:720,drawbox=x=0:y=ih*0.62:w=iw:h=ih*0.38:color=black@0.55:t=fill,"
          f"drawtext=fontfile='{font}':text='{text}':fontcolor=#ffe500:fontsize=64:borderw=6:bordercolor=black:"
          f"x=(w-text_w)/2:y=h*0.62+(h*0.38-text_h)/2")
    render.ffmpeg("-ss", f"{at:.2f}", "-i", str(first), "-frames:v", "1", "-vf", vf, "-q:v", "3", str(dest))
    return dest


# ---------------------------------------------------------------------------
# the worker's entry point

def _new_part(index: int, plan: dict[str, Any]) -> dict[str, Any]:
    return {"index": index, "title": plan["title"], "status": "todo", "script": None, "video": None,
            "feedback": "", "history": [], "error": None}


def step(long_id: str, progress: Callable[[str], None] = print) -> bool:
    """Do the next unit of work. Returns True when there is more to do right away
    (the caller puts it back in the queue), False when it waits for the owner or is done."""
    data = load(long_id)
    before = llm.snapshot()
    try:
        return _step(data, progress, before)
    except Exception as exc:
        used = llm.since(before)

        def failed(d: dict[str, Any]) -> None:
            _add_usage(d, used)
            d["error"] = str(exc)[:600]
            for p in d["parts"]:
                if p["status"] in ("writing", "rendering"):
                    p["status"] = "failed"
                    p["error"] = str(exc)[:600]
            if d["outline_status"] == "writing":
                d["outline_status"] = "failed"
            d["status"] = "failed"
        update(long_id, failed)
        raise


def _step(data: dict[str, Any], progress: Callable[[str], None], before: dict[str, Any]) -> bool:
    long_id = data["id"]
    if data["outline_status"] in ("todo", "redo", "failed"):
        progress("outline")
        update(long_id, lambda d: d.update(outline_status="writing", status="outline", error=None))
        outline = write_outline(data)
        used = llm.since(before)

        def done(d: dict[str, Any]) -> None:
            _add_usage(d, used)
            if d.get("outline"):
                d["outline_history"].append({"outline": d["outline"], "feedback": d.get("outline_feedback")})
            d["outline"] = outline
            d["outline_feedback"] = ""
            approved = d["auto_approve"] and passes(outline["review"])
            d["outline_status"] = "approved" if approved else "review"
            d["status"] = "parts" if approved else "waiting"
            d["parts"] = [_new_part(i, p) for i, p in enumerate(outline["parts"])] if approved else []
        data = update(long_id, done)
        return data["outline_status"] == "approved"
    if data["outline_status"] != "approved":
        return False

    for part in data["parts"]:
        i = part["index"]
        if part["status"] in ("todo", "redo") or (part["status"] == "failed" and not part.get("script")):
            progress(f"part {i + 1}: writing")
            update(long_id, lambda d: (d["parts"][i].update(status="writing", error=None),
                                       d.update(status="parts", error=None)))
            fresh = load(long_id)
            script = write_part(fresh, i)
            used = llm.since(before)

            def written(d: dict[str, Any]) -> None:
                _add_usage(d, used)
                d["parts"][i].update(script=script, status="scripted")
            update(long_id, written)
            return True
        if part["status"] in ("scripted", "failed"):
            update(long_id, lambda d: (d["parts"][i].update(status="rendering", error=None),
                                       d.update(status="parts", error=None)))
            result = render_part(load(long_id), i, progress)

            def rendered(d: dict[str, Any]) -> None:
                p = d["parts"][i]
                d["voice_chars"] = d.get("voice_chars", 0) + result.pop("voice_chars", 0)
                p.update(result)
                review = (p.get("script") or {}).get("review") or {}
                p["status"] = "approved" if d["auto_approve"] and review and passes(review) else "review"
            update(long_id, rendered)
            return True
    if data["parts"] and all(p["status"] == "approved" for p in data["parts"]):
        if data.get("final"):
            return False
        update(long_id, lambda d: d.update(status="assembling", error=None))
        final = assemble(load(long_id), progress)
        update(long_id, lambda d: d.update(final=final, status="done"))
        return False
    update(long_id, lambda d: d.update(status="waiting" if any(p["status"] == "review" for p in d["parts"]) else d["status"]))
    return False


# ---------------------------------------------------------------------------
# the owner's decisions

BUSY = ("writing", "rendering")


def decide_outline(long_id: str, action: str, feedback: str = "") -> dict[str, Any]:
    def change(d: dict[str, Any]) -> None:
        if d["outline_status"] != "review":
            raise ValueError("The outline is not waiting for a review")
        if action == "approve":
            d["outline_status"] = "approved"
            d["status"] = "parts"
            d["parts"] = [_new_part(i, p) for i, p in enumerate(d["outline"]["parts"])]
        elif action == "redo":
            if not feedback.strip():
                raise ValueError("Say what should change")
            d["outline_status"] = "redo"
            d["outline_feedback"] = feedback.strip()
            d["status"] = "outline"
        else:
            raise ValueError("action must be approve or redo")
    return update(long_id, change)


def decide_part(long_id: str, number: int, action: str, feedback: str = "") -> dict[str, Any]:
    """approve, or redo with feedback: the part is written and rendered again; the old
    version is kept in its history (and its folder) to compare."""
    def change(d: dict[str, Any]) -> None:
        if not 1 <= number <= len(d["parts"]):
            raise ValueError("Unknown part")
        p = d["parts"][number - 1]
        if p["status"] in BUSY:
            raise ValueError("This part is being made right now")
        if action == "approve":
            if not p.get("video"):
                raise ValueError("This part has no video yet")
            p["status"] = "approved"
        elif action == "redo":
            if not feedback.strip():
                raise ValueError("Say what should change")
            version = len(p["history"]) + 1
            folder = part_dir(d["id"], p["index"])
            if folder.exists():
                folder.rename(folder.with_name(f"{folder.name}_v{version}"))
            p["history"].append({"version": version, "script": p.get("script"), "feedback": feedback.strip(),
                                 "video": (f"{folder.name}_v{version}/part.mp4" if p.get("video") else None),
                                 "at": _now()})
            p.update(status="redo", feedback=feedback.strip(), script=None, video=None, error=None)
            d["final"] = None
            d["status"] = "parts"
        elif action == "retry":
            if p["status"] != "failed":
                raise ValueError("Only a failed part can be retried")
            d["status"] = "parts"
        else:
            raise ValueError("action must be approve, redo or retry")
    return update(long_id, change)


def retry(long_id: str) -> dict[str, Any]:
    """After a failure: continue where it stopped."""
    return update(long_id, lambda d: d.update(error=None, status="parts" if d["outline_status"] == "approved" else "outline"))


def summary(data: dict[str, Any]) -> dict[str, Any]:
    """What the dashboard shows in the list."""
    parts = data.get("parts") or []
    return {"id": data["id"], "topic": data["topic"], "book": data["book"], "status": data["status"],
            "title": (data.get("outline") or {}).get("title") or data["topic"],
            "outline_status": data["outline_status"], "error": data.get("error"),
            "parts": [{"n": p["index"] + 1, "title": p["title"], "status": p["status"]} for p in parts],
            "waiting_for_you": (data["outline_status"] == "review") + sum(p["status"] == "review" for p in parts),
            "final": data.get("final"), "cost_usd": round(sum(cost(data).values()), 2), "created_at": data["created_at"],
            "published": data.get("published"), "views": (data.get("analytics") or {}).get("views"),
            "ab_winner": (data.get("ab") or {}).get("winner")}
