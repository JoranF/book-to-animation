"""Optional Remotion overlay: captions, hook card, speaker tags and a progress bar
drawn by Remotion (React, headless Chrome) on top of the Blender scenes.

The Blender + FFmpeg pipeline stays the same. With the "remotion" overlay the
final FFmpeg edit runs without burned-in captions (base.mp4: scenes, CRT look,
voice, music, effects), and Remotion (remotion/ in the repo) renders short.mp4
from it with animated text on top. If Remotion is missing or fails, the Short
falls back to the normal FFmpeg captions, so a Short is never lost.

A/B test like the art style (abtest.py): each Short gets an overlay, stored in
meta.json as "overlay", and learn.py groups the numbers by it.

Modes (dashboard, saved in DATA_DIR/overlay.json; default from env OVERLAY_MODE):
- "ffmpeg"   : the current ASS captions for every Short (default: nothing changes).
- "remotion" : Remotion for every Short.
- "ab"       : 50/50, the overlay with fewer test Shorts goes next.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from . import config

OVERLAYS = ["ffmpeg", "remotion"]
MODES = ["ffmpeg", "remotion", "ab"]
DEFAULT_MODE = os.environ.get("OVERLAY_MODE", "ffmpeg").strip().lower()
if DEFAULT_MODE not in MODES:
    DEFAULT_MODE = "ffmpeg"
REMOTION_DIR = Path(os.environ.get("REMOTION_DIR", config.ROOT / "remotion"))
# Remotion opens one headless Chrome tab per thread; Blender is done by then, so all cores are free
CONCURRENCY = os.environ.get("REMOTION_CONCURRENCY", "")
TIMEOUT = int(os.environ.get("REMOTION_TIMEOUT", "1800"))


def _path() -> Path:
    return config.DATA_DIR / "overlay.json"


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


def available() -> bool:
    """Node and the installed Remotion project are there (the Docker image has both)."""
    return bool(shutil.which("node")) and (REMOTION_DIR / "node_modules" / "@remotion" / "cli").exists()


def choose(shorts: list[dict[str, Any]]) -> str:
    """The overlay for the next Short."""
    current = mode()
    if current == "ffmpeg" or not available():
        return "ffmpeg"
    if current == "remotion":
        return "remotion"
    tested = [m for m in shorts if m.get("overlay") in OVERLAYS]       # newest first
    count = {o: sum(1 for m in tested if m["overlay"] == o) for o in OVERLAYS}
    if count["ffmpeg"] != count["remotion"]:
        return min(OVERLAYS, key=lambda o: count[o])
    if tested:
        return "ffmpeg" if tested[0]["overlay"] == "remotion" else "remotion"
    return "remotion"


def results(shorts: list[dict[str, Any]]) -> dict[str, Any]:
    """Per overlay: Shorts made and median views, watch % and 3 s hold (same numbers as abtest)."""
    from statistics import median

    out = []
    for name in OVERLAYS:
        made = [m for m in shorts if m.get("overlay") == name]
        rows = [m for m in made if isinstance((m.get("analytics") or {}).get("views"), (int, float))]
        g: dict[str, Any] = {"overlay": name, "made": len(made), "posts": len(rows)}
        if rows:
            g["median_views"] = int(median(m["analytics"]["views"] for m in rows))
            for key, field in (("watched", "avg_view_percentage"), ("hold_3s", "hold_3s")):
                vals = [v for m in rows if isinstance(v := m["analytics"].get(field), (int, float)) and v]
                if vals:
                    g[key] = round(median(vals), 1)
        out.append(g)
    return {"mode": mode(), "modes": MODES, "available": available(), "overlays": out}


# --- the Remotion render ---------------------------------------------------

def _label(speaker: str, script: dict[str, Any]) -> str | None:
    """Name shown above the captions; the narrator gets no tag."""
    if speaker == "narrator":
        return None
    own = (script.get("voices") or {}).get(speaker) or {}
    name = own.get("name") if isinstance(own, dict) else None
    return (name or speaker.replace("_", " ")).upper()


def props(script: dict[str, Any], words: list[dict[str, Any]], line_times: list[tuple[float, float]],
          duration: float, episode: dict[str, Any] | None = None) -> dict[str, Any]:
    """Everything the Remotion composition needs (remotion/src/Short.tsx, ShortProps)."""
    from .voice import speaker_of

    episode = episode or {}
    lines = []
    for scene, (start, end) in zip(script["scenes"], line_times):
        speaker = speaker_of(scene, script)
        lines.append({"start": round(start, 3), "end": round(end, 3), "speaker": speaker,
                      "label": _label(speaker, script)})
    return {
        "video": "base.mp4",
        "font": "font.ttf",
        "duration": round(duration, 3),
        "fps": config.FPS,
        "width": config.WIDTH,
        "height": config.HEIGHT,
        "hook": script.get("hook") or "",
        "title": script.get("title") or "",
        "part": episode.get("part"),
        "parts": episode.get("parts"),
        "words": [{"text": w["text"], "start": round(w["start"], 3), "end": round(w["end"], 3)} for w in words],
        "lines": lines,
    }


def render(base: Path, data: dict[str, Any], work: Path, dest: Path) -> Path:
    """Render dest with Remotion: base.mp4 (no captions) plus the animated overlay."""
    public = work / "remotion"
    public.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(base, public / "base.mp4")
    shutil.copyfile(config.FONT_FILE, public / "font.ttf")
    props_file = work / "remotion-props.json"
    props_file.write_text(json.dumps(data))
    cli = REMOTION_DIR / "node_modules" / ".bin" / "remotion"
    cmd = [str(cli), "render", "src/index.ts", "Short", str(dest.resolve()),
           f"--props={props_file.resolve()}", f"--public-dir={public.resolve()}",
           "--codec=h264", "--crf=18", "--audio-codec=aac", "--audio-bitrate=192k", "--log=error"]
    if CONCURRENCY:
        cmd.append(f"--concurrency={CONCURRENCY}")
    browser = os.environ.get("REMOTION_BROWSER")     # e.g. a chrome-headless-shell baked into the image
    if browser:
        cmd.append(f"--browser-executable={browser}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, cwd=REMOTION_DIR, capture_output=True, text=True, timeout=TIMEOUT)
    if proc.returncode != 0 or not dest.exists():
        raise RuntimeError(f"remotion failed: {(proc.stderr or proc.stdout)[-1500:]}")
    shutil.rmtree(public, ignore_errors=True)    # the copy of base.mp4 is not needed any more
    return dest
