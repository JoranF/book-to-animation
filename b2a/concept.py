"""Concept images: before a new set (or prop) is modelled, an image model paints
how the place should look, and the asset designer (Claude) rebuilds that picture
in Blender parts. The picture is only inspiration: the recipe is still our own
kit of shapes, so it renders in every art style.

Providers (CONCEPT_PROVIDER, default "auto" = the first one with a key):
- "openai": OPENAI_API_KEY, model CONCEPT_MODEL_OPENAI (default gpt-image-1)
- "gemini": GEMINI_API_KEY, model CONCEPT_MODEL_GEMINI (default gemini-2.5-flash-image)
- "off": no concept images (the designer works from the text alone)
Never Higgsfield (fal.ai makes the flat2d sprites and backgrounds, see sprites.py). About $0.02-0.05 per image, only when a NEW set is made
(sets are reused afterwards). Images are kept in DATA_DIR/assets/concepts/.
"""
from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any

import requests

from . import config

PROVIDER = os.environ.get("CONCEPT_PROVIDER", "auto").strip().lower()
KINDS = {k.strip() for k in os.environ.get("CONCEPT_KINDS", "set").split(",") if k.strip()}
OPENAI_MODEL = os.environ.get("CONCEPT_MODEL_OPENAI", "gpt-image-1")
GEMINI_MODEL = os.environ.get("CONCEPT_MODEL_GEMINI", "gemini-2.5-flash-image")
PRICE = float(os.environ.get("PRICE_CONCEPT_IMAGE", "0.04"))

STYLE = ("stylised simple-shaped 3D look for an animated cartoon (smooth chunky shapes, soft daylight, "
         "warm saturated colours, gentle ambient occlusion). Rich, believable scenery in layers from front "
         "to back; every building, tree and object a little different. Eye-level view, the middle front "
         "of the picture left open as a stage for the actors. No people, no text, no logos.")


def provider() -> str | None:
    if PROVIDER == "off":
        return None
    if PROVIDER in ("openai", "auto") and os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if PROVIDER in ("gemini", "auto") and os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    return None


def wanted(kind: str) -> bool:
    return kind in KINDS and provider() is not None


def prompt_for(kind: str, description: str) -> str:
    what = "a background location (a set)" if kind == "set" else "a single object (a prop), on a plain light background"
    return f"Concept art of {what}: {description}. {STYLE}"


def _openai(prompt: str) -> bytes:
    r = requests.post("https://api.openai.com/v1/images/generations", timeout=180,
                      headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                      json={"model": OPENAI_MODEL, "prompt": prompt, "size": "1536x1024", "quality": "medium", "n": 1})
    r.raise_for_status()
    return base64.b64decode(r.json()["data"][0]["b64_json"])


def _gemini(prompt: str) -> bytes:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    r = requests.post(url, timeout=180, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                      json={"contents": [{"parts": [{"text": prompt}]}]})
    r.raise_for_status()
    for part in r.json()["candidates"][0]["content"]["parts"]:
        data = part.get("inlineData") or part.get("inline_data")
        if data:
            return base64.b64decode(data["data"])
    raise RuntimeError("the image model returned no image")


def make(kind: str, name: str, description: str) -> Path | None:
    """Paint a concept image for a new asset. None when off or when it fails
    (the designer then works from the text, as before)."""
    which = provider()
    if not which or kind not in KINDS:
        return None
    dest = config.DATA_DIR / "assets" / "concepts" / f"{kind}-{name}.png"
    try:
        data = (_openai if which == "openai" else _gemini)(prompt_for(kind, description))
    except Exception as exc:     # noqa: BLE001 - a concept is a bonus, never a blocker
        print(f"[concept] {kind} {name}: no image ({exc})", flush=True)
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def image_block(path: Path) -> dict[str, Any]:
    """The image as a Claude message part."""
    data = path.read_bytes()
    media = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
    return {"type": "image", "source": {"type": "base64", "media_type": media,
                                        "data": base64.b64encode(data).decode()}}


COPY_RULES = ("Attached is a concept painting of this place. Rebuild THAT picture as closely as the "
              "kit allows: the same layout from front to back, the same kinds of buildings, trees, fences, "
              "lamps and objects in the same places, the same colours, light and time of day. Translate "
              "what you see into parts and props; keep the actors' area free.")
