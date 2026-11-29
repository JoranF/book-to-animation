"""Step 1: write the script. Own words, original examples, no book quotes."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import assets, cast as cast_mod, clarity as clarity_mod, config, llm, music, plan as plan_mod, stage as stage_mod
from .voice import strip_tags

# The script is written in three steps (see write_script):
# 1. WRITER_SYSTEM on SCRIPT_MODEL: what is said, by whom, and what we see.
# 2. clarity.lint (free) + CHECK_SYSTEM on CHECK_MODEL: a first-time viewer says
#    what they got; a low score or a major problem goes back to the writer
#    (up to CLARITY_ROUNDS times, the clearest version is kept).
# 3. STAGE_SYSTEM on STAGE_MODEL: the 3D stage of every scene (long JSON).
# Splitting keeps the expensive model on the creative part only.

WRITER_SYSTEM = """You write scripts for a YouTube Shorts channel that explains ideas \
from philosophy and psychology books as short animated stories.

Hard rules:
- Explain the IDEA in your own words. Never quote or closely paraphrase the \
book. No sentences from the book, no chapter structure, no character lines \
from the book. Do not mention the book title or authors in the narration.
- This Short covers ONE narrow idea (the episode below). Do not summarise the \
book or touch its other ideas. A viewer who has seen ten other Shorts from \
this series must still find this one new.
- 80 to 105 words of narration in total (about 35 to 45 seconds).
- 8 to 12 scenes. Each scene is ONE line: 1 or 2 short sentences.
- The first sentence is the hook: under 14 words, creates tension or \
curiosity, no greeting, no "did you know".
- End with one question or one line that makes people comment or rewatch.

CLARITY. A viewer scrolling past hears every line ONCE, with no context and \
no rewatch. If they have to think for one second, they swipe. Engagement \
comes from tension and a payoff they actually get, never from being clever.
1. Plan before you write (fill "plan" in the JSON):
   - "idea": the idea in one plain sentence a 12-year-old would get.
   - "situation": ONE concrete everyday moment the viewer has lived (a group \
chat left on read, a job interview, a family dinner, a gym mirror, a missed \
bus...), with a clear person, a clear thing that happens, and what is at \
stake for them.
   - "wrong_belief": what most people think in that moment.
   - "payoff": the idea said straight, using the words of the situation \
("Nobody at the gym is judging your body. They are all busy checking \
their own."), not a riddle, not a pun.
2. The order of the lines: hook (tension) -> the situation, said so clearly \
that a viewer who missed the hook still knows who, where and what happened \
-> the wrong belief, said out loud -> a turn (a question back, a twist, a \
small test) -> the PAYOFF line, near the end -> what it means for the \
viewer, or the closing question.
3. Every line must make sense on its own when heard once:
   - Name things. Instead of "it", "that" or "this" at the start of a line, \
say the thing again ("the text", "your boss", "the gym").
   - Say facts the viewer needs; never leave them to guess (if a second \
person gets the same text, say it is from the same boss).
   - No riddle lines ("Only one of you is awake.", "Which word says fired?"), \
no slang the joke depends on, no inside jokes, no names the viewer has not \
heard, no references to other episodes.
   - Plain spoken English: short common words, short sentences, "you". No \
theory words ({jargon}...); say what they mean instead. One picture per idea, \
no metaphor on top of a metaphor.
4. Stay in the one situation from start to end. No second example, no \
switching to an abstract case or to "in life in general".
5. The payoff line must still make the idea clear to someone who ONLY hears \
that line. Say the idea twice in different words: once as the payoff, once \
for the viewer at the end (or as the closing question).

ENGAGEMENT (keep it, clarity does not mean slow or boring):
- Tension in the first two seconds, a new beat every 3 to 4 seconds, one \
moment of friction or humour, and the answer to the hook only near the end.
- A character line is at most 12 words; a narrator line at most 18. No \
speeches, no "As I said".

{style_rules}

