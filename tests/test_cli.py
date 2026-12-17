import json
from pathlib import Path

from fault_triage.cli import main

DATA = Path(__file__).parents[1] / "data"
RB = ["--runbooks", str(DATA / "runbooks.json")]


def test_triage_a_clear_log(tmp_path, capsys):
    f = tmp_path / "log.txt"
    f.write_text("PAY-504 payment gateway timed out for charge", encoding="utf-8")
    assert main([*RB, "triage", str(f)]) == 0
    assert "payment_timeout" in capsys.readouterr().out


def test_unclear_log_exits_3_and_json_format(tmp_path, capsys):
    f = tmp_path / "log.txt"
    f.write_text("something odd", encoding="utf-8")
    assert main([*RB, "triage", str(f), "--format", "json"]) == 3
    assert json.loads(capsys.readouterr().out)["route"] == "escalate"


def test_eval_gate_passes_on_the_shipped_cases(capsys):
    assert main([*RB, "eval", "--cases", str(DATA / "cases.json")]) == 0
    assert "confident_wrong" in capsys.readouterr().out


def test_eval_gate_fails_when_a_case_is_confidently_wrong(tmp_path):
    cases = tmp_path / "c.json"
    cases.write_text(json.dumps([
        {"id": "x", "expected": "auth_expired", "split": "holdout", "log": "payment gateway timed out, charge pending"},
    ]), encoding="utf-8")
    assert main([*RB, "eval", "--cases", str(cases)]) == 1


def test_usage_errors_exit_2(tmp_path, capsys):
    assert main(["--runbooks", str(tmp_path / "none.json"), "triage", "-"]) == 2
    bad = tmp_path / "bad.json"
    bad.write_text("[]", encoding="utf-8")
    cases = tmp_path / "c.json"
    cases.write_text('[{"id":"x","expected":"escalate","log":"zzz"}]', encoding="utf-8")
    assert main([*RB, "eval", "--cases", str(cases), "--split", "holdout"]) == 2
    big = tmp_path / "big.txt"
    big.write_text("x" * 600_000, encoding="utf-8")
    assert main([*RB, "triage", str(big)]) == 2
    assert "error:" in capsys.readouterr().err
