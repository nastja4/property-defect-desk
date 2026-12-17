"""Fill an empty database with demo reports, so the worklist can be tried without Ollama.

    python -m scripts.load_demo

The suggestions below are written by hand for the demo. They are not output of the model.
"""

import sys

from app import db, reports, worklist
from app.config import settings
from app.triage import Suggestion, Triage, find_safety_keyword

# created_at, property, unit, description, suggestion (None = the AI did not answer)
DEMO = [
    ("2026-11-27T08:12:00", ("ALDER", 300), "A02",
     "There is a leak at the gas pipe behind the hob, you can hear it hiss.",
     ("other", "emergency", "Leaking gas can be life-threatening.", [])),
    ("2026-11-27T09:40:00", ("BIRCH", 300), "A08",
     "Sparks came out of the light switch in the hallway and now it crackles.",
     ("electrical", "urgent", "An electrical fault that may get worse.", [])),
    ("2026-11-27T11:05:00", ("ALDER", 100), "A05",
     "Water is dripping through the bathroom ceiling, the stain doubled in size overnight.",
     ("roof and walls", "urgent", "The leak is getting worse quickly.", [])),
    ("2026-11-28T10:30:00", ("BIRCH", 420), "C02",
     "The shop window has a long crack and creaks whenever the wind blows.",
     ("windows and doors", "urgent", "The pane could break.", [])),
    ("2026-11-28T14:22:00", ("BIRCH", 350), "A04",
     "We have a problem in the flat, can a caretaker come by?",
     ("other", "routine", "The report does not say what the problem is.",
      ["What exactly is the problem?", "In which room is it?"])),
    ("2026-11-28T16:01:00", ("ALDER", 400), "A03",
     "The wall behind the wardrobe feels wet and black spots are spreading.",
     ("damp and mould", "urgent", "Spreading mould in a bedroom is a health risk.", [])),
    ("2026-11-29T07:55:00", ("BIRCH", 500), "A04",
     "The washbasin drains very slowly.",
     ("plumbing", "routine", "A slow drain can wait for a normal appointment.", [])),
    ("2026-11-29T12:45:00", ("ALDER", 200), "P02",
     "The bike rack next to my parking space has come loose.", None),
]


def load(conn) -> list[int]:
    """Save the demo reports and play through a few decisions."""
    ids = []
    for created_at, key, unit_no, text, answer in DEMO:
        unit = next(u for u in reports.units_of(conn, *key) if u["unit_no"] == unit_no)
        suggestion = None
        if answer:
            trade, urgency, reason, questions = answer
            suggestion = Suggestion(trade=trade, urgency=urgency, reason=reason, questions=questions)
        ids.append(reports.save(conn, key, unit["unit_id"], text,
                                Triage(suggestion, find_safety_keyword(text)), created_at=created_at))
    worklist.classify(conn, ids[2], "plumbing", "urgent")
    worklist.accept(conn, ids[3])
    worklist.close(conn, ids[3], "Glazier replaced the pane, frame checked.")
    worklist.accept(conn, ids[6])
    return ids


def main() -> int:
    conn = db.connect(settings.db_path)
    try:
        db.migrate(conn)
        db.import_portfolio(conn, settings.data_dir, settings.reference_date)
        if conn.execute("SELECT COUNT(*) FROM report").fetchone()[0]:
            print(f"{settings.db_path.name} already contains reports. Nothing was changed.")
            return 1
        print(f"{len(load(conn))} demo reports saved in {settings.db_path.name}.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