The cast of this book (they appear on screen in """ + config.STYLE_WORDS + """). Only these speakers exist; each has their own voice:
{characters}
Each scene needs:
- "speaker": one of {speakers}.
- "narration": the line, acted by a voice model that follows delivery tags \
in square brackets. Start a line with one tag for the emotion when it helps \
([sighs], [laughs], [curious], [mischievously], [annoyed], [deadpan], \
[softly], [excited]) and put [pause] or [long pause] exactly where a beat of \
silence makes the line land: before a punchline, after a hard question, \
before the last line. When one speaker cuts in on the other, start the \
reply with [jumping in] so it sounds like a real conversation. Use "..." for a trailing-off thought and a dash for a \
cut-off. At most 2 tags per line, none on most narrator lines. Tags are not \
shown in the captions and do not count as words. Everybody talks at a normal \
conversational volume: never shout, scream or whisper, no WORDS IN CAPITALS \
and no "!!" (the emotion comes from the words and the tag, not the volume).
- "image": one sentence saying what we see, so a 3D artist can build it \
from this kit: {kit}. When the situation really needs a concrete thing, place \
or extra (silent) person that is not in the kit (a phone, a classroom, a \
waiter), just name it plainly: it is built once and kept for later episodes. \
Whoever speaks must be in the picture (the narrator speaks over any picture). \
Show the everyday situation and make the idea visible as a simple picture (a \
weight, a door, a path, a tower of papers...). Change the place at least twice.

Return ONLY JSON:
{{"plan": {{"idea": "...", "situation": "...", "wrong_belief": "...", "payoff": "..."}}, \
"idea": "the idea in one plain sentence", \
"title": "YouTube title under 60 chars", "hook": "the first sentence", \
"hook_type": "question|bold_claim|contradiction|story|you_statement", \
"description": "2 sentence YouTube description, may name the book", \
"hashtags": ["#shorts", "..."], \
"music_mood": "one of {moods}", \
"scenes": [{{"speaker": "...", "narration": "...", "image": "..."}}]}}"""

CHECK_SYSTEM = """You test scripts of animated YouTube Shorts on viewers who \
have never heard of the idea. Read the lines as a tired 16-year-old scrolling \
at night who hears each line ONCE, in order, with no pictures. Be strict: if \
you have to think twice, it is not clear. A line that is fun but makes you \
guess what it means is a problem.

First write in your own words what you understood, before you judge. Then \
judge every line: does it make sense the first time, on its own, after the \
lines before it?

Answer in JSON only:
{"understood": "the idea in your own words, one sentence, as the viewer \
would say it to a friend",
"situation": "who it was about and what happened, in one sentence",
"score": 1-10 (10 = every viewer gets the idea and the example at first \
listen; 8 = clear, tiny weak spots only; 6 = they get the gist but stumble \
twice; 4 or less = most would be lost),
"problems": [{"line": N, "severity": "major" or "minor", "problem": "what \
is confusing and why, and what the line should say instead"}]
(empty when clear). "major" = a viewer misses or misreads the idea or the \
situation here (a riddle at the key moment, a missing step between two \
lines, a payoff that needs decoding, an unclear "it"/"that", a theory word, \
a second example, a joke that needs context). "minor" = it slows them down \
but they still follow.}"""

STAGE_SYSTEM = """You are the 3D layout artist of an animated YouTube Shorts \
channel in """ + config.STYLE_WORDS + """. The script is finished: you \
build the stage of every scene from a fixed kit. Never change a line.

The characters of this book (the cast is fixed: never put a recurring \
character from another book, such as the youth or the philosopher, in a scene \
unless they are listed here):
{characters}

{guide}

{library}

NEW ASSETS: when a scene really needs a thing, a place or an extra person that is not in the kit or the library above, give it a short snake_case name, use that name like any other (as a prop "type", a "set" or an actor "who"), and describe it once in "new_assets": [{{"kind": "prop"|"set"|"character", "name": "smartphone", "description": "a black smartphone with a glowing blue screen", "tags": ["phone", "mobile", "screen"]}}]. It is modelled for you in the same style and saved, so every later episode reuses it. At most {max_new} new assets; prefer the kit and the library. A new prop stands on the floor at its "pos" [x, y] (optional "z" to put it on a desk, "scale", "turn" degrees). A new character moves like everyone else but does not speak; the book's cast is fixed and never remade.

