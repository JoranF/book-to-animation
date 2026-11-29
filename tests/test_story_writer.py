"""Story-arc episodes: the writer gets the story rules, the stager may cut a line into shots."""
import json

import pytest

from b2a import config, llm, pipeline, plan, script as script_mod

BOOK = script_mod.load_book("courage-to-be-disliked")
EXAMPLE = json.loads((config.BOOKS_DIR / "courage-to-be-disliked" / "examples" / "n2-06.json").read_text())
POC = json.loads((config.ROOT / "examples" / "story-yellow-house" / "script.json").read_text())
PART1 = plan.find_episode("courage-to-be-disliked", "n3-10")
PART2 = plan.find_episode("courage-to-be-disliked", "n3-11")


def story_lines():
    scenes = [{"speaker": "narrator", "narration": s["narration"], "image": "a street | a face"}
              for s in POC["scenes"]]
    return {"idea": "What others think is their task.", "title": "The yellow house", "hook": scenes[0]["narration"],
            "plan": {"idea": "x", "hook": "y"}, "scenes": scenes}


def plain_stages():
    base = [s["stage"] for s in EXAMPLE["scenes"]]
    return [json.loads(json.dumps(base[i % len(base)])) for i in range(len(POC["scenes"]))]


class Fake:
    def __init__(self, stage_answers):
        self.calls, self.stage_answers = [], list(stage_answers)

    def __call__(self, system, messages, max_tokens=16000, model=None, effort=None, step="script"):
        self.calls.append({"step": step, "system": system, "messages": messages})
        llm.record(step, model, 10, 20)
        if step in ("script", "script_fix"):
            return json.dumps(story_lines())
        if step == "clarity":
            return json.dumps({"understood": "u", "situation": "s", "score": 9, "problems": []})
        if step == "staging":
            return json.dumps(self.stage_answers.pop(0))
        raise AssertionError(step)


def with_shots(at=4):
    stages = plain_stages()
    second = json.loads(json.dumps(stages[0]))
    second["camera"] = {"move": "push_in", "target": [0, 0, 1], "dist": 3}
    stages[0] = {"shots": [{"at_word": 0, **stages[0]}, {"at_word": at, **second}]}
    return {"bible": {"places": {"Elm Lane": "town"}}, "stages": stages}


@pytest.fixture
def clarity_on(monkeypatch):
    monkeypatch.setattr(config, "CLARITY_MIN", 7)


def test_story_arc_gets_story_rules_shots_and_a_bible(monkeypatch, clarity_on):
    fake = Fake([with_shots()])
    monkeypatch.setattr(llm, "ask", fake)
    script = script_mod.write_script(BOOK, {**PART1, "previously": ""})
    step = lambda name: next(c for c in fake.calls if c["step"] == name)  # noqa: E731
    writer, check, stager = step("script"), step("clarity"), step("staging")
    assert "STORY ARC" in writer["system"] and "part 1 of 2" in writer["system"]
    assert "retell the plot" in check["messages"][0]["content"]
    assert "STORY MODE" in stager["system"] and '{"shots": [{"at_word": 0' in stager["system"]
    first = script["scenes"][0]
    assert [s["at_word"] for s in first["shots"]] == [0, 4] and first["stage"] is first["shots"][0]["stage"]
    assert script["bible"] == {"places": {"Elm Lane": "town"}} and script["format"] == "story_arc"


def test_other_formats_stay_one_stage_per_line(monkeypatch, clarity_on):
    fake = Fake([{"stages": plain_stages()}])
    monkeypatch.setattr(llm, "ask", fake)
    monkeypatch.setattr(script_mod, "validate_dialogue", lambda data, book=None, story=False: data)
    script_mod.write_script(BOOK, {**PART1, "format": "reframe"})
    assert "STORY ARC" not in fake.calls[0]["system"] and "STORY MODE" not in fake.calls[2]["system"]


def test_a_cut_too_close_to_the_end_is_sent_back(monkeypatch, clarity_on):
    words = len(POC["scenes"][0]["narration"].split())
    fake = Fake([with_shots(at=words - 1), with_shots(at=4)])
    monkeypatch.setattr(llm, "ask", fake)
    script_mod.write_script(BOOK, PART1)
    staging = [c for c in fake.calls if c["step"] == "staging"]
    assert len(staging) == 2 and "at_word" in staging[1]["messages"][-1]["content"]


def test_part_two_waits_for_part_one_and_gets_its_lines(monkeypatch, tmp_path):
    made = plan.next_episode("courage-to-be-disliked", {e["id"] for e in plan.episodes("courage-to-be-disliked")}
                             - {"n3-10", "n3-11"})
    assert made["id"] == "n3-10"                     # part 2 is not picked before part 1
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    job = tmp_path / "shorts" / "a"
    job.mkdir(parents=True)
    (job / "meta.json").write_text(json.dumps({"id": "a", "book": "courage-to-be-disliked", "episode": "n3-10"}))
    (job / "script.json").write_text(json.dumps({"scenes": [{"narration": "He played."}, {"narration": "Nobody came."}]}))
    assert pipeline.previous_part("courage-to-be-disliked", "n3-10") == "He played. Nobody came."
    rules = script_mod.story_rules({**PART2, "previously": "He played. Nobody came."})
    assert "part 2 of 2" in rules and "He played. Nobody came." in rules and "Do NOT give the payoff" not in rules


def test_free_topics_never_become_stories_unless_chosen():
    assert all(plan.adhoc_episode("t", "i", n)["format"] != "story_arc" for n in range(20))
    assert plan.adhoc_episode("t", "i", 0, "story_arc")["format"] == "story_arc"


def test_a_narrated_story_passes_the_style_lint_of_a_dialogue_book():
    from b2a import clarity
    lines = story_lines()
    assert not [p for p in clarity.lint(lines, BOOK, story=True) if "story" in p["problem"]]
    assert [p for p in clarity.lint(lines, BOOK) if "dialogue" in p["problem"]]
