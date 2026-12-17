"""Shared fixtures. No test needs Ollama: the model is always replaced by a fake."""

import csv
from dataclasses import replace
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db, main, reports
from app.triage import Suggestion, Triage, find_safety_keyword
from scripts.generate_data import COLUMNS

REFERENCE_DATE = date(2026, 11, 30)

# A tiny portfolio whose figures can be checked in the head.
SMALL = {
    "property": [
        ("ALDER", 300, "First", "Town", "2020-01-01"),
        ("BIRCH", 300, "Second", "Town", "2020-01-01"),
        ("BIRCH", 999, "Empty", "Town", "2020-01-01"),
    ],
    "unit": [
        (1, "ALDER", 300, "A01", "apartment", "50.0", "2020-01-01"),
        (2, "ALDER", 300, "A02", "apartment", "60.0", "2020-01-01"),
        (3, "ALDER", 300, "P01", "parking", "", "2020-01-01"),
        (4, "ALDER", 300, "A03", "apartment", "70.0", "2026-12-01"),
        (5, "BIRCH", 300, "A01", "apartment", "80.0", "2020-01-01"),
    ],
    "lease": [
        (1, 1, "2021-01-01", "", "active"),
        (2, 5, "2021-01-01", "", "active"),
    ],
    "rent_item": [
        (1, 1, "base_rent", "500.00", "2021-01-01", "", "approved"),
        (2, 1, "service_charge", "100.00", "2021-01-01", "", "approved"),
        (3, 2, "base_rent", "800.50", "2021-01-01", "", "approved"),
    ],
}


def write_portfolio(folder, **extra):
    """Write the small portfolio as CSV, plus extra rows per table."""
    folder.mkdir(exist_ok=True)
    for table, columns in COLUMNS.items():
        with open(folder / f"{table}.csv", "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([columns, *SMALL[table], *extra.get(table, [])])
    return folder


@pytest.fixture
def conn():
    conn = db.connect(":memory:")
    db.migrate(conn)
    yield conn
    conn.close()


@pytest.fixture
def small(conn, tmp_path):
    """Import the small portfolio with extra rows: small(lease=[...], rent_item=[...])."""
    def load(**extra):
        db.import_portfolio(conn, write_portfolio(tmp_path / "data", **extra), REFERENCE_DATE)
        return conn
    return load


def suggestion(trade="plumbing", urgency="routine", reason="Because.", questions=()):
    return Suggestion(trade=trade, urgency=urgency, reason=reason, questions=list(questions))


@pytest.fixture
def add(conn):
    """Save a report directly: add(text, suggestion or None) -> number."""
    def save(text="The tap drips.", answer=None, key=("ALDER", 300), unit_id=1, at=None):
        return reports.save(conn, key, unit_id, text, Triage(answer, find_safety_keyword(text)),
                            created_at=at)
    return save


@pytest.fixture
def fake_model(monkeypatch):
    """Control the raw model answer: fake_model(text) or fake_model(exception)."""
    def install(answer):
        calls = []

        def ask(text):
            calls.append(text)
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setattr("app.triage.ask_model", ask)
        return calls
    return install


@pytest.fixture
def client(monkeypatch, tmp_path, fake_model):
    """App with the small portfolio, its own database and a valid model answer."""
    fake_model(suggestion().model_dump_json())
    test_settings = replace(main.settings, data_dir=write_portfolio(tmp_path / "data"),
                            db_path=tmp_path / "test.db", upload_dir=tmp_path / "uploads",
                            reference_date=REFERENCE_DATE)
    monkeypatch.setattr(main, "settings", test_settings)
    with TestClient(main.app) as c:
        yield c
