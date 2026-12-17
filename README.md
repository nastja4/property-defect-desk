# Property Defect Desk

[![tests](https://github.com/nastja4/property-defect-desk/actions/workflows/tests.yml/badge.svg)](https://github.com/nastja4/property-defect-desk/actions/workflows/tests.yml)

A small web app for property managers. Tenants' defect reports arrive in one place, a local AI model suggests **trade** and **urgency**, and a person decides.

The idea behind it: AI can pre-sort a pile of reports, but it must not be the only thing standing between a smell of gas and an emergency call. So the app keeps working when the model is down or talks nonsense, fixed rules catch known dangers, and every AI suggestion stays visible next to the human decision.

![Worklist](docs/screenshots/worklist.png)

## Demo

![Correcting a suggestion and closing a report with a note](docs/demo.gif)

[Watch the whole demo](docs/demo.mp4) (76 seconds, no sound): from a new report to the AI suggestion, the safety rule, a correction and the closing note. The answers to the three new reports are real answers of the local model `qwen3.5:4b`, replayed for the recording, with the waiting time of about 12 seconds shortened.

## What it does

- **Report a defect** for a unit, with an optional photo. Only units that exist on the reference date can be chosen.
- **AI triage** suggests one of eight trades and one of three urgency levels with a short reason, and asks questions if the report is too vague.
- **Worklist** sorted by urgency, with filters. Accept a suggestion with one click or correct it; the original suggestion stays visible.
- **Close with a note.** "Done" opens a note field for what was repaired. The note stays with the report, even if it is reopened.
- **Property overview** with let and vacant units and the current base rent.

| Closing a report with a note | Reporting a defect |
|---|---|
| ![Closing note](docs/screenshots/closing-note.png) | ![Report form](docs/screenshots/report-form.png) |

![Properties](docs/screenshots/properties.png)

All data is fictional. The screenshots show the demo data, whose suggestions are written by hand, not produced by the model.

## Quick start

Needs Python 3.12 or newer.

**Windows (PowerShell)**
```
py -3.12 -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m scripts.load_demo
.venv\Scripts\python -m uvicorn app.main:app
```

**macOS / Linux**
```
python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m scripts.load_demo
.venv/bin/python -m uvicorn app.main:app
```

Then open http://127.0.0.1:8000. The second command is optional and fills the worklist with demo reports. Run the tests with `python -m pytest` from the same environment.

**For the AI triage**, install [Ollama](https://ollama.com) and run `ollama pull qwen3.5:4b` once. Without Ollama the app still works: new reports are saved as "unsorted", or as an emergency if a safety rule applies.

Settings are in `.env.example`. Copy it to `.env` to change the model, the paths or the reference date.

## How it works

```
Portfolio:  CSV files ──> tables ──> SQL views ──> pages
                                     (business rules)

Report:     text ─┬─> mask personal data ──> local model ──> check the answer ─┬─> proposal ──> person decides
                  └─> safety rule ─────────────────────────────────────────────┘
```

| File | Purpose |
|---|---|
| `app/sql/views.sql` | All business rules: which units exist, which are let, what counts as base rent |
| `app/db.py` | Connection, migrations, CSV import |
| `app/triage.py` | Prompt, model call, check of the answer, safety rule |
| `app/privacy.py` | Masks emails, phone numbers and names before the model call |
| `app/reports.py` | Validates and saves a report |
| `app/worklist.py` | Filter, accept, correct, close, reopen |
| `app/main.py` | Routes |
| `scripts/` | Data generator, demo data, evaluation |

## Design decisions

**The model's answer is never trusted blindly.** It has to match a fixed schema (pydantic). An unknown trade or a missing urgency means there is no suggestion. The report itself is always saved.

**A fixed safety rule on top of the model.** Patterns such as a smell of gas, sparks or a hot socket always make a report an emergency, whatever the model says and even if it does not answer. The patterns are cautious on purpose: "no smell of gas" also triggers them. A false alarm costs a phone call, a missed gas leak can cost much more.

**A local model.** Reports can contain personal data, and with Ollama they do not leave the computer. Emails, phone numbers and recognisable names are masked as well, so a switch to a hosted model would be less risky. Masking finds patterns, not every name: "Petra from next door" stays as it is.

**Suggestion and decision are stored separately.** The `ai_*` columns are never overwritten. This shows what people correct, which is the best basis for improving the triage.

**Business rules live in SQL views.** They can be read in one place and tested without the web app. SQLite without an ORM keeps the SQL visible.

**Server-rendered HTML.** The app consists of forms and tables, so there is no frontend build. It also works without JavaScript.

## Tests

The tests run without Ollama, because the model is replaced by a fake. The most important ones:

- **Figures** (`tests/test_rules.py`): a tiny portfolio with results you can check in your head, the limits of every rule (first day, last day, draft, cancelled), and a second calculation of the whole portfolio in plain Python that has to match the SQL views.
- **Unusable AI answers** (`tests/test_triage.py`): wrong trade, missing urgency, plain text, timeout. Nothing broken reaches the database.
- **Safety rule**: dangerous texts match with and without the model, harmless ones do not ("the smoke alarm needs a battery").
- **Data protection**: the request to the model contains the masked text.

GitHub Actions runs all tests on every push to `main`.

## Evaluating the AI

```
python -m scripts.evaluate                # with Ollama, writes docs/evaluation.md
python -m scripts.evaluate --rules-only   # safety rule alone
```

The script runs 28 labelled reports through the triage. It compares the model alone with the model plus safety rule, and lists every difference.

Results with `qwen3.5:4b` on 17 December 2026. After the first run, I added one line to the prompt for each trade, explaining what belongs to it, and the instruction to go by the cause of a defect and not by the damage.

| Measure | First prompt | With trade explanations |
|---|---|---|
| Trade correct | 21 of 28 | 27 of 28 |
| Urgency correct | 25 of 28 | 26 of 28 |
| Emergencies found | 8 of 8 | 8 of 8 |
| False alarms | 1 of 20 | 0 of 20 |
| Asked a question exactly when expected | 26 of 28 | 26 of 28 |

**The new numbers are probably too good.** I wrote the explanations after seeing the mistakes of the first run and measured them on the same 28 reports. A fair test needs new reports that played no part in writing the prompt. I also wrote the examples myself, so they show tendencies, not how the app would do on real reports.

- **What improved:** water coming through a ceiling is no longer sorted as "damp and mould", and a toilet that does not flush is no longer an emergency.
- **What got worse:** a broken light on a dark staircase was "urgent" and is now "routine".
- **What is still wrong:** that light is sorted as "electrical" instead of "shared and outdoor areas". A report with two defects is rated too low, and the model asks no question about it. It also asks nothing about a report that only says "we have a problem".
- **The safety rule** changed nothing in either run. Alone it finds five of the eight emergencies; the other three (no heating with a seriously ill person at home, a loose roof tile, a person stuck in a lift) have no keyword to match. It is there for the day the model is wrong or does not answer.

Every example of the latest run: [docs/evaluation.md](docs/evaluation.md).

## Limits

- No login and no roles: everyone sees everything. Do not put it on the internet like this.
- A report has one trade. Two defects in one report lead to a question, not to two reports.
- Photos are stored but not analysed.
- The model call runs while the tenant waits, up to a minute. A background job would be better.
- Closing a reopened report again replaces the earlier note. There is no history of notes.

## Built with AI

I built this project with Claude Code as coding assistant. `CLAUDE.md` contains the rules it has to follow.

## Licence

[MIT](LICENSE). Includes an unchanged copy of [Pico CSS](https://picocss.com) (MIT).
