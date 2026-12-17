"""Connection, migrations, import."""

import pytest

from app import db
from tests.conftest import REFERENCE_DATE, write_portfolio


def version(conn):
    return conn.execute("PRAGMA user_version").fetchone()[0]


def test_migration_runs_only_missing_steps(conn, add, small):
    small()
    number = add("Keep me.")
    steps = [*db.MIGRATIONS, "ALTER TABLE report ADD COLUMN extra TEXT"]
    assert db.migrate(conn, steps) == len(steps) == version(conn)
    row = conn.execute("SELECT description, extra FROM report WHERE id = ?", (number,)).fetchone()
    assert tuple(row) == ("Keep me.", None)


def test_older_database_gets_the_closing_note():
    conn = db.connect(":memory:")
    db.migrate(conn, db.MIGRATIONS[:1])
    assert "closing_note" not in {r["name"] for r in conn.execute("PRAGMA table_info(report)")}
    db.migrate(conn)
    assert "closing_note" in {r["name"] for r in conn.execute("PRAGMA table_info(report)")}
    conn.close()


def test_failed_migration_changes_nothing(conn):
    before = version(conn)
    with pytest.raises(Exception):
        db.migrate(conn, [*db.MIGRATIONS, "ALTER TABLE missing ADD COLUMN x TEXT"])
    assert version(conn) == before


def test_database_from_a_newer_app_is_refused(conn):
    with pytest.raises(RuntimeError):
        db.migrate(conn, db.MIGRATIONS[:1])


@pytest.mark.parametrize("column, value, expected", [
    ("ends_on", "", None), ("ends_on", " 2026-11-30 ", "2026-11-30"),
    ("amount_eur", "12.50", 12.5), ("name", " Yard ", "Yard"),
])
def test_parse_cell(column, value, expected):
    assert db.parse_cell(column, value) == expected


@pytest.mark.parametrize("column, value", [("ends_on", "2026-02-30"), ("ends_on", "30.11.2026"),
                                           ("amount_eur", "12,50")])
def test_parse_cell_rejects_wrong_formats(column, value):
    with pytest.raises(ValueError):
        db.parse_cell(column, value)


def test_import_replaces_portfolio_and_keeps_reports(small, add):
    conn = small()
    add("Keep me.")
    small()
    assert conn.execute("SELECT COUNT(*) FROM unit").fetchone()[0] == 5
    assert conn.execute("SELECT COUNT(*) FROM report").fetchone()[0] == 1


def test_failed_import_keeps_the_previous_state(small, tmp_path):
    conn = small()
    broken = write_portfolio(tmp_path / "broken", lease=[(9, 2, "not a date", "", "active")])
    with pytest.raises(ValueError):
        db.import_portfolio(conn, broken, REFERENCE_DATE)
    assert conn.execute("SELECT let_units FROM portfolio_total").fetchone()[0] == 2
