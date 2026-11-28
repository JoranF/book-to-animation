"""Who is in a book's Shorts, and how they talk: the cast and the style per book.

Not every book is a dialogue between a philosopher and a youth. Each
books/<slug>/book.json chooses a "style" and its own recurring "characters":

- "dialogue": two characters really talk to each other (The Courage to Be
  Disliked: the philosopher and the youth; The Prince: an advisor and a new boss).
- "story": a narrator tells a tiny story about one recurring main character,
  who has a few short lines of their own.
- "solo": one recurring host talks straight to the viewer.

Every character has a name, a role, a personality, a look and a voice. The
look is a fixed recipe, saved once in the asset library and locked, so the
character looks the same in every episode of that book. The voice is an
ElevenLabs voice id (an env var ELEVENLABS_VOICE_<KEY> wins) plus a speaker
number for the free Piper voice. A book.json without "style" is a dialogue
between the philosopher and the youth, as before.
"""
from __future__ import annotations

import os
from typing import Any

from . import config

STYLES: dict[str, str] = {
    "dialogue": """STYLE "dialogue": the Short is a CONVERSATION between {a} and \
{b}, not a lecture. At least half of the scenes are the two of them talking \
to each other, and each line reacts to the line before it. {a_name} says what \
most viewers think, pushes back, jokes, gets it wrong (the way the viewer \
would). {b_name} answers short, with a question back or a twist. The narrator \
only does quick set-ups and bridges (at most 3 lines; the hook may be a \
character line instead).""",
    "story": """STYLE "story": the narrator tells one tiny story about {a}, \
start to finish, in the present tense ("{a_name} opens the fridge..."). The \
narrator carries most lines and talks to the viewer as "you" when the idea \
lands. {a_name} has 2 to 4 short lines of their own (what they think out loud, \
an excuse, a reaction) so the story feels alive. Other people in the story \
can be on screen but do not speak.""",
    "solo": """STYLE "solo": {a} talks straight to the viewer, like a host on \
their own channel. {a_name} speaks almost every line; at most 2 narrator \
lines. Make it a two-way talk: {a_name} says out loud what the viewer is \
thinking ("You're thinking: easy for you to say.") and answers it. Other \
people can act the situation out on screen but do not speak.""",
}

ROLES = ("asks", "answers", "main", "host")


def style(book: dict[str, Any]) -> str:
    value = book.get("style")
    return value if value in STYLES else "dialogue"


def characters(book: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The book's recurring characters, each with name, role, personality, prompt, voice."""
    return dict(book.get("characters") or {})


def speakers(book: dict[str, Any]) -> list[str]:
    """Who may have a line in this book: the narrator and the book's characters."""
    return ["narrator", *characters(book)]


def _lead(book: dict[str, Any]) -> tuple[str, str | None]:
    """(main character, second character) as the style rules name them."""
    chars = characters(book)
    keys = list(chars)
    by_role = {c.get("role"): k for k, c in chars.items()}
    if style(book) == "dialogue":
        a = by_role.get("asks") or ("youth" if "youth" in chars else keys[0])
        b = by_role.get("answers") or next((k for k in keys if k != a), a)
        return a, b
    return by_role.get("host") or by_role.get("main") or keys[0], None


def style_rules(book: dict[str, Any]) -> str:
    chars = characters(book)
    a, b = _lead(book)
    name = lambda k: chars.get(k, {}).get("name", k) if k else ""  # noqa: E731
    return STYLES[style(book)].format(a=f'"{a}" ({name(a)})', a_name=name(a),
                                      b=f'"{b}" ({name(b)})' if b else "", b_name=name(b))


def describe(book: dict[str, Any]) -> str:
    """The cast for the writer: who they are and how they talk."""
    lines = []
    for key, c in characters(book).items():
        who = f'- "{key}" ({c.get("name", key)})'
        if c.get("personality"):
            who += f": {c['personality']}"
        lines.append(who)
    lines.append('- "narrator": an off-screen voice for set-ups and bridges, never on screen.')
    return "\n".join(lines)


def looks(book: dict[str, Any]) -> str:
    """The cast for the 3D stager: what everyone looks like."""
    return "\n".join(f'- "{key}": {c.get("prompt") or c.get("name", key)}' for key, c in characters(book).items())


def voices(book: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """{speaker: {"elevenlabs": voice id, "piper": speaker number or None}} for every speaker."""
    out: dict[str, dict[str, Any]] = {}
    narrator = book.get("narrator") or {}
    entries = {"narrator": narrator.get("voice") or {}, **{k: c.get("voice") or {} for k, c in characters(book).items()}}
    for key, voice in entries.items():
        env = os.environ.get(f"ELEVENLABS_VOICE_{key.upper()}")
        eleven = env or voice.get("elevenlabs") or config.ELEVENLABS_VOICES.get(key) or config.ELEVENLABS_VOICES["narrator"]
        piper = voice.get("piper", config.PIPER_SPEAKERS.get(key))
        out[key] = {"elevenlabs": eleven, "piper": piper}
    return out


def ensure_assets(book: dict[str, Any]) -> list[str]:
    """Save the look of every cast member that is not in the built-in kit to the
    asset library, locked, so every episode shows the same character. Returns
    the names that were made or updated now."""
    from . import assets
    changed = []
    for key, c in characters(book).items():
        if key in assets.BUILTIN["character"] or not c.get("look"):
            continue
        if assets.ensure_cast(key, c.get("prompt") or c.get("name", key), c["look"], book.get("slug", "")):
            changed.append(key)
    return changed
