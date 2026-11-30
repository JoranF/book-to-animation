"""Long videos after they are finished: A/B packaging, feedback from the dashboard, dips and the playbook."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from b2a import config, learn, llm, longform, longlearn


def finished(long_id_holder=None) -> dict:
    data = longform.create("courage-to-be-disliked", "Why you live for approval", minutes=12)

    def change(d):
        d["outline"] = {"title": "Why you live for other people's approval", "title_options": ["The approval trap", ""],
                        "thumbnail_text": "WHOSE TASK?", "thumbnail_options": ["STOP PLEASING"], "tags": ["adler", "philosophy"],
                        "promise": "p", "idea": "i", "story": "s", "parts": [{"title": "Cold open"}, {"title": "Tasks"},
                                                                                {"title": "Freedom"}]}
        line = "one two three four five six seven eight nine ten"
        d["parts"] = [{"index": i, "title": t, "status": "approved", "video": f"part_{i + 1:02d}/part.mp4",
                       "script": {"scenes": [{"speaker": "youth", "narration": f"[sighs] {line} part{i} s{n}"} for n in range(4)]}}
                      for i, t in enumerate(["Cold open", "Tasks", "Freedom"])]
        d["final"] = {"video": "long.mp4", "thumbnail": "thumb.jpg", "duration": 600.0,
                      "chapters": [[0.0, "Cold open"], [200.0, "Tasks"], [400.0, "Freedom"]],
                      "description": "About approval.\n\nChapters\n0:00 Cold open", "title": "Why you live for other people's approval"}
        d["status"] = "done"
    return longform.update(data["id"], change)


@pytest.fixture
def data(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    return finished()


def fake_thumb(made):
    def make(data, dest: Path, text=None, part=None):
        dest.write_bytes(b"jpg")
        made.append((dest.name, text, part))
        return dest
    return make


def test_package_gives_up_to_three_versions_and_makes_missing_thumbnails(data):
    made = []
    pkg = longlearn.package(data["id"], make_thumb=fake_thumb(made))
    assert [v["arm"] for v in pkg["variants"]] == ["A", "B"]          # the empty third title is dropped
    assert pkg["variants"][0] == {"arm": "A", "title": "Why you live for other people's approval",
                                  "thumb_text": "WHOSE TASK?", "thumb": "thumb.jpg"}
    assert pkg["variants"][1]["title"] == "The approval trap" and pkg["variants"][1]["thumb"] == "thumb_b.jpg"
    assert made == [("thumb.jpg", "WHOSE TASK?", None), ("thumb_b.jpg", "STOP PLEASING", 1)]   # B shows a later part
    assert pkg["tags"] == ["adler", "philosophy"] and pkg["duration"] == 600.0
    longlearn.package(data["id"], make_thumb=fake_thumb(made))
    assert len(made) == 2                                              # made once


def test_package_refuses_an_unfinished_video(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    d = longform.create("courage-to-be-disliked", "Unfinished topic", minutes=12)
    with pytest.raises(ValueError):
        longlearn.package(d["id"])


def curve(drop_at: float) -> list:
    pts = []
    for i in range(101):
        x = i / 100
        y = 1.0 - 0.3 * x - (0.25 if x > drop_at else 0)
        pts.append([x, round(y, 4), None])
    return pts


def test_feedback_is_kept_and_dips_point_at_the_part_and_line(data):
    longlearn.save_feedback(data["id"], {"views": 1200, "watch_pct": 41.0, "duration": 600.0, "retention": curve(0.5)},
                            {"winner": "B", "score_unit": "watch min per 1k impressions",
                             "arms": [{"arm": "A", "title": "x", "thumb_text": "y", "score": 30.0, "ctr": 4.1},
                                      {"arm": "B", "title": "z", "thumb_text": "w", "score": 41.0, "ctr": 5.2}]})
    d = longform.load(data["id"])
    f = longlearn.findings(d)
    assert f["views"] == 1200 and f["intro_30s"] == pytest.approx(98.5, abs=0.1)
    dip = f["dips"][0]
    assert dip["at"] == 300 and dip["lost"] == pytest.approx(25.3, abs=0.5)
    assert dip["part"] == 2 and dip["part_title"] == "Tasks"
    assert "part1" in dip["line"] and "[sighs]" not in dip["line"]
    text = longlearn.findings_text([f])
    assert "dip at 5:00" in text and "winner B" in text and "CTR 5.2%" in text


def test_writers_get_the_learnings_and_the_playbook_needs_two_videos(data, monkeypatch):
    assert longlearn.text() == ""                 # nothing posted yet
    longlearn.save_feedback(data["id"], {"views": 900, "watch_pct": 38.0, "duration": 600.0, "retention": curve(0.3)}, {})
    assert "Our posted long videos (1" in longlearn.text()
    asked = []
    monkeypatch.setattr(llm, "ask", lambda system, messages, *a, **k: asked.append(messages[0]["content"])
                        or "- Open on the problem\n- Shorter part 2\nnoise")
    assert longlearn.refresh_playbook() is None      # one video is not enough
    second = finished()
    longlearn.save_feedback(second["id"], {"views": 400, "watch_pct": 30.0, "duration": 600.0, "retention": curve(0.7)}, {})
    learn.add_note("Never open with a question")
    pb = longlearn.refresh_playbook()
    assert pb["rules"] == ["- Open on the problem", "- Shorter part 2"] and pb["videos"] == 2
    assert "Never open with a question" in asked[0]
    assert longlearn.refresh_playbook() is None      # at most once a day
    assert "Open on the problem" in longform._learned()


def test_server_package_feedback_and_sent(data, monkeypatch):
    from b2a import server
    monkeypatch.setenv("APP_PASSWORD", "pw")
    monkeypatch.setattr(longform, "make_thumbnail", fake_thumb([]))
    monkeypatch.setattr(longlearn, "refresh_in_background", lambda: None)
    c = TestClient(server.app)
    c.auth = ("studio", "pw")
    r = c.get(f"/api/longs/{data['id']}/package")
    assert r.status_code == 200, r.text
    assert len(r.json()["variants"]) == 2
    r = c.patch(f"/api/longs/{data['id']}/feedback", json={"analytics": {"views": 50, "duration": 600.0}})
    assert r.status_code == 200 and r.json()["findings"]["views"] == 50
    r = c.post(f"/api/longs/{data['id']}/sent", json={"url": "https://youtu.be/abcdefghijk", "video_id": "abcdefghijk",
                                                       "privacy": "public"})
    assert r.json()["published"]["video_id"] == "abcdefghijk"
    row = next(x for x in c.get("/api/longs").json()["longs"] if x["id"] == data["id"])
    assert row["published"]["url"].endswith("abcdefghijk") and row["views"] == 50
    assert c.get("/api/longs-learnings").json()["min_videos"] == longlearn.LONG_PLAYBOOK_MIN


def test_auto_next_starts_the_first_planned_topic_then_waits(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    out = longlearn.auto_next("courage-to-be-disliked", 14)
    assert out["started"] and out["topic"] == "Why you can't stop caring what people think"
    d = longform.load(out["id"])
    assert d["auto_approve"] and d["minutes"] == 14
    again = longlearn.auto_next("courage-to-be-disliked")
    assert not again["started"] and again["id"] == out["id"]          # one at a time
    longform.update(out["id"], lambda x: x.update(status="done"))
    assert not longlearn.auto_next("courage-to-be-disliked")["started"]   # done but not on YouTube yet
    longlearn.mark_published(out["id"], {"url": "https://youtu.be/x", "video_id": "x"})
    nxt = longlearn.auto_next("courage-to-be-disliked")
    assert nxt["started"] and nxt["topic"] != out["topic"]


def test_auto_next_retries_a_failed_video_three_times(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    first = longlearn.auto_next("courage-to-be-disliked")
    for _ in range(3):
        longform.update(first["id"], lambda x: x.update(status="failed", error="boom"))
        assert longlearn.auto_next("courage-to-be-disliked")["retried"]
    longform.update(first["id"], lambda x: x.update(status="failed", error="boom"))
    out = longlearn.auto_next("courage-to-be-disliked")
    assert out["started"] and out["id"] != first["id"]


def test_server_auto_long(monkeypatch, tmp_path):
    from b2a import server
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("APP_PASSWORD", "pw")
    queued = []
    monkeypatch.setattr(server, "queue_long", queued.append)
    c = TestClient(server.app)
    c.auth = ("studio", "pw")
    r = c.post("/api/longs-auto", json={})
    assert r.status_code == 200 and r.json()["started"] and queued == [r.json()["id"]]
