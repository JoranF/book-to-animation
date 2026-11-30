"""Detailed 3D models for the asset library, made once with fal.ai and reused.

Two steps, both on fal.ai (needs FAL_KEY):
1. concept image: a top image model draws the object alone on white, in the
   late-90s console style of the show (MESH_IMAGE_MODEL, default
   fal-ai/nano-banana-pro: clean silhouettes that turn into clean meshes).
2. image to 3D: the drawing becomes a textured, low-poly GLB model
   (MESH_3D_MODEL, default tripo3d/p2/image-to-3d at MESH_FACES faces).

The GLB is saved in DATA_DIR/assets/meshes/ and world.py builds it in Blender
with the same flat retro lighting as the rest of the world (small, pixelated
textures). A model is made once per asset version, never per video.

Tested on 30-11-2026 with a philosopher's desk: Tripo P2 kept every detail
(books, scrolls, inkwell, candle) in a 0.7 MB model; Hunyuan 3.6 dropped the
candle and gave a 2.4 MB model. Cost is about $0.15 for the image plus the
3D step, roughly $0.20-0.50 per asset.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import requests

from . import config

QUEUE = "https://queue.fal.run"

STYLE = ("Late-1990s low-poly 3D console game style (PS1/N64): chunky simple shapes, flat colours, "
         "small hand-painted textures, warm cheerful palette. The whole object fully visible and centred, "
         "three-quarter view from slightly above, plain pure white background, no floor, no shadow, no text, "
         "no people.")

# What each image-to-3D model wants and where it puts the GLB.
MODELS_3D: dict[str, dict[str, Any]] = {
    "tripo3d/p2/image-to-3d": {"image": "image_url", "extra": lambda faces: {"face_limit": faces, "texture": True,
                                                                              "pbr": False},
                               "out": ("model_mesh", "model_glb", "pbr_model", "base_model")},
    "hunyuan-3d/v3.6/image-to-3d": {"image": "input_image_url",
                                    "extra": lambda faces: {"face_count": max(faces, 40000)},
                                    "out": ("model_glb", "model_mesh")},
    "fal-ai/trellis-2": {"image": "image_url", "extra": lambda faces: {"decimation_target": max(faces, 5000)},
                         "out": ("model_glb", "model_mesh")},
}


def enabled() -> bool:
    return bool(os.environ.get("FAL_KEY")) and os.environ.get("MESH_ASSETS", "1") != "0"


def mesh_dir() -> Path:
    return config.DATA_DIR / "assets" / "meshes"


def _headers() -> dict[str, str]:
    return {"Authorization": f"Key {os.environ['FAL_KEY']}", "Content-Type": "application/json"}


def run(endpoint: str, payload: dict[str, Any], timeout: float = 600, poll: float = 3.0) -> dict[str, Any]:
    """Send one job to the fal queue and wait for its result."""
    sent = requests.post(f"{QUEUE}/{endpoint}", json=payload, headers=_headers(), timeout=60)
    sent.raise_for_status()
    job = sent.json()
    status_url = job.get("status_url") or f"{QUEUE}/{endpoint}/requests/{job['request_id']}/status"
    result_url = job.get("response_url") or f"{QUEUE}/{endpoint}/requests/{job['request_id']}"
    end = time.time() + timeout
    while True:
        state = requests.get(status_url, headers=_headers(), timeout=60)
        state.raise_for_status()
        status = state.json().get("status")
        if status == "COMPLETED":
            break
        if status not in ("IN_QUEUE", "IN_PROGRESS"):
            raise RuntimeError(f"{endpoint} failed: {state.text[:300]}")
        if time.time() > end:
            raise TimeoutError(f"{endpoint} took longer than {timeout:.0f} s")
        time.sleep(poll)
    out = requests.get(result_url, headers=_headers(), timeout=60)
    out.raise_for_status()
    return out.json()


def _url(value: Any) -> str | None:
    if isinstance(value, dict):
        return value.get("url")
    if isinstance(value, list) and value:
        return _url(value[0])
    return value if isinstance(value, str) else None


def concept_prompt(description: str) -> str:
    return f"A single 3D game prop: {description}. {STYLE}"


def concept(description: str) -> str:
    """Draw the object. Returns the image URL."""
    model = config.MESH_IMAGE_MODEL
    payload: dict[str, Any] = {"prompt": concept_prompt(description), "num_images": 1}
    if "nano-banana" in model:
        payload.update(aspect_ratio="1:1", resolution="2K", output_format="png")
    else:
        payload.update(image_size="square_hd")
    url = _url(run(model, payload).get("images"))
    if not url:
        raise RuntimeError(f"{model} returned no image")
    return url


def to_3d(image_url: str) -> str:
    """Turn the drawing into a GLB model. Returns the model URL."""
    model = config.MESH_3D_MODEL
    spec = MODELS_3D.get(model, MODELS_3D["tripo3d/p2/image-to-3d"])
    result = run(model, {spec["image"]: image_url, **spec["extra"](config.MESH_FACES)}, timeout=900)
    for key in spec["out"]:
        if _url(result.get(key)):
            return _url(result[key])
    raise RuntimeError(f"{model} returned no model: {list(result)}")


def make(kind: str, name: str, version: int, description: str) -> dict[str, Any]:
    """Make the model for one asset version and save it. Returns the mesh entry
    of the recipe ({"file", "concept", "image_model", "model"}); "file" is
    relative to DATA_DIR/assets."""
    started = time.time()
    image = concept(description)
    glb = to_3d(image)
    dest = mesh_dir() / f"{kind}-{name}-v{version}.glb"
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = requests.get(glb, timeout=120)
    data.raise_for_status()
    if not data.content.startswith(b"glTF"):
        raise RuntimeError("the model is not a GLB file")
    tmp = dest.with_suffix(".tmp")
    tmp.write_bytes(data.content)
    tmp.replace(dest)
    return {"file": f"meshes/{dest.name}", "concept": image, "image_model": config.MESH_IMAGE_MODEL,
            "model": config.MESH_3D_MODEL, "faces": config.MESH_FACES, "seconds": round(time.time() - started)}
