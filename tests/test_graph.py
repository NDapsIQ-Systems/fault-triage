import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from fault_triage import llm
from fault_triage.graph import MAX_LOG_CHARS, build_graph, evaluate, load_runbooks, redact

DATA = Path(__file__).parents[1] / "data"
RUNBOOKS = load_runbooks(DATA / "runbooks.json")
CASES = json.loads((DATA / "cases.json").read_text(encoding="utf-8"))


def run(log):
    return build_graph(RUNBOOKS).invoke({"log": log})


def test_clear_fault_gets_runbook_steps():
    out = run("PAY-504 payment gateway timed out, charge pending for order ORD-1")
    assert out["route"] == "recommend"
    assert out["category"] == "payment_timeout"
    assert out["steps"]
    assert "PAY-504" in out["report"]


def test_vague_log_is_handed_to_a_person_with_no_steps():
    out = run("ERROR something went wrong")
    assert out["route"] == "escalate"
    assert out["steps"] == []
    assert "Do not run any runbook step" in out["report"]


def test_conflicting_signals_lower_confidence():
    clear = run("PAY-504 payment gateway timed out, charge pending")["confidence"]
    mixed = run("PAY-504 payment gateway timed out; also token expired 401 unauthorized")["confidence"]
    assert mixed < clear


def test_facts_are_extracted_and_order_ids_are_not_error_codes():
    out = run("AUTH-401 for order ORD-777 and DUP-409")
    assert out["facts"]["error_codes"] == ["AUTH-401", "DUP-409"]


def test_very_long_logs_are_cut_and_flagged():
    out = run("payment gateway timed out " + "x" * (MAX_LOG_CHARS + 10))
    assert out["facts"]["truncated"] is True
    assert len(out["log"]) == MAX_LOG_CHARS


def test_dev_cases_pass():
    result = evaluate(RUNBOOKS, CASES)["dev"]
    assert result["accuracy"] >= 0.9, result["misses"]


def test_holdout_cases_meet_the_bar_and_nothing_is_confidently_wrong():
    result = evaluate(RUNBOOKS, CASES)["holdout"]
    assert result["accuracy"] >= 0.9, result["misses"]
    assert result["confident_wrong"] == 0, result["misses"]


def test_eval_reports_misses_instead_of_hiding_them():
    log = "payment gateway timed out, charge pending"
    wrong = [{"id": "x", "expected": "auth_expired", "split": "dev", "log": log}]
    result = evaluate(RUNBOOKS, wrong)["dev"]
    assert result["accuracy"] == 0
    assert result["confident_wrong"] == 1
    assert result["misses"][0]["got"] == "payment_timeout"


def test_redaction_removes_personal_and_network_details():
    text = "user dana@example.com from 10.1.2.3 called +1 (416) 555-0100 card 4111 1111 1111 1111"
    cleaned = redact(text)
    for secret in ("dana@example.com", "10.1.2.3", "555-0100", "4111"):
        assert secret not in cleaned


def test_model_sees_only_redacted_text_and_only_when_rules_are_unsure():
    seen = []

    def spy(system, user):
        seen.append(user)
        return json.dumps({"category": "auth_expired", "reason": "x"})

    llm.set_client(spy)
    try:
        run("PAY-504 payment gateway timed out, charge pending")  # rules are sure: model not asked
        assert seen == []
        out = run("401 for dana@example.com")  # one hit: rules are unsure, model asked
    finally:
        llm.set_client(None)
    assert len(seen) == 1
    assert "dana@example.com" not in seen[0]
    assert out["category"] == "auth_expired"
    assert out["route"] == "escalate"  # the model's pick does not raise confidence


def test_model_cannot_invent_a_category():
    llm.set_client(lambda s, u: json.dumps({"category": "reboot_everything"}))
    try:
        out = run("401 only")
    finally:
        llm.set_client(None)
    assert out["category"] == "auth_expired"  # rules' own best guess is kept


def test_runbooks_are_validated(tmp_path):
    good = {"category": "a", "keywords": ["k"], "steps": ["s"]}
    for bad in ([good, good], [{"category": "b", "keywords": [], "steps": ["s"]}]):
        f = tmp_path / "r.json"
        f.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValidationError):
            load_runbooks(f)
