"""llm.ask always streams, so long max_tokens (the 3D staging step) is not refused by the SDK."""
from types import SimpleNamespace

import anthropic

from b2a import llm


class FakeStream:
    def __init__(self, calls, kwargs):
        self.calls, self.kwargs = calls, kwargs

    def __enter__(self):
        self.calls.append(self.kwargs)
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return SimpleNamespace(
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=10, output_tokens=20),
            content=[SimpleNamespace(type="thinking", text=""), SimpleNamespace(type="text", text='{"ok": 1}')])


def test_ask_streams_even_with_32k_max_tokens(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, *a, **kw):
            self.beta = SimpleNamespace(messages=SimpleNamespace(
                stream=lambda **kw: FakeStream(calls, kw),
                create=lambda **kw: (_ for _ in ()).throw(AssertionError("must stream"))))

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    text = llm.ask("sys", [{"role": "user", "content": "hi"}], max_tokens=32000,
                   model="claude-sonnet-5-5", effort="medium", step="staging")
    assert text == '{"ok": 1}'
    assert calls[0]["max_tokens"] == 32000 and calls[0]["fallbacks"] == "default"
    assert llm.steps["staging"]["claude-sonnet-5-5"]["output_tokens"] >= 20


def test_cut_off_answer_is_asked_again_with_a_bigger_budget(monkeypatch):
    calls = []

    class CutStream(FakeStream):
        def get_final_message(self):
            cut = self.kwargs["max_tokens"] < 32000
            return SimpleNamespace(
                stop_reason="max_tokens" if cut else "end_turn",
                usage=SimpleNamespace(input_tokens=10, output_tokens=20),
                content=[SimpleNamespace(type="text", text="" if cut else '{"ok": 2}')])

    class FakeClient:
        def __init__(self, *a, **kw):
            self.beta = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kw: CutStream(calls, kw)))

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    text = llm.ask("sys", [{"role": "user", "content": "hi"}], max_tokens=16000,
                   model="claude-opus-5-5", effort="high", step="script")
    assert text == '{"ok": 2}'
    assert [c["max_tokens"] for c in calls] == [16000, 32000]


def test_cut_off_at_the_cap_still_fails(monkeypatch):
    class AlwaysCut(FakeStream):
        def get_final_message(self):
            return SimpleNamespace(stop_reason="max_tokens", usage=SimpleNamespace(input_tokens=1, output_tokens=1),
                                   content=[])

    calls = []

    class FakeClient:
        def __init__(self, *a, **kw):
            self.beta = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kw: AlwaysCut(calls, kw)))

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    import pytest
    with pytest.raises(RuntimeError, match="max_tokens"):
        llm.ask("sys", [], max_tokens=16000, model="claude-opus-5-5", step="script")
    assert [c["max_tokens"] for c in calls] == [16000, 32000, 64000]
