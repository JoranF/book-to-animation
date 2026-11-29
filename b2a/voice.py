"""Step 2: voiceover with one consistent voice, plus word timings.

Two ways to get a voice:
- "elevenlabs": ElevenLabs with your own ELEVENLABS_API_KEY. Best quality, and
  the narrator, the philosopher and the youth each get their own voice.
- "piper": a free voice that runs on our own server. No key, no cost.
TTS_BACKEND=auto (default) picks the best one that has a key and falls back to
piper when a paid voice is not available.

A scene says who speaks with "speaker": the narrator (default) or one of the
book's characters. The script carries "voices" ({speaker: {"elevenlabs": id,
"piper": n}}, see cast.py), so every book can have its own cast and voices.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

import requests

from . import config

Word = dict[str, Any]  # {"text": str, "start": float, "end": float}


def narration_text(script: dict[str, Any]) -> str:
    return " ".join(s["narration"].strip() for s in script["scenes"])


def words_from_characters(chars: list[str], starts: list[float], ends: list[float]) -> list[Word]:
    """Group character-level timings into words."""
    words: list[Word] = []
    current: Word | None = None
    for ch, start, end in zip(chars, starts, ends):
        if ch.isspace():
            current = None
            continue
        if current is None:
            current = {"text": ch, "start": float(start), "end": float(end)}
            words.append(current)
        else:
            current["text"] += ch
            current["end"] = float(end)
    return words


def parse_timestamps(raw: Any) -> list[Word]:
    """Accept the shapes ElevenLabs returns for timestamps."""
    if not raw:
        return []
    if isinstance(raw, dict):
        raw = [raw]
    words: list[Word] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        item = item.get("alignment") or item
        if "characters" in item:
            words += words_from_characters(
                item["characters"],
                item.get("character_start_times_seconds") or item.get("start_times") or [],
                item.get("character_end_times_seconds") or item.get("end_times") or [],
            )
        elif "start" in item and "end" in item:
            text = str(item.get("text") or item.get("word") or "").strip()
            if text and item.get("type", "word") == "word":
                words.append({"text": text, "start": float(item["start"]), "end": float(item["end"])})
    return words


def even_timings(text: str, duration: float, offset: float = 0.0) -> list[Word]:
    """Spread words over a stretch of audio by their length."""
    tokens = text.split()
    total = sum(len(t) + 1 for t in tokens) or 1
    words, cursor = [], offset
    for token in tokens:
        span = duration * (len(token) + 1) / total
        words.append({"text": token, "start": cursor, "end": cursor + span})
        cursor += span
    return words


def align_to_script(script_text: str, timed: list[Word]) -> list[Word]:
    """Use the script's own spelling when the word counts line up."""
    tokens = script_text.split()
    if len(tokens) == len(timed):
        return [{**w, "text": t} for t, w in zip(tokens, timed)]
    return timed


def scene_times(script: dict[str, Any], words: list[Word], total: float) -> list[tuple[float, float]]:
    """Start and end of every scene, cut on the first word of its narration."""
    counts = [len(s["narration"].split()) for s in script["scenes"]]
    scale = len(words) / max(sum(counts), 1)
    starts, index = [], 0
    for count in counts:
        pos = min(int(round(index * scale)), len(words) - 1)
        starts.append(0.0 if index == 0 else max(words[pos]["start"] - 0.08, 0.0))
        index += count
    return [(s, (starts[i + 1] if i + 1 < len(starts) else total)) for i, s in enumerate(starts)]


