"""Book + idea in, finished Short out. Every step is cached in the job folder,
so a failed run continues where it stopped."""
from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import abtest, config, llm, overlay as overlay_mod, plan as plan_mod, render, script as script_mod, sfx, trends, visuals, voice as voice_mod


def shorts_dir() -> Path:
    return config.DATA_DIR / "shorts"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "short"


def _load(path: Path) -> Any:
    return json.loads(path.read_text()) if path.exists() else None


def _save(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))


def new_id(topic: str) -> str:
    return f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{_slug(topic)}-{uuid.uuid4().hex[:4]}"


def voice_chars(script: dict[str, Any], model: str | None = None) -> int:
    """Characters sent to the voice model (the acting model also reads the [tags])."""
    acting = voice_mod.acts(model or config.ELEVENLABS_MODEL)
    return sum(len(((s.get("voice_text") if acting else None) or s["narration"]).strip()) for s in script["scenes"])


def voice_credits(script: dict[str, Any], model: str | None = None) -> int:
    """ElevenLabs credits a Short uses: characters times the model's credits per character."""
    model = model or config.ELEVENLABS_MODEL
    return round(voice_chars(script, model) * config.ELEVENLABS_MODELS.get(model, ("", 1.0))[1])


def cost_breakdown(script: dict[str, Any], llm_used: dict[str, Any] | None, voice_backend: str,
                   tokens: dict[str, int] | None = None, voice_model: str | None = None) -> dict[str, float]:
    """USD per step. Pictures, music and sound are made on our own server, so only
    Claude (per step and model) and ElevenLabs cost money."""
    p = config.PRICES
    out = {step: round(usd, 4) for step, usd in llm.cost(llm_used or {}).items()}
    if not llm_used and tokens:          # Shorts from before the split: one model, totals only
        p_in, p_out = config.model_price(config.SCRIPT_MODEL)
        out["script"] = round((tokens.get("input_tokens", 0) * p_in + tokens.get("output_tokens", 0) * p_out) / 1e6, 4)
    if voice_backend == "elevenlabs":
        out["voice"] = round(voice_credits(script, voice_model) / 1000 * p["tts_per_1k_chars"], 4)
    return out


def estimate_cost(script: dict[str, Any], tokens: dict[str, int] | None, voice_backend: str,
                  llm_used: dict[str, Any] | None = None, voice_model: str | None = None) -> float:
    return round(sum(cost_breakdown(script, llm_used, voice_backend, tokens, voice_model).values()), 2)


def previous_part(book_slug: str, episode_id: str, shorts: list[dict[str, Any]] | None = None) -> str:
    """The lines of the newest made Short of an earlier part of a story series,
    so the next part can go on from there (empty when it was not made yet)."""
    for meta in shorts if shorts is not None else list_shorts():
        if meta.get("book") == book_slug and meta.get("episode") == episode_id:
            script = _load(shorts_dir() / meta["id"] / "script.json") or {}
            return " ".join(s.get("narration", "") for s in script.get("scenes") or [])
    return ""


def made_episodes(book_slug: str) -> set[str]:
    return {m["episode"] for m in list_shorts() if m.get("book") == book_slug and m.get("episode")}


