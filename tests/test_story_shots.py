"""Story mode: one line can be cut into several camera shots."""
import json

import pytest

from b2a import config, script as script_mod, sfx, voice

BOOK = script_mod.load_book("courage-to-be-disliked")
EXAMPLE = json.loads((config.BOOKS_DIR / "courage-to-be-disliked" / "examples" / "n2-06.json").read_text())


def story():
    s = json.loads(json.dumps(EXAMPLE))
    first = s["scenes"][0]
    wide = json.loads(json.dumps(first["stage"]))
    close = {**json.loads(json.dumps(first["stage"])), "camera": {"move": "push_in", "focus": "youth"}}
    first["shots"] = [{"at_word": 0, "stage": wide}, {"at_word": 3, "stage": close}]
    return s


def timed(script):
    words, t = [], 0.0
    for scene in script["scenes"]:
        for w in scene["narration"].split():
            words.append({"text": w, "start": t, "end": t + 0.3})
            t += 0.3
        t += 0.2
    return words, t


def test_shots_are_checked_and_the_first_is_the_scene_stage():
    s = script_mod.validate(story(), BOOK)
    first = s["scenes"][0]
    assert first["stage"] is first["shots"][0]["stage"]
    assert first["shots"][1]["stage"]["camera"]["target"]     # focus was turned into a target


@pytest.mark.parametrize("bad", [[{"at_word": 0}, {"at_word": 0}], [{"at_word": 0}, {"at_word": 999}],
                                 [{"at_word": 0}] * 6])
def test_bad_shot_cuts_are_refused(bad):
    s = story()
    s["scenes"][0]["shots"] = bad
    with pytest.raises(ValueError):
        script_mod.validate(s, BOOK)


def test_expand_cuts_on_the_word_and_keeps_scenes_without_shots():
    s = script_mod.validate(story(), BOOK)
    words, total = timed(s)
    times = voice.scene_times(s, words, total)
    shot_script, shot_times = voice.expand_shots(s, words, times)
    assert len(shot_script["scenes"]) == len(s["scenes"]) + 1
    assert shot_times[0][0] == times[0][0] and shot_times[1][1] == times[0][1]
    assert shot_times[1][0] == pytest.approx(words[3]["start"] - 0.08)
    assert shot_times[2:] == times[1:]
    tokens = s["scenes"][0]["narration"].split()
    assert shot_script["scenes"][0]["narration"] == " ".join(tokens[:3])
    assert shot_script["scenes"][1]["line_start"] is False
    # only real line changes get a whoosh, not every camera cut
    whooshes = [c for c in sfx.cues(shot_script, shot_times) if c["kind"] == "whoosh"]
    assert len(whooshes) == len(s["scenes"]) - 2


def test_no_shots_means_nothing_changes():
    s = script_mod.validate(json.loads(json.dumps(EXAMPLE)), BOOK)
    words, total = timed(s)
    times = voice.scene_times(s, words, total)
    assert voice.expand_shots(s, words, times) == (s, times)
