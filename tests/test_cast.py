"""Every book has its own style and cast, with fixed looks and voices."""
import json

import pytest

from b2a import assets, cast, clarity, config, llm, plan, script as script_mod, server, voice

MEDITATIONS = script_mod.load_book("meditations")


@pytest.fixture(autouse=True)
def _library(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("ASSET_PREVIEWS", "0")


def test_every_book_has_a_valid_cast_with_voices_and_looks():
    styles = set()
    for slug in server.all_books():
        book = script_mod.load_book(slug)
        styles.add(cast.style(book))
        chars = cast.characters(book)
        assert chars and book.get("style") in cast.STYLES
        voices = cast.voices(book)
        assert set(voices) == set(cast.speakers(book)) and all(v["elevenlabs"] for v in voices.values())
        for key, c in chars.items():
            assert c.get("name") and c.get("personality") and c.get("prompt")
            if key not in assets.BUILTIN["character"]:
                assets.check_recipe("character", c["look"])     # a fixed, valid look
        if cast.style(book) == "dialogue":
            assert len(chars) == 2
    assert styles == {"dialogue", "story", "solo"}
    # only the dialogue book of the Courage to Be Disliked uses the youth and the philosopher
    duo = [s for s in server.all_books() if {"youth", "philosopher"} <= set(script_mod.load_book(s)["characters"])]
    assert duo == ["courage-to-be-disliked"]


def test_cast_looks_are_saved_once_and_locked():
    assert cast.ensure_assets(MEDITATIONS) == ["emperor"]
    emperor = assets.get("character", "emperor")
    assert emperor["locked"] and emperor["cast_of"] == ["meditations"] and emperor["version"] == 1
    assert cast.ensure_assets(MEDITATIONS) == []                  # same look: nothing changes
    with pytest.raises(ValueError, match="locked"):
        assets.mark_rebuild("character", "emperor", "make him blue")
    # a stager asking for "an emperor" as a new extra in another book does not get him by tags
    assert assets.find("character", "roman_ruler", "an emperor in a purple coat", ["emperor"]) is None
    # changing the look in book.json updates it and keeps the old one
    book = json.loads(json.dumps(MEDITATIONS))
    book["characters"]["emperor"]["look"]["top"] = "#123456"
    assert cast.ensure_assets(book) == ["emperor"]
    emperor = assets.get("character", "emperor")
    assert emperor["version"] == 2 and emperor["recipe"]["top"] == "#123456" and emperor["history"]


def test_writer_gets_the_books_own_style_and_cast():
    episode = plan.episodes("meditations")[0]
    seen = {}

    def fake(system, messages, max_tokens=16000, model=None, effort=None, step="script"):
        seen.setdefault(step, []).append({"system": system, "messages": messages})
        if step == "script":
            if len(seen["script"]) == 1:   # first try uses the youth: not in this book
                return json.dumps({"scenes": [{"speaker": "youth", "narration": "x " * 10}] * 9})
            return json.dumps({"idea": "i", "scenes": [{"speaker": "emperor", "narration": "word " * 11,
                                                        "image": "the emperor at his desk"}] * 9})
        if step == "staging":
            return json.dumps({"stages": [{"set": "study", "actors": [{"who": "emperor", "pos": [0, 0]}],
                                           "camera": {"move": "static", "target": [0, 0, 0.8], "dist": 3.4}}] * 9})
        raise AssertionError(step)

    import b2a.llm as llm_mod
    old = llm_mod.ask
    llm_mod.ask = fake
    try:
        script = script_mod.write_script(MEDITATIONS, episode)
    finally:
        llm_mod.ask = old
    writer = seen["script"][0]["system"]
    assert 'STYLE "solo"' in writer and "The Emperor" in writer and "The Youth" not in writer
    assert "'youth' is not in this book's cast" in seen["script"][1]["messages"][-1]["content"]
    assert "never put a recurring" in seen["staging"][0]["system"] and "THE EMPEROR" in seen["staging"][0]["system"]
    assert script["style"] == "solo" and script["voices"]["emperor"]["elevenlabs"] == "onwK4e9ZLuTAKqWW03F9"
    assert assets.get("character", "emperor")["locked"]       # made before staging


def test_staging_refuses_a_recurring_character_from_another_book(monkeypatch):
    cast.ensure_assets(MEDITATIONS)
    script = {"scenes": [{"speaker": "emperor", "narration": "Hello there friend.", "image": ""}] * 5}
    answers = [{"stages": [{"set": "study", "actors": [{"who": "emperor", "pos": [0, 0]},
                                                       {"who": "youth", "pos": [1, 0]}]}] * 5},
               {"stages": [{"set": "study", "actors": [{"who": "emperor", "pos": [0, 0]}]}] * 5}]
    calls = []

    def fake(system, messages, max_tokens=16000, model=None, effort=None, step="script"):
        calls.append(messages[-1]["content"])
        return json.dumps(answers.pop(0))

    monkeypatch.setattr(llm, "ask", fake)
    script_mod.stage_scenes(script, MEDITATIONS)
    assert "'youth' is a recurring character of another book" in calls[1]


def test_each_speaker_gets_the_voice_of_the_books_cast():
    script = {"voices": cast.voices(MEDITATIONS), "scenes": []}
    assert voice.voice_for(script, "emperor", "elevenlabs") == "onwK4e9ZLuTAKqWW03F9"
    assert voice.voice_for(script, "emperor", "piper") == 250
    assert voice.speaker_of({"speaker": "emperor"}, script) == "emperor"
    assert voice.speaker_of({"speaker": "stranger"}, script) == "narrator"
    # the old default cast still works without voices in the script
    assert voice.voice_for({}, "youth", "elevenlabs") == config.ELEVENLABS_VOICES["youth"]


def test_dialogue_format_fits_a_book_without_a_second_speaker():
    assert "host argues with the viewer" in plan.format_text("dialogue", "solo")
    assert plan.format_text("dialogue", "dialogue") == plan.FORMATS["dialogue"]


REAL_MEDITATIONS = [   # the real Short of 2026-11-28 (med1-01), written for the youth and the philosopher
    ("youth", "My boss just texted: 'We need to talk.' I'm fired."),
    ("narrator", "Two a.m. He's already planning how to tell his parents."),
    ("philosopher", "Read me the text again."),
    ("youth", "'We need to talk.' It's ruining my night!"),
    ("philosopher", "Which of those four words says 'fired'?"),
    ("youth", "The vibe says fired."),
    ("narrator", "Across town, his coworker got the same text. She shrugged and slept."),
    ("youth", "Then she's clueless! She'll get fired too!"),
    ("philosopher", "Same four words. Only one of you is awake."),
    ("youth", "Fine, genius. Then what's ruining my night?"),
    ("philosopher", "The text didn't hurt you. What you told yourself about it did."),
    ("narrator", "Last time a text scared you... what did you tell yourself?"),
]


def test_free_checks_flag_jargon_long_lines_and_the_wrong_style():
    script = {"scenes": [{"speaker": s, "narration": line} for s, line in REAL_MEDITATIONS]}
    problems = clarity.lint(script, MEDITATIONS)
    style = [p for p in problems if p["line"] is None]
    assert style and style[0]["severity"] == "major" and "one host" in style[0]["problem"]
    script["scenes"][4]["narration"] = "Your judgment about externals is the real dichotomy here."
    words = [p for p in clarity.lint(script, MEDITATIONS) if p["line"] == 5]
    assert words[0]["severity"] == "major" and "dichotomy" in words[0]["problem"]
    long = {"scenes": [{"speaker": "emperor", "narration": "one two three four five six seven eight nine ten "
                                                          "eleven twelve thirteen fourteen fifteen"}]}
    assert any("at most 13" in p["problem"] for p in clarity.lint(long, MEDITATIONS))
