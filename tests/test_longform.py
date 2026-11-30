"""Long-form videos: the outline -> parts -> final flow with faked Claude answers and no Blender."""
import json
import re
import subprocess
from pathlib import Path

import pytest

from b2a import config, llm, longform, render, voice

STAGE = {"set": "study",
         "actors": [{"who": "youth", "pos": [-0.6, 0.5], "action": "talk"},
                    {"who": "philosopher", "pos": [0.6, 0.5], "action": "nod"}],
         "camera": {"move": "static", "target": [0, 0, 1.0], "dist": 4.0, "height": 1.3}}


def outline(parts: int = 4) -> dict:
    return {"title": "Why you overthink everything", "title_options": ["a", "b"], "thumbnail_text": "STOP OVERTHINKING",
            "promise": "You learn to stop replaying conversations.", "idea": "You suffer from your story, not the event.",
            "story": "The youth replays a text message all night.", "music_mood": "warm",
            "parts": [{"title": f"Part {i}", "seconds": 60, "purpose": "p", "beats": ["one", "two"],
                       "teaser": "" if i == parts else "next"} for i in range(1, parts + 1)],
            "lessons": ["write it down", "ask what you control", "sleep"], "question": "What do you replay?",
            "description": "A story about overthinking.", "sources": ["Enchiridion, ch. 1 and 5"]}


def part_scenes(n: int = 10) -> dict:
    speakers = ["narrator", "youth", "philosopher"]
    line = "This is a clear and simple line that the viewer hears once and gets."   # 14 words
    return {"scenes": [{"speaker": speakers[i % 3], "narration": line, "image": "the study"} for i in range(n)]}


class FakeClaude:
    def __init__(self, reviews=None):
        self.calls = []
        self.reviews = list(reviews or [])

    def __call__(self, system, messages, max_tokens=16000, model=None, effort=None, step="script"):
        self.calls.append((step, model, messages[-1]["content"]))
        llm.record(step, model or "claude-fable-5-2", 1000, 2000)
        if step in ("long_outline", "long_outline_fix"):
            return json.dumps(outline())
        if step == "long_review":
            score = self.reviews.pop(0) if self.reviews else 9
            problems = [] if score >= 8 else [{"scene": 2, "type": "quote", "severity": "error",
                                                "issue": "invented quote", "fix": "say he taught that"}]
            return json.dumps({"score": score, "problems": problems, "summary": "ok"})
        if step in ("long_part", "long_part_fix"):
            return json.dumps(part_scenes())
        if step == "staging":
            count = len(json.loads(re.search(r"\[.*\]", messages[-1]["content"], re.S).group(0)))
            return json.dumps({"stages": [STAGE] * count})
        raise AssertionError(step)


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "ASSET_MAX_NEW", 0)
    fake = FakeClaude()
    monkeypatch.setattr(llm, "ask", fake)

    def fake_render(data, index, progress=print):
        folder = longform.part_dir(data["id"], index)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "part.mp4").write_bytes(b"x")
        return {"video": f"{folder.name}/part.mp4", "duration": 61.0, "scene_times": [], "voice": "piper",
                "voice_chars": 0, "music": {}, "render_seconds": 1}
    monkeypatch.setattr(longform, "render_part", fake_render)
    monkeypatch.setattr(longform, "assemble", lambda data, progress=print: {"video": "long.mp4", "title": "t"})
    return fake


def run(long_id):
    steps = 0
    while longform.step(long_id, progress=lambda s: None):
        steps += 1
        assert steps < 50
    return longform.load(long_id)


def test_outline_waits_for_the_owner_then_parts_are_written_checked_and_rendered(setup):
    data = longform.create("enchiridion", "Why you overthink everything")
    data = run(data["id"])
    assert data["outline_status"] == "review" and data["status"] == "waiting" and not data["parts"]
    assert data["outline"]["review"]["score"] == 9
    assert {m for step, m, _ in setup.calls if step.startswith("long")} == {"claude-fable-5-2"}

    longform.decide_outline(data["id"], "approve")
    data = run(data["id"])
    assert [p["status"] for p in data["parts"]] == ["review"] * 4
    assert all(p["script"]["review"]["score"] == 9 for p in data["parts"])
    assert all(s["stage"]["set"] == "study" for s in data["parts"][0]["script"]["scenes"])
    # part 2 was written with part 1 as context, so it can continue the story
    part2 = next(c for s, _, c in setup.calls if s == "long_part" and "Now write PART 2" in c)
    assert "PART 1 (Part 1), already written" in part2
    assert sum(longform.cost(data).values()) > 0

    longform.decide_part(data["id"], 2, "redo", "Make the youth funnier")
    data = run(data["id"])
    p2 = data["parts"][1]
    assert p2["status"] == "review" and p2["history"][0]["feedback"] == "Make the youth funnier"
    redo = [c for s, _, c in setup.calls if s == "long_part" and "Now write PART 2" in c][-1]
    assert "REDO" in redo and "Make the youth funnier" in redo
    assert (longform.longs_dir() / data["id"] / "part_02_v1" / "part.mp4").exists()   # old version kept

    for n in range(1, 5):
        longform.decide_part(data["id"], n, "approve")
    data = run(data["id"])
    assert data["status"] == "done" and data["final"]["video"] == "long.mp4"


