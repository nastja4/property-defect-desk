"""Database: connection, migrations of the report table, import of the portfolio CSV files."""

import csv
import sqlite3
from datetime import date
from pathlib import Path

SQL_DIR = Path(__file__).parent / "sql"

# Portfolio tables, each filled from <name>.csv. `report` is app data and not part of this list.
PORTFOLIO_TABLES = ("property", "unit", "lease", "rent_item")

DATE_COLUMNS = {"managed_since", "available_from", "starts_on", "ends_on", "valid_from", "valid_to"}
NUMBER_COLUMNS = {"floor_area_m2", "amount_eur"}

# Reports must survive restarts and updates, so changes to their table are numbered steps.
# PRAGMA user_version stores how many steps a database has seen; only missing ones run.
# New column = new entry at the end. Never edit or reorder existing entries.
# One entry = exactly one SQL statement.
MIGRATIONS = [
    # 1: No foreign key to the portfolio. owner_code, property_no and unit_no are copies,
    #    so a report stays readable even if the unit is missing from a later portfolio.
    #    ai_*: the model's suggestion, never overwritten. trade/urgency: the current value.
    """
    CREATE TABLE report (
        id             INTEGER PRIMARY KEY,
        created_at     TEXT NOT NULL,
        unit_id        INTEGER NOT NULL,
        owner_code     TEXT NOT NULL,
        property_no    INTEGER NOT NULL,
        unit_no        TEXT NOT NULL,
        description    TEXT NOT NULL,
        photo_file     TEXT,
        ai_status      TEXT NOT NULL,          -- ok, failed
        ai_trade       TEXT,
        ai_urgency     TEXT,
        ai_reason      TEXT,
        ai_questions   TEXT,                   -- JSON list
        safety_keyword TEXT,                   -- set by the fixed safety rule, not by the AI
        trade          TEXT,
        urgency        TEXT,
        decided_at     TEXT,                   -- NULL = nobody has confirmed or corrected it yet
        status         TEXT NOT NULL DEFAULT 'open',
        closed_at      TEXT
    )
    """,
    # 2: Optional note, written when a report is closed.
    "ALTER TABLE report ADD COLUMN closing_note TEXT",
]


def connect(path: Path | str) -> sqlite3.Connection:
    """Open the SQLite file. Transactions end explicitly with commit or rollback."""
    conn = sqlite3.connect(path, autocommit=False)
    conn.row_factory = sqlite3.Row
    return conn


def migrate(conn: sqlite3.Connection, steps: list[str] = MIGRATIONS) -> int:
    """Run the missing migration steps and return the new version.

    Each step shares a transaction with its version number. If it fails, the database
    stays at the last complete version.
    """
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > len(steps):
        raise RuntimeError(f"Database is at version {version}, this app only knows {len(steps)}.")
    for number, sql in enumerate(steps[version:], start=version + 1):
        try:
            conn.execute(sql)
            conn.execute(f"PRAGMA user_version = {number}")  # PRAGMA takes no parameters
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return len(steps)


def parse_cell(column: str, value: str) -> str | float | None:
    """Check and convert one CSV value. Invalid dates and numbers raise ValueError.

    Integers are converted by SQLite itself (INTEGER columns).
    """
    value = value.strip()
    if not value:
        return None
    if column in DATE_COLUMNS:
        return date.fromisoformat(value).isoformat()
    if column in NUMBER_COLUMNS:
        return float(value)
    return value


def read_csv(file: Path) -> tuple[list[str], list[list]]:
    """Column names and converted rows of a CSV file."""
    with open(file, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        columns = next(reader)
        rows = [[parse_cell(c, v) for c, v in zip(columns, row, strict=True)] for row in reader if row]
    return columns, rows


def import_portfolio(conn: sqlite3.Connection, data_dir: Path, reference_date: date) -> None:
    """Replace the portfolio tables with the CSV content and recreate the views.

    Everything in one transaction: if anything fails, the previous state stays.
    The report table is never touched.
    """
    try:
        conn.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
        for table in PORTFOLIO_TABLES:
            columns, rows = read_csv(data_dir / f"{table}.csv")
            names = ", ".join(f'"{c}"' for c in columns)
            placeholders = ", ".join("?" for _ in columns)
            conn.execute(f"DELETE FROM {table}")
            conn.executemany(f"INSERT INTO {table} ({names}) VALUES ({placeholders})", rows)
        conn.execute("DELETE FROM setting")
        conn.execute("INSERT INTO setting (reference_date) VALUES (?)", (reference_date.isoformat(),))
        conn.executescript((SQL_DIR / "views.sql").read_text(encoding="utf-8"))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
