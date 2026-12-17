# Property Defect Desk: rules for AI assistants

Guideline: **simple, sufficient, explainable.** See `README.md` for the architecture and `data/README.md` for the data.

## Stack
- Python 3.12, FastAPI, Jinja2 (HTML from the server, no frontend build), local copy of Pico CSS
- `sqlite3` from the standard library, plain SQL, no ORM
- pydantic checks the AI answer; Ollama runs the model (name in `.env`)
- No new dependencies without asking

## Rules
- **Business rules only in `app/sql/views.sql`.** Python and templates read the results.
- The key of a property is always `owner_code + property_no`, also in URLs (`/properties/BIRCH/300`).
- Only `active` leases and `approved` rent items count. Unknown states do not count.
- The import replaces the portfolio tables only. It never touches `report`.
- **Changes to `report` are a new entry at the end of `MIGRATIONS`** in `app/db.py`. Never edit existing entries.
- The `ai_*` columns are written once and never overwritten.
- Text goes to the model only through `privacy.mask`.
- Reference date and paths come from `.env`, never hard-coded.
- `data/portfolio/` is generated. Change `scripts/generate_data.py`, not the CSV files.
- **Every change comes with a test.** Tests never need Ollama.
- Everything in English: code, comments, UI, data.
- Do not delete files or commit without being asked. Run `pytest` after every change.

## Commands
```
python -m pytest
python -m uvicorn app.main:app --reload
python -m scripts.generate_data
python -m scripts.load_demo
python -m scripts.evaluate
```
