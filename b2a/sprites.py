"""2D sprites and painted backgrounds for the flat2d style, made with fal.ai.

flat2d draws the actors as flat 2D cartoon sprites on a painted background,
like the narrated cartoon story channels, but every picture is made ONCE and
reused, so a Short costs nothing extra after the first time a character or a
place appears:

- character: one sprite sheet with 8 poses (idle, talking, gesture, point,
  think, two walk frames and a back view) on white. The poses are cut out
  (white background becomes transparent) and saved as PNGs. Blender shows the
  pose that fits the action, swaps idle/talking for the mouth and alternates
  the walk frames (see world.SpriteActor).
- prop: one cut-out picture of a story object (paint bucket, ambulance).
- set: one painted background plate (9:16 for Shorts, 16:9 for long-form)
  with rich texture; Blender puts it behind the actors instead of the 3D set.

Everything lives in DATA_DIR/assets/sprites/ and is keyed by the asset name
and version, so editing a character in the library makes a new sheet.

Needs FAL_KEY. Without it (or with FLAT2D_SPRITES=0) flat2d keeps the 3D
cartoon figures and 3D sets, as before. Model: SPRITE_MODEL (default
google/nano-banana-2.1, about $0.10-0.15 per 2K picture).
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

import requests

from . import config

MODEL = os.environ.get("SPRITE_MODEL", "google/nano-banana-2.1")
PRICE = float(os.environ.get("PRICE_SPRITE_IMAGE", "0.15"))

# Poses on the sheet, in reading order (4 per row, 2 rows).
POSES = ["idle", "talk", "gesture", "point", "think", "walk1", "walk2", "back"]
POSE_TEXT = [
    "front view, standing relaxed, arms down, mouth closed",
    "front view, the SAME standing pose as 1 but talking with the mouth open",
    "front view, talking with the mouth open, one hand raised in an open explaining gesture",
    "front view, pointing with one straight arm towards the LEFT side of the picture",
    "front view, thinking, one hand on the chin, eyes looking up",
    "side view facing RIGHT, walking, left leg forward",
    "side view facing RIGHT, walking, right leg forward",
    "back view, standing, arms down",
]
STYLE = ("Flat 2D cartoon style like a narrated animated story channel: round head, simple dot eyes, "
         "small expressive mouth, thick clean black outlines, flat colours with one soft cel shade, "
         "no gradients, no texture.")
PLATE_STYLE = ("Background painting for a 2D cartoon animation, no characters, no people, no animals, "
               "no text. Stylised animated film background art with rich painted texture: visible roof "
               "tiles, wood grain, brick, bark, leaves, grass blades, cracks, stones, fabric, dust and "
               "small lived-in details, every building and object a little different. Warm saturated "
               "colours, soft daylight, gentle haze in the distance, slight depth of field. Eye-level "
               "view; the lower third is open floor or ground in the foreground where characters will "
               "stand, with nothing in the middle of it.")

_lock = threading.Lock()


def enabled() -> bool:
    return bool(os.environ.get("FAL_KEY")) and os.environ.get("FLAT2D_SPRITES", "1") != "0"


def root() -> Path:
    return config.DATA_DIR / "assets" / "sprites"


# --- prompts ---------------------------------------------------------------------

def sheet_prompt(name: str, description: str) -> str:
    poses = "; ".join(f"{i + 1}) {text}" for i, text in enumerate(POSE_TEXT))
    return (f"2D cartoon character sprite sheet of ONE original character ({name.replace('_', ' ')}): "
            f"{description}. {STYLE} Eight full-body poses of the same character in a grid of 4 columns "
            f"and 2 rows, all the same size and scale, each fully separated with plenty of empty space "
            f"around it: {poses}. Pure flat white background (#FFFFFF), no ground, no shadows, no text, "
            f"no numbers, no labels, no frames.")


def prop_prompt(description: str) -> str:
    return (f"A single object for a 2D cartoon animation: {description}. {STYLE} Three-quarter front "
            f"view, the whole object visible and centred, pure flat white background (#FFFFFF), no ground, "
            f"no shadow, no text, no people.")


def plate_prompt(description: str) -> str:
    return f"{PLATE_STYLE} The place: {description}."


# --- fal -----------------------------------------------------------------------------

def _generate(prompt: str, aspect: str) -> bytes:
    from . import meshgen      # the fal queue helper
    payload: dict[str, Any] = {"prompt": prompt, "num_images": 1, "aspect_ratio": aspect,
                               "output_format": "png"}
    if "nano-banana" in MODEL:
        payload["resolution"] = "2K"
    url = meshgen._url(meshgen.run(MODEL, payload, timeout=300).get("images"))
    if not url:
        raise RuntimeError(f"{MODEL} returned no image")
    data = requests.get(url, timeout=120)
    data.raise_for_status()
    return data.content


# --- cutting out ---------------------------------------------------------------------

def _white_mask(img):
    """255 where the picture is (near) white background, else 0."""
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    white = (a.min(axis=2) > 228) & (a.max(axis=2) - a.min(axis=2) < 22)
    return Image.fromarray((white * 255).astype("uint8"), "L").copy()


def _spans(filled, axis: int, min_gap: int, min_size: int) -> list[tuple[int, int]]:
    """Runs of rows (axis=1) or columns (axis=0) that hold something."""
    import numpy as np
    used = filled.any(axis=axis)
    spans, start, gap = [], None, 0
    for i, on in enumerate(list(used) + [False] * (min_gap + 1)):
        if on:
            if start is None:
                start = i
            gap, end = 0, i
        elif start is not None:
            gap += 1
            if gap > min_gap:
                if end - start + 1 >= min_size:
                    spans.append((start, end + 1))
                start, gap = None, 0
    return spans


def cut_out(img):
    """Make the white background around a drawing transparent (white inside
    the outline, like eyes and sneakers, stays). Returns RGBA."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    pad = 4
    rgb = img.convert("RGB")
    framed = Image.new("RGB", (rgb.width + 2 * pad, rgb.height + 2 * pad), (255, 255, 255))
    framed.paste(rgb, (pad, pad))
    mask = _white_mask(framed)
    ImageDraw.floodfill(mask, (0, 0), 128, thresh=0)       # the outside, reached from the corner
    outside = np.asarray(mask) == 128
    alpha = Image.fromarray(((~outside) * 255).astype("uint8"), "L").filter(ImageFilter.GaussianBlur(0.6))
    out = framed.convert("RGBA")
    out.putalpha(alpha)
    return out.crop((pad, pad, pad + rgb.width, pad + rgb.height))


