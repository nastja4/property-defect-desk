"""AI answer, safety rule and the request that is sent to the model."""

import json

import httpx
import pytest

from app import triage
from tests.conftest import suggestion

VALID = {"trade": "heating", "urgency": "urgent", "reason": "It is cold.", "questions": []}


def test_valid_answer(fake_model):
    fake_model(json.dumps(VALID))
    result = triage.triage("The radiator stays cold.")
    assert result.suggestion.model_dump(mode="json") == VALID
    assert result.safety_keyword is None and result.urgency == "urgent"


@pytest.mark.parametrize("answer", [
    json.dumps(VALID | {"trade": "gardening"}),
    json.dumps(VALID | {"urgency": "whenever"}),
    json.dumps({k: v for k, v in VALID.items() if k != "urgency"}),
    json.dumps(VALID | {"reason": "  "}),
    json.dumps(VALID | {"questions": None}),
    "Sure! This sounds like heating.", "", "[]",
    httpx.ConnectError("not running"), httpx.ReadTimeout("too slow"), KeyError("message"),
])
def test_unusable_answer_gives_no_suggestion(fake_model, answer):
    fake_model(answer)
    result = triage.triage("The radiator stays cold.")
    assert result == triage.Triage(None, None) and result.urgency is None


def test_safety_rule_overrules_the_model_but_keeps_its_answer(fake_model):
    fake_model(json.dumps(VALID))
    result = triage.triage("I can smell gas.")
    assert result.urgency == "emergency"
    assert result.suggestion.urgency == "urgent"


def test_safety_rule_works_without_the_model(fake_model):
    fake_model(httpx.ConnectError("not running"))
    result = triage.triage("I can smell gas.")
    assert (result.suggestion, result.safety_keyword, result.urgency) == (None, "gas", "emergency")


@pytest.mark.parametrize("text, keyword", [
    ("It smells strongly of gas.", "gas"), ("There is a gas leak!", "gas"), ("gas smell in the hall", "gas"),
    ("The CO alarm went off", "carbon monoxide"),
    ("A burning smell comes from the fuse box", "burning smell"), ("It smells burnt", "burning smell"),
    ("Smoke is coming out of the oven", "smoke"), ("The bin is on fire", "fire"),
    ("The switch is sparking", "sparks"), ("I got a shock from the lamp", "electric shock"),
    ("A pipe has burst", "burst pipe"), ("burst water pipe", "burst pipe"),
    ("The socket is very warm", "hot socket"), ("a hot wall socket", "hot socket"),
    ("The plug has melted", "hot socket"),
])
def test_safety_patterns_match(text, keyword):
    assert triage.find_safety_keyword(text) == keyword


@pytest.mark.parametrize("text", [
    "The tap drips.", "The gas meter cover is loose.", "The smoke alarm needs a battery.",
    "There is no warm water.", "The socket is loose. There is no hot water.",
    "The fire door squeaks.", "The socket by the sink has no hot water tap near it.",
])
def test_safety_patterns_ignore_harmless_texts(text):
    assert triage.find_safety_keyword(text) is None


def test_request_to_the_model(monkeypatch):
    sent = {}

    def post(url, json, timeout):
        sent.update(json, url=url)
        return httpx.Response(200, json={"message": {"content": "answer"}},
                              request=httpx.Request("POST", url))
    monkeypatch.setattr(triage.httpx, "post", post)
    assert triage.ask_model("Call Mrs Lind on 030 23125 014, the tap drips.") == "answer"
    assert sent["url"].endswith("/api/chat")
    assert sent["messages"][1]["content"] == "Call Mrs [name] on [phone], the tap drips."
    assert sent["format"] == triage.Suggestion.model_json_schema()
    assert sent["options"] == {"temperature": 0}


def test_http_error_gives_no_suggestion(monkeypatch):
    monkeypatch.setattr(triage.httpx, "post", lambda url, **_: httpx.Response(
        500, request=httpx.Request("POST", url)))
    assert triage.suggest("The tap drips.") is None


def test_prompt_names_every_allowed_value():
    for value in (*triage.Trade, *triage.Urgency):
        assert value.value in triage.PROMPT


def test_prompt_explains_every_trade():
    assert set(triage.TRADE_HINTS) == set(triage.Trade)
    for trade, hint in triage.TRADE_HINTS.items():
        assert f"- {trade.value}: {hint}" in triage.PROMPT


def test_reason_is_trimmed():
    assert suggestion(reason="  Wet. ").reason == "Wet."
