"""Run the labelled example reports through the triage and measure how often it is right.

    python -m scripts.evaluate                  # needs Ollama, writes docs/evaluation.md
    python -m scripts.evaluate --rules-only     # safety rule alone, without a model

Nothing is stored in the database.
"""

import argparse
import csv
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.config import PROJECT_DIR, settings
from app.triage import Triage, find_safety_keyword, triage

DEFAULT_INPUT = PROJECT_DIR / "data" / "evaluation" / "reports.csv"
DEFAULT_OUTPUT = PROJECT_DIR / "docs" / "evaluation.md"
EMERGENCY = "emergency"


@dataclass(frozen=True)
class Result:
    example: dict
    triage: Triage

    @property
    def trade(self) -> str | None:
        return self.triage.suggestion.trade.value if self.triage.suggestion else None

    @property
    def model_urgency(self) -> str | None:
        return self.triage.suggestion.urgency.value if self.triage.suggestion else None

    @property
    def final_urgency(self) -> str | None:
        return self.triage.urgency.value if self.triage.urgency else None

    @property
    def asked(self) -> bool:
        return bool(self.triage.suggestion and self.triage.suggestion.questions)


def read_examples(file: Path) -> list[dict]:
    with open(file, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def score(results: list[Result]) -> dict[str, tuple[int, int]]:
    """Each measure as (hits, out of). Reports without a valid answer count as wrong."""
    emergencies = [r for r in results if r.example["expected_urgency"] == EMERGENCY]
    others = [r for r in results if r.example["expected_urgency"] != EMERGENCY]

    def count(items, hit) -> tuple[int, int]:
        return sum(1 for r in items if hit(r)), len(items)

    return {
        "Valid model answers": count(results, lambda r: r.triage.suggestion is not None),
        "Trade correct": count(results, lambda r: r.trade == r.example["expected_trade"]),
        "Urgency correct, model alone":
            count(results, lambda r: r.model_urgency == r.example["expected_urgency"]),
        "Urgency correct, with safety rule":
            count(results, lambda r: r.final_urgency == r.example["expected_urgency"]),
        "Emergencies found, model alone": count(emergencies, lambda r: r.model_urgency == EMERGENCY),
        "Emergencies found, with safety rule":
            count(emergencies, lambda r: r.final_urgency == EMERGENCY),
        "False alarms, with safety rule": count(others, lambda r: r.final_urgency == EMERGENCY),
        "Questions asked when expected, none otherwise":
            count(results, lambda r: r.asked == (r.example["question_expected"] == "yes")),
    }


def rule_score(examples: list[dict]) -> tuple[list[str], list[str]]:
    """Emergencies missed by the safety rule alone, and its false alarms (as example IDs)."""
    missed, false_alarms = [], []
    for e in examples:
        found, expected = find_safety_keyword(e["description"]), e["expected_urgency"] == EMERGENCY
        if expected and not found:
            missed.append(e["id"])
        if found and not expected:
            false_alarms.append(e["id"])
    return missed, false_alarms


def cell(text: str | None) -> str:
    """Text for a Markdown table cell."""
    return " ".join((text or "–").split()).replace("|", "\\|")


def build_report(results: list[Result], model: str, created: datetime) -> str:
    """Markdown document with the measures and one line per example."""
    lines = [
        "# Evaluation of the triage", "",
        f"Created {created:%Y-%m-%d %H:%M} by `python -m scripts.evaluate` · model `{model}` · "
        f"{len(results)} examples", "",
        "The examples and expected values were written for this project. They show tendencies, "
        "not how the app would do on real reports.", "",
        "| Measure | Result |", "|---|---|",
        *(f"| {name} | {hits} of {total} |" for name, (hits, total) in score(results).items()),
        "", "## Every example", "",
        "Expected → suggested. ✗ marks a difference.", "",
        "| ID | Report | Trade | Urgency | Safety rule | Questions |", "|---|---|---|---|---|---|",
    ]
    for r in results:
        e = r.example
        trade = cell(r.trade) if r.trade == e["expected_trade"] else f"✗ {e['expected_trade']} → {cell(r.trade)}"
        urgency = (cell(r.final_urgency) if r.final_urgency == e["expected_urgency"]
                   else f"✗ {e['expected_urgency']} → {cell(r.final_urgency)}")
        questions = " / ".join(r.triage.suggestion.questions) if r.asked else None
        lines.append(f"| {e['id']} | {cell(e['description'])} | {trade} | {urgency} "
                     f"| {cell(r.triage.safety_keyword)} | {cell(questions)} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure the triage on labelled example reports.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--rules-only", action="store_true", help="check only the safety rule")
    args = parser.parse_args(argv)
    examples = read_examples(args.input)

    if args.rules_only:
        missed, false_alarms = rule_score(examples)
        emergencies = sum(e["expected_urgency"] == EMERGENCY for e in examples)
        print(f"Emergencies found by the safety rule alone: {emergencies - len(missed)} of {emergencies}")
        print(f"Missed: {', '.join(missed) or 'none'}")
        print(f"False alarms: {', '.join(false_alarms) or 'none'}")
        return 0

    results = []
    for e in examples:
        print(f"{e['id']} ... ", end="", flush=True)
        results.append(Result(e, triage(e["description"])))
        print("ok" if results[-1].triage.suggestion else "no valid answer")
    if not any(r.triage.suggestion for r in results):
        print(f"No valid answer at all. Is Ollama running at {settings.ollama_url} with the model "
              f"{settings.ollama_model}? Nothing was written.")
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = build_report(results, settings.ollama_model, datetime.now())
    args.output.write_text(report, encoding="utf-8", newline="\n")  # same line endings on Windows
    for name, (hits, total) in score(results).items():
        print(f"{name}: {hits} of {total}")
    print(f"Written: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