To keep it short: when a scene uses the same set and the same props as the \
scene before, write "props": "same" instead of repeating them.
Use the "image" of each scene as the brief. The speaker of a scene must be \
an actor in it, unless the speaker is the narrator. Roughly 2.5 spoken words \
per second, so "at" times fit the line.

Return ONLY JSON: {{"stages": [STAGE for scene 1, STAGE for scene 2, ...], \
"new_assets": [...] (leave it out when nothing new is needed)}} with \
exactly one stage per scene, in order."""

def kit_summary(book: dict[str, Any] | None = None) -> str:
    cast = ", ".join(c.get("name", k) for k, c in cast_mod.characters(book or {}).items()) or "the youth, the philosopher"
    return ("places: " + ", ".join(stage_mod.SETS) + f"; people: {cast}, a father, "
            "faceless grey people; things: " + ", ".join(stage_mod.PROPS) + "; the people can " +
            ", ".join(a.replace("_", " ") for a in stage_mod.ACTIONS))


KIT_SUMMARY = kit_summary()

# Examples for the writer of theory words to avoid (the full list is in clarity.py).
JARGON_EXAMPLES = '"teleology", "inferiority complex", "ego", "dichotomy of control", "virtue", "judgment"'


def allowed_speakers(script: dict[str, Any], book: dict[str, Any] | None = None) -> list[str]:
    if book is not None:
        return cast_mod.speakers(book)
    return list(script.get("voices") or config.SPEAKERS)


def _extract_json(text: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("The model did not return JSON")
    return json.loads(match.group(0))


def validate(script: dict[str, Any], book: dict[str, Any]) -> dict[str, Any]:
    scenes = script.get("scenes") or []
    speakers = allowed_speakers(script, book)
    script["voices"] = cast_mod.voices(book)       # the voice of every speaker of this book
    script["style"] = cast_mod.style(book)
    if not 5 <= len(scenes) <= 16:
        raise ValueError(f"Expected 5-16 scenes, got {len(scenes)}")
    for number, scene in enumerate(scenes, 1):
        spoken = str(scene.get("voice_text") or scene.get("narration") or "").strip()
        if not strip_tags(spoken):
            raise ValueError(f"Scene {number} is missing 'narration'")
        scene["voice_text"] = spoken                 # with [tags], for the voice
        scene["narration"] = strip_tags(spoken)      # clean, for captions and timing
        if scene.get("speaker") not in speakers:
            scene["speaker"] = "narrator"
        _validate_shots(scene, number)
        try:
            scene["stage"] = stage_mod.validate(scene.get("stage") or dict(stage_mod.DEFAULT))
        except ValueError as exc:
            raise ValueError(f"Scene {number} stage: {exc}") from exc
        for stage in [scene["stage"]] + [shot["stage"] for shot in scene.get("shots", [])[1:]]:
            for actor in stage["actors"]:           # the speaker's mouth moves
                if actor["who"] == scene["speaker"]:
                    actor["talking"] = True
    words = sum(len(s["narration"].split()) for s in scenes)
    if not 60 <= words <= 160:
        raise ValueError(f"Narration has {words} words, expected 60-160")
    script.setdefault("hook", scenes[0]["narration"])
    script.setdefault("title", script["hook"][:60])
    script.setdefault("hook_type", "unknown")
    script.setdefault("description", "")
    script.setdefault("hashtags", ["#shorts"])
    if script.get("music_mood") not in music.MOODS:
        script.pop("music_mood", None)            # the editor picks one
    return script


MAX_SHOTS = 5          # camera cuts inside one line (story mode)


def _validate_shots(scene: dict[str, Any], number: int) -> None:
    """Story mode: one line may be cut into several shots, each starting on a
    word of the line ("at_word", counted from 0). The first shot is the scene's
    own stage, so a scene without "shots" works exactly as before."""
    shots = scene.get("shots")
    if not shots:
        scene.pop("shots", None)
        return
    if not isinstance(shots, list) or not 1 <= len(shots) <= MAX_SHOTS:
        raise ValueError(f"Scene {number}: 'shots' must be a list of 1 to {MAX_SHOTS} shots")
    count = len(scene["narration"].split())
    last = -1
    for k, shot in enumerate(shots, 1):
        if not isinstance(shot, dict):
            raise ValueError(f"Scene {number} shot {k} must be an object")
        at = 0 if k == 1 else shot.get("at_word")
        if not isinstance(at, int) or isinstance(at, bool) or not last < at < count:
            raise ValueError(f"Scene {number} shot {k}: 'at_word' must be a word number after the "
                             f"previous shot and below {count}")
        shot["at_word"], last = at, at
        try:
            shot["stage"] = stage_mod.validate(shot.get("stage") or scene.get("stage") or dict(stage_mod.DEFAULT))
        except ValueError as exc:
            raise ValueError(f"Scene {number} shot {k} stage: {exc}") from exc
    scene["stage"] = shots[0]["stage"]


def validate_dialogue(script: dict[str, Any], book: dict[str, Any] | None = None) -> dict[str, Any]:
    """Check the writer's part (lines, speakers) before anything is staged."""
    scenes = script.get("scenes") or []
    speakers = allowed_speakers(script, book)
    if not 5 <= len(scenes) <= 16:
        raise ValueError(f"Expected 8-12 scenes, got {len(scenes)}")
    for number, scene in enumerate(scenes, 1):
        if not strip_tags(str(scene.get("voice_text") or scene.get("narration") or "")):
            raise ValueError(f"Scene {number} is missing 'narration'")
        if not scene.get("speaker"):
            scene["speaker"] = "narrator"
        if scene["speaker"] not in speakers:
            raise ValueError(f"Scene {number}: '{scene['speaker']}' is not in this book's cast; "
                             f"the speaker must be one of {speakers}")
    words = sum(len(strip_tags(str(s.get("voice_text") or s.get("narration"))).split()) for s in scenes)
    if not 60 <= words <= 135:
        raise ValueError(f"Narration has {words} words, expected 80-105")
    return script