def _trim(img, margin: int = 2):
    box = img.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    if not box:
        return img
    l, t, r, b = box
    return img.crop((max(l - margin, 0), max(t - margin, 0), min(r + margin, img.width), min(b + margin, img.height)))


def split_sheet(sheet) -> list[Any]:
    """The poses on a sheet, in reading order (rows top to bottom, then left to right)."""
    import numpy as np
    filled = np.asarray(_white_mask(sheet)) == 0
    h, w = filled.shape
    poses = []
    for top, bottom in _spans(filled, 1, max(h // 60, 6), h // 6):
        row = filled[top:bottom]
        for left, right in _spans(row, 0, max(w // 120, 6), w // 30):
            poses.append(sheet.crop((left, top, right, bottom)))
    return poses


def _lean(img) -> float:
    """Where the drawing's weight sits: -1 far left of its box .. 1 far right.
    A pointing arm pulls the box to one side, so the weight sits on the other."""
    import numpy as np
    a = np.asarray(img.getchannel("A")) > 24
    cols = np.nonzero(a.any(axis=0))[0]
    if not len(cols):
        return 0.0
    xs = np.nonzero(a)[1]
    mid, half = (cols[0] + cols[-1]) / 2, max((cols[-1] - cols[0]) / 2, 1)
    return float((xs.mean() - mid) / half)


def save_sheet(name: str, data: bytes, dest: Path) -> dict[str, Any] | None:
    """Cut a generated sheet into pose PNGs in dest. Returns the sprite entry,
    or None when the sheet does not have the 8 poses."""
    from io import BytesIO
    from PIL import Image
    sheet = Image.open(BytesIO(data))
    parts = split_sheet(sheet)
    if len(parts) != len(POSES):
        print(f"[sprites] {name}: sheet has {len(parts)} poses, wanted {len(POSES)}", flush=True)
        return None
    dest.mkdir(parents=True, exist_ok=True)
    sheet.save(dest / "sheet.png")
    poses: dict[str, Any] = {}
    for pose, part in zip(POSES, parts):
        sprite = _trim(cut_out(part))
        sprite.save(dest / f"{pose}.png")
        poses[pose] = {"file": f"{pose}.png", "w": sprite.width, "h": sprite.height}
    ref = poses["idle"]["h"]
    for pose in poses.values():      # height compared to the idle pose (same scale on the sheet)
        pose["rel"] = round(pose["h"] / ref, 3)
    # which way an arm reaches out on this sheet: weight on the right of the box
    # = arm out to the left (-1). Blender mirrors a pose to match the actor.
    dirs = {}
    for pose in ("gesture", "point", "think"):
        lean = _lean(Image.open(dest / f"{pose}.png"))
        if abs(lean) > 0.06:
            dirs[pose] = -1 if lean > 0 else 1
    return {"kind": "character", "poses": poses, "dirs": dirs, "walk_dir": 1}


# --- making and finding ------------------------------------------------------------------

def _key(name: str, version: int, extra: str = "") -> str:
    return f"{name}-v{version}{extra}"


def _entry(dest: Path) -> dict[str, Any] | None:
    meta = dest / "sprite.json"
    if not meta.exists():
        return None
    entry = json.loads(meta.read_text())
    entry["dir"] = str(dest)
    return entry


def _store(dest: Path, entry: dict[str, Any]) -> dict[str, Any]:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "sprite.json").write_text(json.dumps(entry, indent=1))
    return {**entry, "dir": str(dest)}


def character(name: str, description: str, version: int = 1) -> dict[str, Any] | None:
    """The pose sprites of a character, made when missing. None when there are
    none and none can be made (no FAL_KEY, or the model drew a bad sheet twice)."""
    dest = root() / "character" / _key(name, version)
    with _lock:
        have = _entry(dest)
        if have or not enabled():
            return have
        for attempt in range(2):
            try:
                data = _generate(sheet_prompt(name, description), "16:9")
            except Exception as exc:       # noqa: BLE001 - sprites are a bonus, never a blocker
                print(f"[sprites] {name}: no sheet ({exc})", flush=True)
                return None
            entry = save_sheet(name, data, dest)
            if entry:
                entry.update(name=name, version=version, description=description, model=MODEL,
                             cost=PRICE * (attempt + 1))
                return _store(dest, entry)
        return None


def prop(name: str, description: str, version: int = 1) -> dict[str, Any] | None:
    dest = root() / "prop" / _key(name, version)
    with _lock:
        have = _entry(dest)
        if have or not enabled():
            return have
        try:
            from io import BytesIO
            from PIL import Image
            img = _trim(cut_out(Image.open(BytesIO(_generate(prop_prompt(description), "1:1")))))
        except Exception as exc:           # noqa: BLE001
            print(f"[sprites] prop {name}: no picture ({exc})", flush=True)
            return None
        dest.mkdir(parents=True, exist_ok=True)
        img.save(dest / "prop.png")
        return _store(dest, {"kind": "prop", "name": name, "version": version, "description": description,
                             "file": "prop.png", "w": img.width, "h": img.height, "model": MODEL, "cost": PRICE})


def plate(name: str, description: str, version: int = 1, landscape: bool = False) -> dict[str, Any] | None:
    dest = root() / "set" / _key(name, version, "-wide" if landscape else "")
    with _lock:
        have = _entry(dest)
        if have or not enabled():
            return have
        try:
            data = _generate(plate_prompt(description), "16:9" if landscape else "9:16")
        except Exception as exc:           # noqa: BLE001
            print(f"[sprites] set {name}: no background ({exc})", flush=True)
            return None
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "plate.png").write_bytes(data)
        return _store(dest, {"kind": "set", "name": name, "version": version, "description": description,
                             "file": "plate.png", "landscape": landscape, "model": MODEL, "cost": PRICE})


# --- for a Short ------------------------------------------------------------------------

# With a painted background these kit props are not drawn: sky things the
# painting already has, and flat things that lie on a floor (there is no 3D
# floor in front of a painting).
PAINTED = {"cloud", "sun", "mountains", "hill", "path", "rug", "window"}
# Props that move (falling paper, a growing tower, a door that opens) stay 3D.
MOVING = {"paper_tower", "falling_paper", "floating_head", "fireplace", "door", "easel"}
# Big scenery gets painted texture like the background; story objects stay plain.
SCENERY = {"house", "tree", "fence", "hedge", "bush", "mailbox", "bench", "street_lamp", "car", "bicycle",
           "flower_pot", "bookshelf", "bed", "desk", "chair", "lamp"}
STYLE_KEYS = ("color", "roof", "trim", "floors", "roof_style", "snow", "kind", "color2", "label")


def colour_name(hex_color: str) -> str:
    """A rough everyday name for a hex colour (image models follow words better)."""
    import colorsys
    try:
        r, g, b = (int(hex_color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, TypeError):
        return str(hex_color)
    h, l, sat = colorsys.rgb_to_hls(r, g, b)
    if sat < 0.15 or l < 0.08 or l > 0.92:
        word = "white" if l > 0.85 else "black" if l < 0.15 else "light grey" if l > 0.6 else "grey"
    else:
        names = [(15, "red"), (40, "orange"), (65, "yellow"), (160, "green"), (195, "teal"), (255, "blue"),
                 (290, "purple"), (335, "pink"), (360, "red")]
        word = next(n for limit, n in names if h * 360 <= limit)
        word = ("bright " if sat > 0.6 and 0.35 < l < 0.75 else "dark " if l < 0.3 else "pale " if l > 0.75 else "") + word
    return f"{word} ({hex_color})"


def prop_key(spec: dict[str, Any]) -> str:
    """One picture per prop type and look: a yellow house and a grey house differ."""
    import zlib
    style = {k: spec[k] for k in STYLE_KEYS if k in spec}
    if not style:
        return spec["type"]
    return f'{spec["type"]}-{zlib.crc32(json.dumps(style, sort_keys=True).encode()):08x}'


def prop_text(spec: dict[str, Any], description: str) -> str:
    bits = [description]
    if spec.get("color"):
        bits.append(f"main colour {colour_name(spec['color'])}")
    if spec.get("roof"):
        bits.append(f"roof {colour_name(spec['roof'])}")
    if spec.get("floors"):
        bits.append(f"{spec['floors']} floors")
    if spec.get("snow"):
        bits.append("covered in fresh snow")
    if spec["type"] in SCENERY:
        bits.append("with painted texture detail (tiles, wood grain, bricks, leaves) but still clean outlines")
    return ", ".join(str(b) for b in bits)


def uses_sprite(spec: dict[str, Any], plate: bool) -> bool:
    kind = spec.get("type")
    return bool(kind) and kind not in MOVING and not (plate and kind in PAINTED)


# The grey crowd: a few different passers-by, picked by position in world.py.
GREY_LOOKS = [
    "an ordinary adult passer-by in a muted grey coat, grey trousers and dark shoes, short brown hair",
    "an ordinary older passer-by with grey hair, a grey cardigan over a pale shirt, grey trousers",
    "an ordinary young passer-by with a dark ponytail, a grey hoodie, dark jeans and grey sneakers",
]


# Full heights (with roof or crown) of kit scenery, as world.py builds them.
HEIGHTS = {"house": 5.0, "tree": 4.2, "street_lamp": 3.2, "car": 1.5, "bench": 0.9, "fence": 1.0,
           "hedge": 1.1, "bush": 0.9, "mailbox": 1.2, "bicycle": 1.0, "flower_pot": 0.6}


def _prop_height(asset: dict[str, Any], spec: dict[str, Any] | None = None) -> float:
    from . import assets
    spec = spec or {}
    if asset["name"] == "house" and spec.get("floors"):
        return round(1.05 + 1.25 * float(spec["floors"]) + 1.4, 2)
    if not asset.get("recipe") and asset["name"] in HEIGHTS:
        return HEIGHTS[asset["name"]]
    if asset.get("recipe"):
        try:
            return round(float(assets.prop_height(asset["recipe"])), 2)
        except Exception:      # noqa: BLE001
            pass
    size = assets.BUILTIN.get("prop", {}).get(asset["name"], {}).get("size")
    return float(size[2]) if size else 1.0


def for_stage(stage: dict[str, Any], landscape: bool = False) -> dict[str, Any]:
    """The sprites one scene uses, made when missing: {"characters": {who: entry},
    "props": {type: entry}, "plate": entry}. Empty when sprites are off."""
    if not enabled() and not root().exists():
        return {}
    from . import assets
    out: dict[str, Any] = {"characters": {}, "props": {}}
    for spec in stage.get("actors", []):
        who = spec.get("who")
        if not who or who in out["characters"]:
            continue
        if who == "grey":
            looks = [character(f"grey_{i}", text) for i, text in enumerate(GREY_LOOKS)]
            looks = [entry for entry in looks if entry]
            if looks:
                out["characters"]["grey"] = {"variants": looks}
            continue
        asset = assets.get("character", who)
        if asset:
            entry = character(who, asset.get("description") or who, int(asset.get("version") or 1))
            if entry:
                out["characters"][who] = entry
    place = stage.get("set")
    asset = assets.get("set", place) if place else None
    if asset:
        entry = plate(place, asset.get("description") or place, int(asset.get("version") or 1), landscape)
        if entry:
            out["plate"] = entry
    for spec in stage.get("props", []):
        key = prop_key(spec) if spec.get("type") else None
        if not key or key in out["props"] or not uses_sprite(spec, "plate" in out):
            continue
        asset = assets.get("prop", spec["type"])
        if asset:
            entry = prop(key, prop_text(spec, asset.get("description") or spec["type"]), int(asset.get("version") or 1))
            if entry:
                out["props"][key] = {**entry, "height": _prop_height(asset, spec)}
    return out if (out["characters"] or out["props"] or out.get("plate")) else {}
