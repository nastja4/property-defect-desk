"""Worklist of the property managers: filter, accept, correct, close, reopen.

What counts as accepted or corrected is decided by the SQL view `worklist`.
This module checks input, runs queries and stores decisions. It never writes ai_* columns.
"""

import sqlite3
from dataclasses import dataclass
from urllib.parse import urlencode

from app.reports import NotFound, get, now, parse_property_key
from app.triage import Trade, Urgency

# Allowed values come from the enums, so there is only one source.
TRADES = [t.value for t in Trade]
URGENCIES = [u.value for u in Urgency]
URGENCY_LEVELS = [*URGENCIES, "unsorted"]
STATUSES = ["open", "closed", "all"]
DEFAULT_STATUS = "open"
MAX_NOTE = 1000


class InvalidValue(ValueError):
    """A filter or form value is not allowed."""


@dataclass(frozen=True)
class Filter:
    property: tuple[str, int] | None = None
    urgency: str | None = None
    trade: str | None = None
    status: str = DEFAULT_STATUS


def parse_filter(property: str | None = None, urgency: str | None = None,
                 trade: str | None = None, status: str | None = None) -> Filter:
    """Check the filter values. Empty means all, for the status it means 'open'."""
    key = parse_property_key(property)
    if property and key is None:
        raise InvalidValue(f"Unknown property: {property}")
    if urgency and urgency not in URGENCY_LEVELS:
        raise InvalidValue(f"Unknown urgency: {urgency}")
    if trade and trade not in TRADES:
        raise InvalidValue(f"Unknown trade: {trade}")
    if status and status not in STATUSES:
        raise InvalidValue(f"Unknown status: {status}")
    return Filter(key, urgency or None, trade or None, status or DEFAULT_STATUS)


def filter_url(f: Filter, **changes) -> str:
    """Address of the worklist with this filter, e.g. urgency=None for all urgencies."""
    values = {"property": f.property, "urgency": f.urgency, "trade": f.trade,
              "status": f.status} | changes
    if values["status"] == DEFAULT_STATUS:
        values["status"] = None  # the default stays out of the address
    if values["property"]:
        values["property"] = "{}/{}".format(*values["property"])
    query = urlencode({k: v for k, v in values.items() if v})
    return "/worklist" + (f"?{query}" if query else "")


def conditions(f: Filter, with_urgency: bool = True) -> tuple[str, list]:
    """WHERE clause made of fixed SQL parts. Values are only passed as parameters."""
    parts, values = [], []
    if f.property:
        parts.append("owner_code = ? AND property_no = ?")
        values += f.property
    if f.trade:
        parts.append("trade = ?")
        values.append(f.trade)
    if f.status != "all":
        parts.append("status = ?")
        values.append(f.status)
    if with_urgency and f.urgency:
        parts.append("urgency_level = ?")
        values.append(f.urgency)
    return (" WHERE " + " AND ".join(parts) if parts else ""), values


def list_reports(conn: sqlite3.Connection, f: Filter) -> list[sqlite3.Row]:
    """Matching reports, most urgent first, then oldest first."""
    where, values = conditions(f)
    return conn.execute(
        f"SELECT * FROM worklist{where} ORDER BY sort_rank, created_at, id", values
    ).fetchall()


def count_by_urgency(conn: sqlite3.Connection, f: Filter) -> dict[str, int]:
    """Number of reports per urgency button ('all' and every level), other filters applied."""
    where, values = conditions(f, with_urgency=False)
    rows = conn.execute(
        f"SELECT urgency_level, COUNT(*) FROM worklist{where} GROUP BY urgency_level", values
    ).fetchall()
    counts = dict.fromkeys(URGENCY_LEVELS, 0) | {level: n for level, n in rows}
    return {"all": sum(counts.values()), **counts}


def _update(conn: sqlite3.Connection, report_id: int, **values) -> None:
    """Set columns of one report. Column names come only from this module, never from a form."""
    columns = ", ".join(f"{c} = :{c}" for c in values)
    cursor = conn.execute(f"UPDATE report SET {columns} WHERE id = :id", values | {"id": report_id})
    if cursor.rowcount == 0:
        conn.rollback()
        raise NotFound(f"Report {report_id} not found")
    conn.commit()


def accept(conn: sqlite3.Connection, report_id: int) -> None:
    """Confirm the proposal with one click."""
    row = get(conn, report_id)
    if row["ai_status"] != "ok":
        raise InvalidValue("This report has no AI suggestion to accept.")
    _update(conn, report_id, trade=row["proposed_trade"], urgency=row["proposed_urgency"],
            decided_at=now())


def classify(conn: sqlite3.Connection, report_id: int, trade: str, urgency: str) -> None:
    """Set trade and urgency by hand (correction, or first decision without an AI suggestion)."""
    if trade not in TRADES:
        raise InvalidValue(f"Unknown trade: {trade}")
    if urgency not in URGENCIES:
        raise InvalidValue(f"Unknown urgency: {urgency}")
    _update(conn, report_id, trade=trade, urgency=urgency, decided_at=now())


def close(conn: sqlite3.Connection, report_id: int, note: str = "") -> None:
    """Close a report with an optional note about what was done."""
    note = note.strip()
    if len(note) > MAX_NOTE:
        raise InvalidValue(f"The note is too long (at most {MAX_NOTE} characters).")
    _update(conn, report_id, status="closed", closed_at=now(), closing_note=note or None)


def reopen(conn: sqlite3.Connection, report_id: int) -> None:
    """Undo closing. The note stays, so nobody loses what was already written down."""
    _update(conn, report_id, status="open", closed_at=None)
