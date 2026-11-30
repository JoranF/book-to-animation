import json
from pathlib import Path

from b2a import config, overlay, pipeline, render, visuals, voice


def short(i, kind, views=None):
    return {"id": f"s{i:02d}", "overlay": kind, "analytics": {"views": views}}


def test_default_is_ffmpeg_and_nothing_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(overlay, "available", lambda: True)
    assert overlay.mode() == "ffmpeg"
    assert overlay.choose([short(1, "remotion")]) == "ffmpeg"


def test_ab_alternates_and_falls_back_without_remotion(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(overlay, "available", lambda: True)
    overlay.set_mode("ab")
    assert overlay.choose([]) == "remotion"
    assert overlay.choose([short(1, "remotion")]) == "ffmpeg"
    assert overlay.choose([short(2, "ffmpeg"), short(1, "remotion")]) == "remotion"
    assert overlay.choose([short(3, "remotion"), short(2, "remotion"), short(1, "ffmpeg")]) == "ffmpeg"
    monkeypatch.setattr(overlay, "available", lambda: False)
    assert overlay.choose([]) == "ffmpeg"          # no Node/Remotion in this image
    try:
        overlay.set_mode("shiny")
        assert False
    except ValueError:
        pass


def test_results_per_overlay(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    res = overlay.results([short(1, "remotion", 900), short(2, "remotion", 1100), short(3, "ffmpeg", 500),
                           short(4, "ffmpeg")])
    by = {g["overlay"]: g for g in res["overlays"]}
    assert by["remotion"]["median_views"] == 1000 and by["remotion"]["posts"] == 2
    assert by["ffmpeg"]["made"] == 2 and by["ffmpeg"]["posts"] == 1


def test_props_lines_speakers_and_words():
    script = {"hook": "Hook!", "title": "T", "voices": {"youth": {"name": "Kai"}},
              "scenes": [{"speaker": "youth", "narration": "a"}, {"speaker": "narrator", "narration": "b"}]}
    words = [{"text": "a", "start": 0.1, "end": 0.4}, {"text": "b", "start": 1.0, "end": 1.3}]
    p = overlay.props(script, words, [(0.0, 0.9), (0.9, 2.0)], 2.5, {"part": 1, "parts": 2})
    assert p["hook"] == "Hook!" and p["duration"] == 2.5 and p["part"] == 1 and p["parts"] == 2
    assert p["lines"][0]["label"] == "KAI" and p["lines"][1]["label"] is None
    assert p["width"] == config.WIDTH and p["fps"] == config.FPS and len(p["words"]) == 2


def test_pipeline_falls_back_to_ffmpeg_when_remotion_fails(tmp_path: Path, monkeypatch):
    """A broken overlay never loses the Short: it gets the normal captions and the error in meta."""
    from tests.test_pipeline import SHORT_SCRIPT
    from b2a import llm

    def fake_stage(stage, seconds, dest):
        render.ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=360x640:r=15:d={seconds:.2f}", "-pix_fmt", "yuv420p", str(dest))
        return dest

    def fake_voice(script, out_dir, audio_duration):
        text = voice.narration_text(script)
        audio = out_dir / "voice.wav"
        render.ffmpeg("-f", "lavfi", "-i", f"sine=frequency=330:duration={len(text) * 0.02}", str(audio))
        return audio, voice.even_timings(text, len(text) * 0.02), "piper"

    seen = {}

    def broken(base, data, work, dest):
        seen["base"], seen["props"] = base, data
        raise RuntimeError("chrome went away")

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(llm, "ask", lambda *a, **k: json.dumps(SHORT_SCRIPT))
    monkeypatch.setattr(voice, "make_voice", fake_voice)
    monkeypatch.setattr(visuals, "render_stage", fake_stage)
    monkeypatch.setattr(overlay, "available", lambda: True)
    monkeypatch.setattr(overlay, "render", broken)
    overlay.set_mode("remotion")

    meta = pipeline.make_short("courage-to-be-disliked", episode_id="next", progress=lambda s: None)
    job = tmp_path / "shorts" / meta["id"]
    assert seen["base"].name == "base.mp4" and seen["base"].exists()     # made without captions
    assert len(seen["props"]["lines"]) == len(SHORT_SCRIPT["scenes"])
    assert meta["overlay"] == "ffmpeg" and "chrome went away" in meta["overlay_error"]
    assert (job / "short.mp4").exists()