def expand_shots(script: dict[str, Any], words: list[Word],
                 times: list[tuple[float, float]]) -> tuple[dict[str, Any], list[tuple[float, float]]]:
    """Story mode: turn every scene with "shots" into one scene per shot, cut
    on the shot's first word, so the renderer sees one clip per camera cut.
    Scenes without shots stay as they are."""
    if not any(s.get("shots") for s in script["scenes"]):
        return script, times
    counts = [len(s["narration"].split()) for s in script["scenes"]]
    scale = len(words) / max(sum(counts), 1)
    out_scenes: list[dict[str, Any]] = []
    out_times: list[tuple[float, float]] = []
    first = 0
    for scene, count, (start, end) in zip(script["scenes"], counts, times):
        shots = scene.get("shots") or [{"at_word": 0, "stage": scene.get("stage")}]
        tokens = scene["narration"].split()
        starts = [start]
        for shot in shots[1:]:
            pos = min(int(round((first + shot["at_word"]) * scale)), len(words) - 1)
            starts.append(min(max(words[pos]["start"] - 0.08, starts[-1] + 0.4), end - 0.4))
        for k, shot in enumerate(shots):
            stop = shots[k + 1]["at_word"] if k + 1 < len(shots) else len(tokens)
            part = {key: v for key, v in scene.items() if key != "shots"}
            part.update(stage=shot["stage"], narration=" ".join(tokens[shot["at_word"]:stop]) or scene["narration"],
                        line_start=k == 0)
            if shot.get("sfx"):
                part["sfx"] = shot["sfx"]
            out_scenes.append(part)
            out_times.append((starts[k], starts[k + 1] if k + 1 < len(starts) else end))
        first += count
    return {**script, "scenes": out_scenes}, out_times


# --- piper (free, local) ------------------------------------------------------

def piper_model() -> Path:
    path = Path(config.PIPER_MODEL)
    if not path.exists():
        raise RuntimeError(f"Piper voice model not found at {path}")
    return path


def speaker_of(scene: dict[str, Any], script: dict[str, Any] | None = None) -> str:
    speaker = scene.get("speaker") or "narrator"
    known = (script or {}).get("voices") or {}
    return speaker if speaker in known or speaker in config.SPEAKERS else "narrator"


def voice_for(script: dict[str, Any], speaker: str, backend: str) -> Any:
    """The voice of a speaker in this script: the book's cast first, then the defaults."""
    own = ((script.get("voices") or {}).get(speaker) or {})
    if backend == "elevenlabs":
        return own.get("elevenlabs") or config.ELEVENLABS_VOICES.get(speaker) or config.ELEVENLABS_VOICES["narrator"]
    return own["piper"] if "piper" in own else config.PIPER_SPEAKERS.get(speaker)


LEVEL_LINE = ("aresample=44100,"
              "acompressor=threshold=-24dB:ratio=3:attack=8:release=150:makeup=2,"
              "loudnorm=I=-18:TP=-2:LRA=5,aresample=44100")


def join_parts(parts: list[Path], gap: float | list[float], audio: Path) -> Path:
    """Glue the per-scene recordings together with a short pause in between."""
    inputs: list[str] = []
    for part in parts:
        inputs += ["-i", str(part)]
    gaps = gap if isinstance(gap, list) else [gap] * len(parts)
    # Every line is brought to the same loudness first (a gentle compressor
    # for the peaks inside a line, then loudnorm), so a whispered line and an
    # excited one sit at one talking level instead of quiet, then shouting.
    chain = "".join(f"[{i}:a]{LEVEL_LINE},apad=pad_dur={gaps[i]}[a{i}];" for i in range(len(parts)))
    chain += "".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[a]"
    proc = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs,
                           "-filter_complex", chain, "-map", "[a]", str(audio)],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed joining the voice: {proc.stderr[-500:]}")
    return audio


def voice_piper(script: dict[str, Any], out_dir: Path, audio_duration: Callable[[Path], float]) -> tuple[Path, list[Word]]:
    """One audio file per scene, so scene cuts and captions line up exactly."""
    parts_dir = out_dir / "voice_parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    words: list[Word] = []
    parts: list[Path] = []
    cursor, gap = 0.0, 0.22
    for i, scene in enumerate(script["scenes"]):
        part = parts_dir / f"{i:02d}.wav"
        cmd = [sys.executable, "-m", "piper", "-m", str(piper_model()), "-f", str(part),
               "--length-scale", str(config.PIPER_LENGTH_SCALE), "--sentence-silence", "0.18"]
        speaker = voice_for(script, speaker_of(scene, script), "piper")
        speaker = config.PIPER_SPEAKER if speaker is None else speaker
        if speaker is not None:
            cmd += ["-s", str(speaker)]
        proc = subprocess.run(cmd, input=scene["narration"].strip(), capture_output=True, text=True)
        if proc.returncode != 0 or not part.exists():
            raise RuntimeError(f"piper failed: {proc.stderr[-500:]}")
        seconds = audio_duration(part)
        words += even_timings(scene["narration"], seconds, cursor)
        cursor += seconds + gap
        parts.append(part)
    return join_parts(parts, gap, out_dir / "voice.wav"), words