def test_a_part_that_fails_the_editor_is_rewritten_once(setup, monkeypatch):
    setup.reviews = [9, 5, 9]           # outline ok, part 1 fails, the fix passes
    data = longform.create("enchiridion", "Overthinking", auto_approve=True)
    longform.step(data["id"])           # outline, auto-approved by the editor
    longform.step(data["id"])           # part 1 script
    data = longform.load(data["id"])
    review = data["parts"][0]["script"]["review"]
    assert review["score"] == 9 and review["before"] == 5
    fix = next(c for s, _, c in setup.calls if s == "long_part_fix")
    assert "invented quote" in fix


def test_owner_cannot_change_a_part_that_is_being_made(setup):
    data = longform.create("enchiridion", "Overthinking")
    run(data["id"])
    longform.decide_outline(data["id"], "approve")
    longform.update(data["id"], lambda d: d["parts"][0].update(status="rendering"))
    with pytest.raises(ValueError):
        longform.decide_part(data["id"], 1, "approve")
    with pytest.raises(ValueError):
        longform.decide_outline(data["id"], "redo", "")


def test_landscape_part_render_title_card_and_final_join(tmp_path, monkeypatch):
    """Real FFmpeg: a 16:9 part with subtitles, then the title cards, chapters and thumbnail."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    script = part_scenes(3)
    seconds = 5.0
    voice_file = tmp_path / "voice.mp3"
    render.ffmpeg("-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}", str(voice_file))
    words = voice.even_timings(voice.narration_text(script), seconds)
    times = voice.scene_times(script, words, seconds + config.TAIL_SECONDS)
    clip = tmp_path / "scene.mp4"
    render.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=640x360:r=15:d=2", "-pix_fmt", "yuv420p", str(clip))
    scenes = [{"image": None, "clip": clip}] * 3

    data = {"id": "x1", "outline": {**outline(2), "thumbnail_text": "STOP: 100% OVERTHINKING"},
            "parts": [{"index": 0, "title": "The text message"}, {"index": 1, "title": "Don't panic: it's fine"}]}
    for i in range(2):
        folder = longform.part_dir("x1", i)
        render.render(scenes, times, voice_file, words, None, folder / "work", folder / "part.mp4",
                      size=render.LANDSCAPE, music_volume=0.1)
        data["parts"][i]["video"] = f"{folder.name}/part.mp4"
    assert "Sub," in (longform.part_dir("x1", 0) / "work" / "captions.ass").read_text()

    final = longform.assemble(data, progress=lambda s: None)
    out = longform.longs_dir() / "x1" / "long.mp4"
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(out)],
        capture_output=True, text=True, check=True).stdout)
    video = next(s for s in probe["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1920, 1080)
    expected = 2 * (seconds + config.TAIL_SECONDS) + 2.5
    assert float(probe["format"]["duration"]) == pytest.approx(expected, abs=0.4)
    assert final["chapters"][0] == [0.0, "The text message"] and final["chapters"][1][0] > 5
    assert "0:00 The text message" in final["description"] and "Enchiridion" in final["description"]
    assert (longform.longs_dir() / "x1" / "thumb.jpg").exists()


def test_server_flow(monkeypatch, tmp_path, setup):
    from fastapi.testclient import TestClient
    from b2a import server

    monkeypatch.setenv("APP_PASSWORD", "secret")
    monkeypatch.setattr(server, "jobs", {})
    monkeypatch.setattr(server, "save_jobs", lambda: None)
    client = TestClient(server.app)
    me = ("me", "secret")
    assert "Long videos" in client.get("/longs", auth=me).text
    made = client.post("/api/longs", auth=me, json={"book": "enchiridion", "topic": "Overthinking", "minutes": 10}).json()
    job = server.jobs[f"long:{made['id']}"]
    server.run_long_step(job)
    assert job["status"] == "done"                       # waiting for the owner
    listed = client.get("/api/longs", auth=me).json()
    assert listed["longs"][0]["waiting_for_you"] == 1 and "enchiridion" in listed["ideas"]
    assert client.post(f"/api/longs/{made['id']}/parts/1", auth=me, json={"action": "approve"}).status_code == 409
    ok = client.post(f"/api/longs/{made['id']}/outline", auth=me, json={"action": "approve"})
    assert ok.status_code == 200 and server.jobs[f"long:{made['id']}"]["status"] == "queued"
    assert client.get(f"/longfiles/{made['id']}/long.json", auth=me).status_code == 404
    assert client.get(f"/longfiles/{made['id']}/../../etc/passwd", auth=me).status_code == 404
    assert all(j.get("kind") != "long" for j in client.get("/api/shorts", auth=me).json()["jobs"])
