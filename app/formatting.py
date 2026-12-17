"""Display formats for the templates. Presentation only, no business logic."""

import json
from datetime import date, datetime

NO_VALUE = "–"


def euro(value: float | None) -> str:
    """1181.9 -> '€1,181.90'"""
    return NO_VALUE if value is None else f"€{value:,.2f}"


def area(value: float | None) -> str:
    """87.4 -> '87.4 m²'"""
    return NO_VALUE if value is None else f"{value:,.1f} m²"


def day(value: date) -> str:
    """date(2026, 11, 30) -> '30 Nov 2026'"""
    return f"{value.day} {value:%b %Y}"


def moment(value: str | None) -> str:
    """'2026-12-08T09:05:00' -> '8 Dec 2026, 09:05'"""
    if not value:
        return NO_VALUE
    parsed = datetime.fromisoformat(value)
    return f"{day(parsed)}, {parsed:%H:%M}"


def json_list(value: str | None) -> list[str]:
    """Stored JSON list -> Python list; NULL -> []"""
    return json.loads(value) if value else []
