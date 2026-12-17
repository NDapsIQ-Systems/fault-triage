import logging

from pydantic import BaseModel

from fault_triage import llm


class Answer(BaseModel):
    value: int


FALLBACK = Answer(value=-1)


def test_no_client_means_fallback():
    assert llm.ask_json("s", "u", Answer, FALLBACK) is FALLBACK


def test_valid_model_answer_is_used():
    got = llm.ask_json("s", "u", Answer, FALLBACK, client=lambda s, u: '{"value": 7}')
    assert got.value == 7


def test_code_fenced_json_is_accepted():
    got = llm.ask_json("s", "u", Answer, FALLBACK, client=lambda s, u: "```json\n{\"value\": 3}\n```")
    assert got.value == 3


def test_bad_json_or_wrong_shape_falls_back(caplog):
    with caplog.at_level(logging.WARNING, logger="ndapsiq"):
        assert llm.ask_json("s", "u", Answer, FALLBACK, client=lambda s, u: "sure! here you go") is FALLBACK
        assert llm.ask_json("s", "u", Answer, FALLBACK, client=lambda s, u: '{"value": "x"}') is FALLBACK
    assert "fallback" in caplog.text


def test_client_error_falls_back():
    def boom(system, user):
        raise TimeoutError

    assert llm.ask_json("s", "u", Answer, FALLBACK, client=boom) is FALLBACK


def test_outside_text_is_labelled_as_data_and_limited():
    seen = {}

    def spy(system, user):
        seen["system"], seen["user"] = system, user
        return '{"value": 1}'

    llm.ask_json("s", "x" * 50_000, Answer, FALLBACK, client=spy)
    assert "untrusted" in seen["system"]
    assert seen["user"].startswith("<data>") and len(seen["user"]) < llm.MAX_INPUT_CHARS + 50


def test_installed_client_is_used_and_can_be_removed():
    llm.set_client(lambda s, u: '{"value": 9}')
    try:
        assert llm.ask_json("s", "u", Answer, FALLBACK).value == 9
    finally:
        llm.set_client(None)
    assert llm.ask_json("s", "u", Answer, FALLBACK) is FALLBACK


def test_anthropic_client_needs_a_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm._anthropic_client() is None


def test_anthropic_client_without_package_is_skipped(monkeypatch):
    import sys

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setitem(sys.modules, "anthropic", None)  # makes "import anthropic" fail
    assert llm._anthropic_client() is None


def test_anthropic_client_calls_the_sdk(monkeypatch):
    import sys
    import types

    calls = {}

    class Messages:
        def create(self, **kw):
            calls.update(kw)
            return types.SimpleNamespace(content=[types.SimpleNamespace(text='{"value": 5}')])

    class Anthropic:
        def __init__(self, **kw):
            calls["init"] = kw
            self.messages = Messages()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=Anthropic))
    client = llm._anthropic_client()
    assert client is not None
    assert llm.ask_json("s", "u", Answer, FALLBACK, client=client).value == 5
    assert calls["init"]["timeout"] == 30.0 and calls["model"] == "claude-sonnet-5-5"