def make_short(book_slug: str, topic: str = "", idea: str = "", short_id: str | None = None,
               script: dict[str, Any] | None = None,
               progress: Callable[[str], None] = print,
               episode_id: str | None = None, redo_of: str | None = None,
               feedback: str = "", fmt: str | None = None) -> dict[str, Any]:
    """Make one Short: from an episode of the plan ("next" = first one not made
    yet), or from a free topic and idea. With redo_of + feedback: a new version
    of an earlier Short, its script rewritten with the owner's feedback."""
    previous = _load(shorts_dir() / Path(redo_of).name / "script.json") if redo_of else None
    book = script_mod.load_book(book_slug)
    earlier = list_shorts()
    job = shorts_dir() / short_id if short_id else None
    state = (job and _load(job / "state.json")) or {"tokens": None, "voice": None, "episode": None}
    if state.get("episode"):                       # continuing an earlier run
        episode = state["episode"]
    elif episode_id == "next":
        episode = plan_mod.next_episode(book_slug, made_episodes(book_slug), trends.episode_scores(book_slug))
    elif episode_id:
        episode = plan_mod.find_episode(book_slug, episode_id)
    elif topic:
        episode = plan_mod.adhoc_episode(topic, idea, len(earlier), fmt)
    else:
        raise ValueError("Give an episode or a topic")
    if episode.get("continues") and not episode.get("previously"):
        episode = {**episode, "previously": previous_part(book_slug, episode["continues"], earlier)}
    state["episode"] = episode
    topic = episode["title"]
    short_id = short_id or new_id(f"{episode['id']}-{topic}" if episode["id"] else topic)
    job = shorts_dir() / short_id
    job.mkdir(parents=True, exist_ok=True)
    started = time.time()

    progress("script")
    script = script or _load(job / "script.json")
    example = config.BOOKS_DIR / book_slug / "examples" / f"{episode['id']}.json"
    if script is None and example.exists() and not redo_of:
        script = _load(example)     # hand-checked script for this exact episode
    if script is None:
        before, before_steps = dict(llm.usage), llm.snapshot()
        avoid = [m["hook"] for m in earlier[:15] if m.get("hook") and m["id"] != redo_of]
        trend = trends.latest(book_slug)
        state["trend_brief"] = trend["date"] if trend else None
        script = script_mod.write_script(book, episode, script_mod.load_learnings(), avoid,
                                         trends.prompt_text(trend), previous=previous, feedback=feedback)
        state["tokens"] = {k: llm.usage[k] - before[k] for k in before}
        state["llm"] = llm.since(before_steps)
    script = script_mod.validate(script, book)
    _save(job / "script.json", script)
    _save(job / "state.json", state)

    progress("voice")
    words = _load(job / "words.json")
    voice = next(iter(job.glob("voice.*")), None)
    if not (words and voice):
        voice, words, state["voice"] = voice_mod.make_voice(script, job, render.duration)
        state["voice_model"] = voice_mod.used_model.get("name")
        _save(job / "words.json", words)
    _save(job / "state.json", state)
    total = render.duration(voice) + config.TAIL_SECONDS
    times = voice_mod.scene_times(script, words, total)
    # story mode: lines cut into several shots become one scene per shot
    line_times = times
    shot_script, times = voice_mod.expand_shots(script, words, times)

    progress("visuals")
    if not state.get("art_style"):             # A/B test of the art style (abtest.py)
        original = _load(shorts_dir() / Path(redo_of).name / "meta.json") if redo_of else None
        state["art_style"] = (original or {}).get("art_style") or abtest.choose(earlier)
        _save(job / "state.json", state)
    art_style = state["art_style"]
    before_steps = llm.snapshot()
    scenes = visuals.make_visuals(shot_script, times, job, words, art_style=art_style)
    script["assets_used"] = shot_script.get("assets_used")
    rebuilt = llm.since(before_steps)          # assets marked for rebuild were made again
    if rebuilt:
        merged = json.loads(json.dumps(state.get("llm") or {}))
        for step, per in rebuilt.items():
            for model, tok in per.items():
                into = merged.setdefault(step, {}).setdefault(model, {"input_tokens": 0, "output_tokens": 0})
                for key, value in tok.items():
                    into[key] = into.get(key, 0) + value
        state["llm"] = merged
        _save(job / "state.json", state)
    music, music_info = visuals.make_music(job, total, short_id, script.get("music_mood"))
    effects, sfx_used = sfx.make_track(shot_script, times, total, job / "sfx.wav", short_id, words)

    progress("render")
    if not state.get("overlay"):               # A/B test: FFmpeg captions vs Remotion overlay (overlay.py)
        state["overlay"] = overlay_mod.choose(earlier)
        _save(job / "state.json", state)
    used_overlay, overlay_error = state["overlay"], None
    if used_overlay == "remotion":
        try:
            base = render.render(scenes, times, voice, words, music, job / "work", job / "work" / "base.mp4",
                                 sfx=effects, style=art_style, captions_on=False)
            video = overlay_mod.render(base, overlay_mod.props(script, words, line_times, total, episode),
                                       job / "work", job / "short.mp4")
        except Exception as exc:  # noqa: BLE001 - never lose a Short over the overlay
            used_overlay, overlay_error = "ffmpeg", str(exc)[-500:]
    if used_overlay == "ffmpeg":
        video = render.render(scenes, times, voice, words, music, job / "work", job / "short.mp4",
                              sfx=effects, style=art_style)
    render.thumbnail(video, job / "thumb.jpg")

    meta = {
        "id": short_id,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "book": book_slug,
        "episode": episode["id"],
        "chapter": episode.get("chapter"),
        "format": episode.get("format"),
        # story series: which part this is (the Studio shows "Story · part 1 of 2")
        "part": episode.get("part"),
        "parts": episode.get("parts"),
        "topic": topic,
        "idea": idea or episode.get("angle") or "",
        "title": script["title"],
        "hook": script["hook"],
        "hook_type": script.get("hook_type"),
        "description": script.get("description"),
        "hashtags": script.get("hashtags"),
        "language": "en",
        "duration_seconds": round(total, 1),
        # where each scene starts and ends (s), so drop-off points can be traced back to a scene
        "scene_times": [[round(a, 2), round(b, 2)] for a, b in line_times],
        # story mode: every camera cut (a line can have several shots)
        "shot_times": [[round(a, 2), round(b, 2)] for a, b in times],
        "word_count": len(voice_mod.narration_text(script).split()),
        "scene_count": len(scenes),
        "sets": [s.get("stage", {}).get("set") for s in shot_script["scenes"]],
        "shot_count": len(shot_script["scenes"]),
        # the asset library: what was made new for this Short, and every
        # generated asset it used with its version (see b2a/assets.py)
        "assets_made": script.get("assets_made") or [],
        "assets_used": script.get("assets_used") or {},
        "voice": (f"elevenlabs:{state.get('voice_model') or config.ELEVENLABS_MODEL}" if state["voice"] == "elevenlabs"
                  else f"piper:{Path(config.PIPER_MODEL).stem}#{config.PIPER_SPEAKER}"),
        "voice_credits": (voice_credits(script, state.get("voice_model"))
                          if state["voice"] == "elevenlabs" else 0),
        "speakers": sorted({voice_mod.speaker_of(s, script) for s in script["scenes"]}),
        "style": script.get("style"),
        "visuals": "blender",
        "art_style": art_style,     # A/B test: remaster, classic or flat2d (abtest.py)
        "overlay": used_overlay,    # A/B test: ffmpeg captions vs remotion overlay (overlay.py)
        "overlay_error": overlay_error,
        # creative choices, so the analytics loop can compare them later
        "music": music_info,
        "sfx": sorted(set(sfx_used)),
        "sfx_source": sfx.backend() if sfx_used else None,
        "trend_brief": state.get("trend_brief"),
        "redo_of": redo_of,
        "feedback": feedback or None,
        "script_model": config.SCRIPT_MODEL if state.get("tokens") else "manual",
        "script_tokens": state.get("tokens"),
        # tokens per step (script, script_fix, clarity, staging) and model
        "llm_usage": state.get("llm"),
        "clarity": script.get("clarity"),
        "idea_sentence": script.get("idea"),
        "cost_breakdown_usd": cost_breakdown(script, state.get("llm"), state["voice"] or "piper", state.get("tokens"),
                                             state.get("voice_model")),
        "estimated_cost_usd": estimate_cost(script, state.get("tokens"), state["voice"] or "piper", state.get("llm"),
                                            state.get("voice_model")),
        "render_seconds": round(time.time() - started),
        "files": {"video": "short.mp4", "thumbnail": "thumb.jpg", "script": "script.json"},
        # Filled in later by the upload + analytics steps (feedback loop).
        "youtube": {"video_id": None, "published_at": None},
        "analytics": {"views": None, "avg_view_percentage": None, "likes": None,
                      "comments": None, "subscribers_gained": None, "updated_at": None},
    }
    _save(job / "meta.json", meta)
    progress("done")
    return meta


def list_shorts() -> list[dict[str, Any]]:
    metas = [_load(p) for p in sorted(shorts_dir().glob("*/meta.json"), reverse=True)]
    return [m for m in metas if m]