def _ask_json(system: str, messages: list[dict[str, Any]], check, *, model: str, effort: str,
              step: str, max_tokens: int = 16000, tries: int = 3) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Ask until the answer parses and passes `check`. Returns the result and the conversation."""
    error: Exception | None = None
    for _ in range(tries):
        text = llm.ask(system, messages, max_tokens, model=model, effort=effort, step=step)
        try:
            result = check(_extract_json(text))
            return result, messages + [{"role": "assistant", "content": text}]
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            error = exc
            messages = messages + [{"role": "assistant", "content": text or "(empty)"},
                                   {"role": "user", "content": f"Invalid: {exc}. Return the corrected JSON only."}]
    raise RuntimeError(f"Could not get a valid {step}: {error}")


def _lines(script: dict[str, Any]) -> str:
    return "\n".join(f"{i}. {s.get('speaker')}: {strip_tags(str(s.get('voice_text') or s.get('narration')))}"
                     for i, s in enumerate(script["scenes"], 1))


def check_clarity(script: dict[str, Any]) -> dict[str, Any]:
    """A first-time viewer rates how clear the lines are: score 1-10 and the
    problems per line, each "major" (the idea or the situation gets lost) or "minor"."""
    def check(data: dict[str, Any]) -> dict[str, Any]:
        score = data.get("score")
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            raise ValueError("'score' must be a number from 1 to 10")
        problems = data.get("problems") or []
        if not isinstance(problems, list):
            raise ValueError("'problems' must be a list")
        out = []
        for p in problems[:10]:
            if isinstance(p, dict):
                line = p.get("line") if isinstance(p.get("line"), int) else None
                out.append({"line": line, "severity": "major" if p.get("severity") == "major" else "minor",
                            "problem": str(p.get("problem") or "")})
            else:                      # an older answer: a plain string per problem
                text = str(p)
                match = re.match(r"\s*line\s+(\d+)\s*:\s*(.*)", text, re.I)
                out.append({"line": int(match.group(1)) if match else None, "severity": "minor",
                            "problem": match.group(2) if match else text})
        return {"score": max(1, min(int(round(score)), 10)), "understood": str(data.get("understood") or ""),
                "situation": str(data.get("situation") or ""), "problems": out}

    user = f"The lines of the Short, in order:\n{_lines(script)}"
    result, _ = _ask_json(CHECK_SYSTEM, [{"role": "user", "content": user}], check,
                          model=config.CHECK_MODEL, effort=config.CHECK_EFFORT, step="clarity",
                          max_tokens=4000, tries=2)
    return result


def needs_fix(clarity: dict[str, Any], lint: list[dict[str, Any]]) -> bool:
    """Rewrite when the score is under CLARITY_MIN, or when the viewer or the free
    checks found a major problem (a 7 with a riddle at the payoff is not good enough)."""
    majors = [p for p in clarity.get("problems", []) + lint if p.get("severity") == "major"]
    return clarity["score"] < config.CLARITY_MIN or bool(majors)


def _fix_request(script: dict[str, Any], clarity: dict[str, Any], lint: list[dict[str, Any]]) -> str:
    idea = (script.get("plan") or {}).get("idea") or script.get("idea") or ""
    problems = clarity_mod.as_text(clarity.get("problems", [])) + clarity_mod.as_text(lint)
    return ("A test viewer heard these lines once.\n"
            f"You wanted them to get: \"{idea}\"\n"
            f"They understood: \"{clarity['understood']}\" (about: \"{clarity.get('situation', '')}\"), "
            f"clarity {clarity['score']}/10.\n"
            "What went wrong, line by line:\n" + "\n".join(f"- {p}" for p in problems) +
            "\nRewrite the lines so this viewer gets the idea and the situation at first listen. Fix every major "
            "problem; replace a riddle with the plain statement. Keep what works: the hook, the cast, the tension "
            "and the humour, and every rule. Return the full JSON only.")


def stage_scenes(script: dict[str, Any], book: dict[str, Any]) -> dict[str, Any]:
    """Build the 3D stage of every scene that has none yet (on STAGE_MODEL)."""
    scenes = script["scenes"]
    if all(isinstance(s.get("stage"), dict) for s in scenes):
        return script                                # hand-made, or already staged
    characters = cast_mod.looks(book)
    own_cast = set(cast_mod.characters(book))
    brief = [{"scene": i, "speaker": s["speaker"], "line": strip_tags(str(s.get("voice_text") or s["narration"])),
              "words": len(strip_tags(str(s.get("voice_text") or s["narration"])).split()), "image": s.get("image", "")}
             for i, s in enumerate(scenes, 1)]

    made: list[dict[str, Any]] = []

    def check(data: dict[str, Any]) -> list[dict[str, Any]]:
        stages = data.get("stages")
        if not isinstance(stages, list) or len(stages) != len(scenes):
            raise ValueError(f"'stages' must be a list of exactly {len(scenes)} stages")
        renames = ensure_assets(data.get("new_assets"), made, script.get("id"))
        for stage in stages:
            if isinstance(stage, dict):
                rename_assets(stage, renames)
        library = assets.known()
        out: list[dict[str, Any]] = []
        for number, (stage, scene) in enumerate(zip(stages, scenes), 1):
            if isinstance(stage, dict) and stage.get("props") == "same":
                if not out or out[-1]["set"] != stage.get("set"):
                    raise ValueError(f"Scene {number}: \"props\": \"same\" needs the same set as the scene before")
                stage["props"] = json.loads(json.dumps(out[-1]["props"]))
            try:
                stage = stage_mod.validate(stage, library)
            except ValueError as exc:
                raise ValueError(f"Scene {number} stage: {exc}") from exc
            for actor in stage["actors"]:
                if actor["who"] not in own_cast and _recurring(actor["who"]):
                    raise ValueError(f"Scene {number}: '{actor['who']}' is a recurring character of another book; "
                                     f"this book's cast is {sorted(own_cast)} (or a silent extra)")
            if scene["speaker"] != "narrator" and scene["speaker"] not in {a["who"] for a in stage["actors"]}:
                raise ValueError(f"Scene {number}: the speaker '{scene['speaker']}' must be an actor in the stage")
            out.append(stage)
        return out

    system = STAGE_SYSTEM.format(characters=characters, guide=stage_mod.GUIDE, library=assets.library_guide(),
                                 max_new=max(config.ASSET_MAX_NEW, 0))
    user = f"The scenes (JSON):\n{json.dumps(brief, ensure_ascii=False)}"
    stages, _ = _ask_json(system, [{"role": "user", "content": user}], check,
                          model=config.STAGE_MODEL, effort=config.STAGE_EFFORT, step="staging", max_tokens=32000)
    for scene, stage in zip(scenes, stages):
        scene["stage"] = stage
    if made:
        script["assets_made"] = made
    return script


def _recurring(name: str) -> bool:
    """A locked character: the youth, the philosopher or another book's cast."""
    asset = assets.get("character", name)
    return bool(asset and asset.get("locked"))


