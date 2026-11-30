"""Central settings. Everything can be overridden with environment variables."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "data"))
BOOKS_DIR = ROOT / "books"
ASSETS_DIR = ROOT / "assets"
FONT_FILE = ASSETS_DIR / "fonts" / "PressStart2P-Regular.ttf"
FONT_NAME = "Press Start 2P"

# --- script writing (Claude API, key in ANTHROPIC_API_KEY) ---------------
# The script is written in steps, each on the model that fits it:
# - the dialogue (the creative part that decides engagement): SCRIPT_MODEL
# - the 3D staging of every scene (long, mechanical JSON): STAGE_MODEL
# - the clarity check by a "first-time viewer": CHECK_MODEL
# - trend briefs and the playbook from the numbers: ANALYSIS_MODEL
SCRIPT_MODEL = os.environ.get("SCRIPT_MODEL", "claude-opus-5-5")
SCRIPT_EFFORT = os.environ.get("SCRIPT_EFFORT", "high")  # low | medium | high | xhigh | max
STAGE_MODEL = os.environ.get("STAGE_MODEL", "claude-sonnet-5-5")
STAGE_EFFORT = os.environ.get("STAGE_EFFORT", "medium")
CHECK_MODEL = os.environ.get("CHECK_MODEL", "claude-sonnet-5-5")
CHECK_EFFORT = os.environ.get("CHECK_EFFORT", "low")
ANALYSIS_MODEL = os.environ.get("ANALYSIS_MODEL", "claude-sonnet-5-5")
ANALYSIS_EFFORT = os.environ.get("ANALYSIS_EFFORT", "medium")
# New characters, props and sets for the asset library (b2a/assets.py): made
# once when a script needs them, then reused by every later Short.
# Look of the 3D world: "remaster" (more polygons and detail, still visibly
# faceted, painted materials, soft light; default since 2026-11-28) or
# "classic" (the first, blockier low-poly look) or "flat2d" (flat 2D cartoon
# characters with thick black outlines on the detailed 3D sets, soft daylight
# and a blurred background; added 2026-11-30 as the third A/B style).
ART_STYLE = os.environ.get("ART_STYLE", "remaster").strip().lower()
REMASTER = ART_STYLE != "classic"     # flat2d builds its sets with the remaster detail
FLAT2D = ART_STYLE == "flat2d"
STYLE_WORDS = ("a detailed polygon 3D game style (visible flat-shaded polygons, more of them than late-90s games, hand-painted colours)"
               if REMASTER else "a late-90s low-poly game style")
ASSET_MODEL = os.environ.get("ASSET_MODEL", "claude-fable-5-2")   # Fable 5.2: best 3D design (user choice 2026-11-28)
ASSET_EFFORT = os.environ.get("ASSET_EFFORT", "medium")
ASSET_MAX_NEW = int(os.environ.get("ASSET_MAX_NEW", "3"))   # new assets per Short, 0 = only the library
# detailed props: concept image + image-to-3D on fal.ai (needs FAL_KEY; MESH_ASSETS=0 turns it off), see meshgen.py
MESH_IMAGE_MODEL = os.environ.get("MESH_IMAGE_MODEL", "fal-ai/nano-banana-pro")
MESH_3D_MODEL = os.environ.get("MESH_3D_MODEL", "tripo3d/p2/image-to-3d")
MESH_FACES = int(os.environ.get("MESH_FACES", "3000"))      # low-poly on purpose: retro look, fast renders
MESH_TEXTURE = int(os.environ.get("MESH_TEXTURE", "256"))   # textures shrunk to this many pixels, unfiltered

# Clarity check: a score from 1 to 10; below CLARITY_MIN the writer rewrites
# the lines the test viewer did not understand. 0 turns it off.
# A major problem (the idea or the situation gets lost on one line) is always
# fixed, whatever the score. CLARITY_ROUNDS = how many rewrites at most.
CLARITY_MIN = int(os.environ.get("CLARITY_MIN", "8"))
CLARITY_ROUNDS = int(os.environ.get("CLARITY_ROUNDS", "2"))

# Long-form videos (b2a/longform.py): the story outline and every part are
# written on LONG_WRITER_MODEL and checked by a strict editor on LONG_REVIEW_MODEL.
# A part scoring under LONG_REVIEW_MIN (or with an error) is rewritten once.
LONG_WRITER_MODEL = os.environ.get("LONG_WRITER_MODEL", "claude-fable-5-2")
LONG_WRITER_EFFORT = os.environ.get("LONG_WRITER_EFFORT", "high")
LONG_REVIEW_MODEL = os.environ.get("LONG_REVIEW_MODEL", "claude-fable-5-2")
LONG_REVIEW_EFFORT = os.environ.get("LONG_REVIEW_EFFORT", "high")
LONG_REVIEW_MIN = int(os.environ.get("LONG_REVIEW_MIN", "8"))
LONG_WPM = int(os.environ.get("LONG_WPM", "140"))          # spoken words per minute
LONG_SUBTITLES = os.environ.get("LONG_SUBTITLES", "1") != "0"
LONG_MUSIC_VOLUME = float(os.environ.get("LONG_MUSIC_VOLUME", "0.10"))  # quieter under long talks
LONG_RENDER_RES = (640, 360)   # Blender size for 16:9, scaled up with hard pixels like the Shorts

# --- voice ---------------------------------------------------------------
# auto: ElevenLabs when ELEVENLABS_API_KEY is set, else the free local voice.
TTS_BACKEND = os.environ.get("TTS_BACKEND", "auto")  # auto | elevenlabs | piper
# The default cast (The Courage to Be Disliked). Every book can have its own
# cast and voices in its book.json, see b2a/cast.py; ELEVENLABS_VOICE_<KEY>
# overrides the voice of that speaker in every book.
SPEAKERS = ["narrator", "philosopher", "youth"]
# ElevenLabs voice ids per speaker (defaults: Brian, George, Liam).
ELEVENLABS_VOICES = {
    "narrator": os.environ.get("ELEVENLABS_VOICE_NARRATOR", "nPczCjzI2devNBz1zQrb"),
    "philosopher": os.environ.get("ELEVENLABS_VOICE_PHILOSOPHER", "JBFqnCBsd6RMkjVDRZzb"),
    "youth": os.environ.get("ELEVENLABS_VOICE_YOUTH", "TX3LPaxmHKxFdv7VOQHJ"),
}
# Eleven v4 acts out delivery tags like [sighs] and [pause]. If the account or
# the endpoint refuses it, the fallback model reads the plain line instead.
ELEVENLABS_MODEL = os.environ.get("ELEVENLABS_MODEL", "eleven_v4")
ELEVENLABS_FALLBACK_MODEL = os.environ.get("ELEVENLABS_FALLBACK_MODEL", "eleven_multilingual_v2")
# Voice models the dashboard can choose from: id -> (name, credits per character).
# v4 is the newest and most expressive; Flash/Turbo cost half but read tags as words.
ELEVENLABS_MODELS = {
    "eleven_v4": ("Eleven v4 (newest, acts out [tags])", 1.0),
    "eleven_v3": ("Eleven v3 (acts out [tags])", 1.0),
    "eleven_multilingual_v2": ("Multilingual v2 (older, no tags)", 1.0),
    "eleven_flash_v2_5": ("Flash v2.5 (fast, half price, no tags)", 0.5),
}
ELEVENLABS_STABILITY = float(os.environ.get("ELEVENLABS_STABILITY", "0.5"))  # 0.5 = natural; lower acts more but swings in volume
# Speakers of the free voice model for the same three roles.
PIPER_SPEAKERS = {"narrator": None, "philosopher": 5, "youth": 19}
PIPER_MODEL = os.environ.get("PIPER_MODEL", str(ROOT / "voices" / "en-us-libritts-high.onnx"))
_speaker = os.environ.get("PIPER_SPEAKER", "8")
PIPER_SPEAKER = int(_speaker) if _speaker else None
PIPER_LENGTH_SCALE = float(os.environ.get("PIPER_LENGTH_SCALE", "1.18"))

# --- output --------------------------------------------------------------
WIDTH, HEIGHT, FPS = 1080, 1920, 30
LONG_WIDTH, LONG_HEIGHT = 1920, 1080      # long-form videos (b2a/longform.py)
MUSIC_VOLUME = float(os.environ.get("MUSIC_VOLUME", "0.16"))
# Retro sound effects (b2a/sfx.py). 0 turns them off.
SFX_VOLUME = float(os.environ.get("SFX_VOLUME", "0.25"))
SFX_VARY = os.environ.get("SFX_VARY", "1") != "0"   # 0 = always the same variant of each sound
# sfxr: made in code, free (default). elevenlabs: ElevenLabs sound generation,
# made once per sound with ELEVENLABS_API_KEY and cached.
SFX_BACKEND = os.environ.get("SFX_BACKEND", "sfxr")
# Music ducks under the voice (sidechain). 0 turns it off; higher ducks harder.
MUSIC_DUCK = float(os.environ.get("MUSIC_DUCK", "4"))

# --- music ---------------------------------------------------------------
# auto: ElevenLabs Music when ELEVENLABS_API_KEY is set, else ACE-Step when ACESTEP_URL is set (own GPU service,
# see musicgen/), else
# the chiptune composed in code. Generated tracks are kept in a library per
# mood and reused, so the GPU only works until the library is full.
MUSIC_BACKEND = os.environ.get("MUSIC_BACKEND", "auto")  # auto | elevenlabs | acestep | chiptune
ACESTEP_URL = os.environ.get("ACESTEP_URL", "").rstrip("/")
ACESTEP_API_KEY = os.environ.get("ACESTEP_API_KEY", "")
ACESTEP_TIMEOUT = float(os.environ.get("ACESTEP_TIMEOUT", "900"))   # seconds per track
MUSIC_PER_MOOD = int(os.environ.get("MUSIC_PER_MOOD", "4"))          # library size per mood

# --- trend research (b2a/trends.py) ---------------------------------------
# YouTube (yt-dlp) and Reddit are free. With SCRAPECREATORS_API_KEY TikTok and
# YouTube search are added (about 1 credit per search).
TRENDS_MAX_AGE_DAYS = int(os.environ.get("TRENDS_MAX_AGE_DAYS", "14"))
TAIL_SECONDS = 0.5  # silence after the last word

# USD prices for the cost estimate stored with every Short. Claude list prices
# per million tokens (input, output); a model not in this list uses the
# PRICE_LLM_* fallback. The voice price is an assumption: set it to what your
# ElevenLabs plan really charges per 1,000 characters.
MODEL_PRICES = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-opus-4-8": (5.0, 25.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-2": (8.0, 40.0),
}
PRICES = {
    # USD per 1000 ElevenLabs credits. Creator plan: $8.25/month (annual, first year)
    # for 121k credits = $0.068. Monthly Creator $22 = $0.18; pay as you go API $0.08.
    "tts_per_1k_chars": float(os.environ.get("PRICE_TTS_PER_1K_CHARS", "0.068")),
    "llm_in_per_mtok": float(os.environ.get("PRICE_LLM_IN_PER_MTOK", "5")),
    "llm_out_per_mtok": float(os.environ.get("PRICE_LLM_OUT_PER_MTOK", "25")),
}


def model_price(model: str) -> tuple[float, float]:
    """(input, output) USD per million tokens."""
    return MODEL_PRICES.get(model, (PRICES["llm_in_per_mtok"], PRICES["llm_out_per_mtok"]))
