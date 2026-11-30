from b2a import assets, concept, config


def test_concept_off_without_keys(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert concept.provider() is None and not concept.wanted("set")
    assert concept.make("set", "x", "a street") is None


def test_concept_picks_provider(monkeypatch):
    monkeypatch.setattr(concept, "PROVIDER", "auto")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    assert concept.provider() == "gemini"
    monkeypatch.setattr(concept, "PROVIDER", "off")
    assert concept.provider() is None


def test_rich_set_recipe(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    parts = [{"shape": "box", "color": "#888888", "size": [1, 1, 1], "at": [i % 20, 5, 0]} for i in range(110)]
    props = [{"type": t, "pos": [i, 6]} for i, t in enumerate(["fence", "hedge", "bush", "mailbox", "bench", "street_lamp",
                                                                 "car", "bicycle", "flower_pot", "mountains"] * 5)]
    rec = assets.check_recipe("set", {"sky": "#7fb2e5", "ground": {"color": "#7fae5a", "scatter": False},
                                      "parts": parts, "props": props})
    assert len(rec["parts"]) == 110 and len(rec["props"]) == 50 and rec["ground"]["scatter"] is False


def test_set_reuse_hint(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    rec = assets.check_recipe("set", {"sky": "#7fb2e5", "ground": {"color": "#7fae5a"}})
    assets.save({"name": "busy_street", "kind": "set", "source": "generated", "description": "a street", "tags": [],
                 "aliases": [], "recipe": rec, "version": 1, "used": 5, "used_in": ["a", "b", "c", "d"], "history": []})
    assert "pick or make another place" in assets.library_guide()