def ensure_assets(new: Any, made: list[dict[str, Any]], short_id: str | None = None) -> dict[str, str]:
    """Reuse or make every asset in the stager's "new_assets". Returns
    {name the stager used: name in the library} for the ones that already
    existed under another name."""
    if not new:
        return {}
    if not isinstance(new, list):
        raise ValueError("'new_assets' must be a list")
    limit = max(config.ASSET_MAX_NEW, 0)
    renames: dict[str, str] = {}
    fresh = 0
    for item in new:
        if not isinstance(item, dict) or item.get("kind") not in assets.KINDS or not assets.slug(item.get("name")):
            raise ValueError('every new asset needs "kind" (prop, set or character) and a "name"')
        raw, name = str(item["name"]), assets.slug(item["name"])
        hit = assets.find(item["kind"], name, str(item.get("description", "")), item.get("tags"))
        if not hit:
            if fresh >= limit:
                raise ValueError(f"at most {limit} new assets per Short; build '{name}' from the kit or the "
                                 "library instead" if limit else f"'{name}' is not in the kit or the library; "
                                 "new assets are turned off, use what is there")
            fresh += 1
        try:
            asset, now = assets.ensure(item["kind"], name, str(item.get("description", "")), item.get("tags"), short_id)
        except RuntimeError as exc:
            raise ValueError(f"the {item['kind']} '{name}' could not be made ({exc}); use the kit instead") from exc
        if now:
            made.append({"kind": asset["kind"], "name": asset["name"], "description": asset["description"]})
        for alias in {raw, name}:
            if alias != asset["name"]:
                renames[alias] = asset["name"]
    return renames


