"""Create a defect report: unit selection, validation, saving.

Whether a unit exists on the reference date is decided only by the SQL view current_unit.
"""

import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from app.triage import Triage

MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_DESCRIPTION = 4000

# Allowed image formats, recognised by the first bytes of the file, not by its extension.
IMAGE_SIGNATURES = {b"\xff\xd8\xff": ".jpg", b"\x89PNG\r\n\x1a\n": ".png"}


class NotFound(Exception):
    """The requested property, report or photo does not exist."""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def parse_property_key(value: str | None) -> tuple[str, int] | None:
    """'BIRCH/300' -> ('BIRCH', 300); empty or malformed -> None."""
    owner, _, number = (value or "").partition("/")
    return (owner, int(number)) if owner and number.isascii() and number.isdigit() else None


def parse_unit_id(value: str | None) -> int | None:
    """Form value of the unit selection -> number; empty or not a number -> None."""
    try:
        return int(value or "")
    except ValueError:
        return None


def all_properties(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT owner_code, property_no, name, city FROM property ORDER BY owner_code, property_no"
    ).fetchall()


def units_of(conn: sqlite3.Connection, owner_code: str, property_no: int) -> list[sqlite3.Row]:
    """All units of a property that exist on the reference date."""
    return conn.execute(
        "SELECT * FROM unit_overview WHERE owner_code = ? AND property_no = ? ORDER BY unit_no",
        (owner_code, property_no),
    ).fetchall()


def find_unit(conn: sqlite3.Connection, key: tuple[str, int], unit_id: int | None) -> sqlite3.Row | None:
    """The unit, if it exists on the reference date and belongs to the property."""
    return conn.execute(
        "SELECT * FROM current_unit WHERE unit_id = ? AND owner_code = ? AND property_no = ?",
        (unit_id, *key),
    ).fetchone()


def image_extension(content: bytes) -> str | None:
    """.jpg, .png or .webp; None if the content is not an allowed image."""
    for signature, extension in IMAGE_SIGNATURES.items():
        if content.startswith(signature):
            return extension
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    return None


def validate(conn: sqlite3.Connection, key: tuple[str, int], unit_id: int | None,
             description: str, photo: bytes | None) -> list[str]:
    """Readable error messages; an empty list means everything is fine."""
    errors = []
    if find_unit(conn, key, unit_id) is None:
        errors.append("Please choose a unit that belongs to this property.")
    if not description.strip():
        errors.append("Please describe the defect.")
    elif len(description) > MAX_DESCRIPTION:
        errors.append(f"The description is too long (at most {MAX_DESCRIPTION} characters).")
    if photo:
        if len(photo) > MAX_PHOTO_BYTES:
            errors.append("The photo is too large (at most 5 MB).")
        elif image_extension(photo) is None:
            errors.append("Photos must be JPEG, PNG or WebP files.")
    return errors


def save_photo(upload_dir: Path, photo: bytes) -> str:
    """Store a validated photo under a random name and return that name."""
    upload_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{image_extension(photo)}"
    (upload_dir / name).write_bytes(photo)
    return name


def save(conn: sqlite3.Connection, key: tuple[str, int], unit_id: int, description: str,
         triage: Triage, photo_file: str | None = None, created_at: str | None = None) -> int:
    """Save a validated report with status 'open' and return its number.

    The unit numbers are copied from the database, not from the form. trade and urgency
    start with the proposal of the app and stay empty if there is none.
    """
    unit = find_unit(conn, key, unit_id)
    if unit is None:
        raise ValueError("The unit does not exist or belongs to another property.")
    suggestion = triage.suggestion
    row = {
        "created_at": created_at or now(),
        "unit_id": unit["unit_id"],
        "owner_code": unit["owner_code"],
        "property_no": unit["property_no"],
        "unit_no": unit["unit_no"],
        "description": description.strip(),
        "photo_file": photo_file,
        "ai_status": "ok" if suggestion else "failed",
        "ai_trade": suggestion.trade.value if suggestion else None,
        "ai_urgency": suggestion.urgency.value if suggestion else None,
        "ai_reason": suggestion.reason if suggestion else None,
        "ai_questions": json.dumps(suggestion.questions, ensure_ascii=False) if suggestion else None,
        "safety_keyword": triage.safety_keyword,
        "trade": suggestion.trade.value if suggestion else None,
        "urgency": triage.urgency.value if triage.urgency else None,
    }
    cursor = conn.execute(
        f"INSERT INTO report ({', '.join(row)}) VALUES ({', '.join(f':{c}' for c in row)})", row
    )
    conn.commit()
    return cursor.lastrowid


def get(conn: sqlite3.Connection, report_id: int) -> sqlite3.Row:
    """One report with the calculated columns of the view `worklist`."""
    row = conn.execute("SELECT * FROM worklist WHERE id = ?", (report_id,)).fetchone()
    if row is None:
        raise NotFound(f"Report {report_id} not found")
    return row
