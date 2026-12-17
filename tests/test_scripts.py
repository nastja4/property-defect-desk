"""Data generator, demo data, evaluation; and the small helpers in config and formatting."""

import json
from datetime import date

import pytest

from app import db, formatting, worklist
from app.config import PROJECT_DIR, env_file
from app.triage import Trade, Triage, Urgency
from scripts import evaluate, generate_data, load_demo
from tests.conftest import REFERENCE_DATE, suggestion


def test_committed_data_equals_the_generator_output(tmp_path):
    generate_data.write(generate_data.build(), tmp_path)
    for table in generate_data.COLUMNS:
        expected = (PROJECT_DIR / "data" / "portfolio" / f"{table}.csv").read_text(encoding="utf-8")
        assert (tmp_path / f"{table}.csv").read_text(encoding="utf-8") == expected


def test_portfolio_contains_the_edge_cases():
    p = generate_data.build()
    assert {"active", "draft", "cancelled"} == {l["state"] for l in p.lease}
    assert any(r["state"] == "draft" for r in p.rent_item)
    assert any(u["available_from"] > REFERENCE_DATE for u in p.unit)
    numbers = [row["property_no"] for row in p.property]
    assert len(numbers) > len(set(numbers)), "one number is used by two owners"


def test_ids_are_unique():
    p = generate_data.build()
    for table, column in (("unit", "unit_id"), ("lease", "lease_id"), ("rent_item", "rent_item_id")):
        values = [row[column] for row in getattr(p, table)]
        assert len(values) == len(set(values))


def test_demo_reports(conn):
    db.import_portfolio(conn, PROJECT_DIR / "data" / "portfolio", REFERENCE_DATE)
    ids = load_demo.load(conn)
    rows = worklist.list_reports(conn, worklist.Filter(status="all"))
    assert len(rows) == len(ids)
    assert {r["decision"] for r in rows} == {"pending", "accepted", "corrected"}
    assert [r["closing_note"] for r in rows if r["status"] == "closed"] == [
        "Glazier replaced the pane, frame checked."]


def test_evaluation_examples_use_allowed_values():
    examples = evaluate.read_examples(evaluate.DEFAULT_INPUT)
    assert len({e["id"] for e in examples}) == len(examples) >= 25
    for e in examples:
        assert Trade(e["expected_trade"]) and Urgency(e["expected_urgency"])
        assert e["question_expected"] in ("yes", "no")


def example(**changes):
    return {"id": "X1", "description": "Text", "expected_trade": "plumbing",
            "expected_urgency": "routine", "question_expected": "no"} | changes


def test_score():
    results = [
        evaluate.Result(example(), Triage(suggestion(), None)),
        evaluate.Result(example(expected_urgency="emergency"), Triage(suggestion(), "gas")),
        evaluate.Result(example(question_expected="yes"), Triage(None, None)),
    ]
    assert evaluate.score(results) == {
        "Valid model answers": (2, 3), "Trade correct": (2, 3),
        "Urgency correct, model alone": (1, 3), "Urgency correct, with safety rule": (2, 3),
        "Emergencies found, model alone": (0, 1), "Emergencies found, with safety rule": (1, 1),
        "False alarms, with safety rule": (0, 2),
        "Questions asked when expected, none otherwise": (2, 3),
    }


def test_evaluation_writes_a_report(fake_model, tmp_path):
    fake_model(json.dumps({"trade": "plumbing", "urgency": "routine", "reason": "a|b", "questions": []}))
    output = tmp_path / "evaluation.md"
    assert evaluate.main(["--output", str(output)]) == 0
    text = output.read_text(encoding="utf-8")
    assert "| Valid model answers | 28 of 28 |" in text and "| E17 |" in text


def test_evaluation_writes_nothing_without_a_model(fake_model, tmp_path, capsys):
    fake_model(ValueError("nothing"))
    output = tmp_path / "evaluation.md"
    assert evaluate.main(["--output", str(output)]) == 1
    assert not output.exists() and "Is Ollama running" in capsys.readouterr().out


def test_rule_score():
    examples = [example(id="A", description="Smell of gas", expected_urgency="emergency"),
                example(id="B", expected_urgency="emergency"), example(id="C", description="Smoke!")]
    assert evaluate.rule_score(examples) == (["B"], ["C"])


def test_env_file(tmp_path):
    assert env_file(tmp_path).name == ".env.example"
    (tmp_path / ".env").touch()
    assert env_file(tmp_path).name == ".env"


@pytest.mark.parametrize("result, expected", [
    (formatting.euro(1181.9), "€1,181.90"), (formatting.euro(None), "–"),
    (formatting.area(87.44), "87.4 m²"), (formatting.area(None), "–"),
    (formatting.day(date(2026, 3, 5)), "5 Mar 2026"),
    (formatting.moment("2026-12-08T09:05:00"), "8 Dec 2026, 09:05"), (formatting.moment(None), "–"),
    (formatting.json_list('["a"]'), ["a"]), (formatting.json_list(None), []),
])
def test_formatting(result, expected):
    assert result == expected