def rename_assets(stage: dict[str, Any], renames: dict[str, str]) -> None:
    """Point a stage at the library names (and accept "Smart Phone" for smart_phone)."""
    def fix(value: Any) -> Any:
        if isinstance(value, str):
            return renames.get(value, renames.get(assets.slug(value), value))
        return value
    stage["set"] = fix(stage.get("set"))
    for prop in stage.get("props") or []:
        if isinstance(prop, dict):
            prop["type"] = fix(prop.get("type"))
    for actor in stage.get("actors") or []:
        if isinstance(actor, dict):
            actor["who"] = fix(actor.get("who"))
            if isinstance(actor.get("look_at"), str):
                actor["look_at"] = fix(actor["look_at"])
    if isinstance(stage.get("camera"), dict) and isinstance(stage["camera"].get("focus"), str):
        stage["camera"]["focus"] = fix(stage["camera"]["focus"])


def write_script(book: dict[str, Any], episode: dict[str, Any], learnings: str = "",
                 avoid: list[str] | None = None, trends_brief: str = "",
                 previous: dict[str, Any] | None = None, feedback: str = "") -> dict[str, Any]:
    """Write the script for one episode (see plan.py for what an episode is):
    the lines (in the book's own style and cast, see cast.py), a clarity check
    with free checks and a test viewer (up to CLARITY_ROUNDS rewrites), then the staging."""
    fmt = episode.get("format") if episode.get("format") in plan_mod.FORMATS else "reframe"
    user = (
        f"Book: {book['title']} ({book.get('school', '')}).\n"
        f"What the book is about (background only): {book['summary']}\n\n"
        f"Episode: {episode['title']}\n"
    )
    if episode.get("chapter"):
        user += f"Part of the book: {episode['chapter']}\n"
    if episode.get("angle"):
        user += f"The one idea and angle: {episode['angle']}\n"
    if episode.get("hook"):
        user += f"Planned hook (keep it or make it sharper): {episode['hook']}\n"
    user += f"Format \"{fmt}\": {plan_mod.format_text(fmt, cast_mod.style(book))}\n"
    if avoid:
        user += ("\nHooks of Shorts we already made. Yours must sound and be built "
                 "differently, with a different example and opening scene:\n"
                 + "\n".join(f"- {h}" for h in avoid) + "\n")
    if learnings:
        user += (
            "\nWhat worked and did not work on this channel so far "
            f"(use it):\n{learnings}\n"
        )
    if trends_brief:
        user += (
            "\nWhat is working in this niche on Shorts and TikTok right now (research "
            "from the last weeks). Use what fits this one idea; never copy a hook or "
            f"a title:\n{trends_brief}\n"
        )
    if previous and feedback:
        old = {k: previous.get(k) for k in ("title", "hook", "hook_type", "description", "hashtags", "music_mood")}
        old["scenes"] = [{"speaker": sc.get("speaker"), "narration": sc.get("voice_text") or sc.get("narration"),
                          "image": sc.get("image")} for sc in previous.get("scenes") or []]
        user += (
            "\nThis is a REDO. The earlier version of this Short (JSON):\n"
            f"{json.dumps(old, ensure_ascii=False)}\n\n"
            f"The channel owner watched it and wants this changed:\n{feedback.strip()}\n"
            "Write a new version that does what the feedback asks. Keep what the feedback does "
            "not mention when it worked; every hard rule above still applies.\n"
        )
    system = WRITER_SYSTEM.format(characters=cast_mod.describe(book), style_rules=cast_mod.style_rules(book),
                                  speakers=", ".join(f'"{k}"' for k in cast_mod.speakers(book)),
                                  kit=kit_summary(book), jargon=JARGON_EXAMPLES, moods="|".join(music.MOODS))
    check = lambda data: validate_dialogue(data, book)  # noqa: E731
    script, convo = _ask_json(system, [{"role": "user", "content": user}], check,
                              model=config.SCRIPT_MODEL, effort=config.SCRIPT_EFFORT, step="script")

    if config.CLARITY_MIN > 0:
        try:
            script = improve_clarity(script, book, system, convo)
        except RuntimeError as exc:      # the check is a safety net, never a reason to stop
            print(f"[script] clarity check skipped: {exc}")
    cast_mod.ensure_assets(book)         # the book's recurring characters exist and are locked
    return validate(stage_scenes(script, book), book)