# --- ElevenLabs (own key) -----------------------------------------------------

TAG = re.compile(r"\s*\[[^\]\n]{1,40}\]\s*")


# Tags that make the voice model yell or scream. A line keeps its emotion
# through the words; these tags only made the volume jump.
LOUD_TAGS = re.compile(r"\[\s*(shout\w*|yell\w*|scream\w*|loud\w*|angrily shouting|exclaim\w*)\s*\]",
                       re.I)
CAPS_WORD = re.compile(r"\b[A-Z]{4,}\b")    # 4+ letters: shouting, not an acronym like CEO


def calm_voice_text(text: str) -> str:
    """The text the acting voice model gets, without what makes it shout:
    shouting tags, WORDS IN CAPITALS (read as yelling) and stacked !!!"""
    text = LOUD_TAGS.sub(" ", text)
    text = CAPS_WORD.sub(lambda m: m.group(0).capitalize(), text)
    text = re.sub(r"!{2,}", "!", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_tags(text: str) -> str:
    """Remove delivery tags like [sighs] or [pause]: they are spoken as acting, not as words."""
    return re.sub(r"\s+", " ", TAG.sub(" ", text)).strip()


def drop_tag_characters(alignment: dict[str, Any] | None) -> dict[str, Any] | None:
    """Timings may include the characters of the tags; captions must not."""
    if not alignment or "characters" not in alignment:
        return alignment
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    keep, depth = [], 0
    for i, ch in enumerate(alignment["characters"]):
        depth += ch == "["
        if depth == 0:
            keep.append(i)
        depth -= ch == "]" and depth > 0
    return {"characters": [alignment["characters"][i] for i in keep],
            "character_start_times_seconds": [starts[i] for i in keep if i < len(starts)],
            "character_end_times_seconds": [ends[i] for i in keep if i < len(ends)]}


def acts(model: str) -> bool:
    """Models that understand delivery tags such as [sighs] and [pause]."""
    return model.startswith(("eleven_v3", "eleven_v4"))


class ModelRejected(RuntimeError):
    pass


def _elevenlabs_run(script: dict[str, Any], out_dir: Path, audio_duration: Callable[[Path], float],
                    key: str, model: str) -> tuple[Path, list[Word]]:
    parts_dir = out_dir / "voice_parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    scenes = script["scenes"]
    words: list[Word] = []
    parts: list[Path] = []
    gaps: list[float] = []
    cursor = 0.0
    for i, scene in enumerate(scenes):
        text = scene["narration"].strip()
        body: dict[str, Any] = {"model_id": model, "voice_settings": {
            "stability": config.ELEVENLABS_STABILITY, "similarity_boost": 0.75}}
        if acts(model):
            # The acting model gets the line with its delivery tags and pauses.
            body["text"] = calm_voice_text(scene.get("voice_text") or text) or text
        else:
            body["text"] = text
            # Neighbouring lines keep the melody natural across scene cuts.
            if i > 0 and speaker_of(scenes[i - 1], script) == speaker_of(scene, script):
                body["previous_text"] = scenes[i - 1]["narration"].strip()
            if i + 1 < len(scenes) and speaker_of(scenes[i + 1], script) == speaker_of(scene, script):
                body["next_text"] = scenes[i + 1]["narration"].strip()
        voice_id = voice_for(script, speaker_of(scene, script), "elevenlabs")
        resp = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": key}, json=body, timeout=180)
        if resp.status_code in (400, 404, 422):
            raise ModelRejected(f"ElevenLabs refused model {model} ({resp.status_code}): {resp.text[:300]}")
        if resp.status_code >= 400:
            raise RuntimeError(f"ElevenLabs failed ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        part = parts_dir / f"{i:02d}.mp3"
        part.write_bytes(base64.b64decode(data["audio_base64"]))
        seconds = audio_duration(part)
        timed = parse_timestamps(drop_tag_characters(data.get("alignment")))
        timed = align_to_script(text, timed) if len(timed) == len(text.split()) else even_timings(text, seconds)
        words += [{"text": w["text"], "start": w["start"] + cursor, "end": w["end"] + cursor} for w in timed]
        # A beat of silence when the other person answers, less inside one turn.
        gap = 0.16 if i + 1 < len(scenes) and speaker_of(scenes[i + 1], script) != speaker_of(scene, script) else 0.08
        gaps.append(gap)
        cursor += seconds + gap
        parts.append(part)
    return join_parts(parts, gaps, out_dir / "voice.wav"), words


def voice_elevenlabs(script: dict[str, Any], out_dir: Path, audio_duration: Callable[[Path], float]) -> tuple[Path, list[Word]]:
    """One request per scene with exact timings; each speaker has a voice.

    Tries the configured model first (the expressive one that follows delivery
    tags) and falls back to the older model when the account or the endpoint
    does not accept it."""
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY is not set")
    models = list(dict.fromkeys([config.ELEVENLABS_MODEL, config.ELEVENLABS_FALLBACK_MODEL]))
    for model in models:
        try:
            result = _elevenlabs_run(script, out_dir, audio_duration, key, model)
            used_model.update(name=model)
            return result
        except ModelRejected as exc:
            if model == models[-1]:
                raise RuntimeError(str(exc)) from exc
            print(f"[voice] {exc}; trying {models[-1]}")
    raise RuntimeError("no ElevenLabs model available")


used_model: dict[str, str] = {}


def plan_usage(recent_credits: list[Any] | None = None) -> dict[str, Any]:
    """The ElevenLabs plan: credits used and left this month (GET /v1/user/subscription).
    recent_credits (voice_credits of earlier Shorts) give an estimate of Shorts left."""
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        return {"ok": False, "error": "ELEVENLABS_API_KEY is not set"}
    try:
        resp = requests.get("https://api.elevenlabs.io/v1/user/subscription",
                            headers={"xi-api-key": key}, timeout=20)
        resp.raise_for_status()
        sub = resp.json()
    except (requests.RequestException, ValueError) as exc:
        return {"ok": False, "error": f"ElevenLabs usage not available ({exc})"[:300]}
    used, limit = int(sub.get("character_count") or 0), int(sub.get("character_limit") or 0)
    left = max(limit - used, 0)
    credits = [int(c) for c in (recent_credits or []) if isinstance(c, (int, float)) and c > 0][:20]
    per_short = round(sum(credits) / len(credits)) if credits else None
    reset = sub.get("next_character_count_reset_unix")
    resets = (datetime.fromtimestamp(reset, timezone.utc).isoformat() if isinstance(reset, (int, float)) else None)
    return {"ok": True, "tier": sub.get("tier"), "used": used, "limit": limit, "left": left,
            "per_short": per_short, "shorts_left": left // per_short if per_short else None, "resets": resets}


def make_voice(script: dict[str, Any], out_dir: Path,
               audio_duration: Callable[[Path], float]) -> tuple[Path, list[Word], str]:
    """Returns the audio file, word timings and which voice was used."""
    backends = {"elevenlabs": voice_elevenlabs, "piper": voice_piper}
    if config.TTS_BACKEND != "auto":
        order = [config.TTS_BACKEND]
    else:
        order = (["elevenlabs"] if os.environ.get("ELEVENLABS_API_KEY") else []) + ["piper"]
    for name in order:
        try:
            return (*backends[name](script, out_dir, audio_duration), name)
        except (RuntimeError, requests.RequestException) as exc:
            if name == order[-1]:
                raise
            print(f"[voice] {name} voice not available, trying the next one ({exc})")
    raise RuntimeError("no voice backend available")