def improve_clarity(script: dict[str, Any], book: dict[str, Any], system: str,
                    convo: list[dict[str, Any]]) -> dict[str, Any]:
    """Test the lines on a first-time viewer; rewrite up to CLARITY_ROUNDS times and
    keep the clearest version."""
    lint = clarity_mod.lint(script, book)
    clarity = check_clarity(script)
    first = clarity["score"]
    best = (clarity["score"], script, clarity, lint)
    rounds = 0
    check = lambda data: validate_dialogue(data, book)  # noqa: E731
    while needs_fix(clarity, lint) and rounds < max(config.CLARITY_ROUNDS, 0):
        rounds += 1
        convo = convo + [{"role": "user", "content": _fix_request(script, clarity, lint)}]
        script, convo = _ask_json(system, convo, check, model=config.SCRIPT_MODEL, effort="medium",
                                  step="script_fix")
        lint = clarity_mod.lint(script, book)
        clarity = check_clarity(script)
        if clarity["score"] >= best[0]:
            best = (clarity["score"], script, clarity, lint)
    _, script, clarity, lint = best
    script["clarity"] = {**clarity, "lint": clarity_mod.as_text(lint)}
    if rounds:
        script["clarity"].update(before=first, rounds=rounds)
    return script


def load_book(slug: str) -> dict[str, Any]:
    path = config.BOOKS_DIR / slug / "book.json"
    if not path.exists():
        raise FileNotFoundError(f"Unknown book '{slug}' (no {path})")
    return json.loads(path.read_text())


def load_learnings() -> str:
    """The owner's notes, the numbers of posted Shorts and Claude's playbook (see learn.py)."""
    from . import learn, pipeline
    return learn.text(pipeline.list_shorts())
