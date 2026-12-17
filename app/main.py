"""Routes of the Property Defect Desk.

Routes are `def`, not `async def`: sqlite3 and the model call block. FastAPI runs `def` routes
in a thread pool, so a slow model answer does not stop the rest of the app.
"""

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import db, formatting, reports, worklist
from app.config import settings
from app.triage import triage

APP_DIR = Path(__file__).parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    """On start: bring the report table up to date, then load the portfolio."""
    conn = db.connect(settings.db_path)
    try:
        db.migrate(conn)
        db.import_portfolio(conn, settings.data_dir, settings.reference_date)
    finally:
        conn.close()
    yield


app = FastAPI(title="Property Defect Desk", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
templates = Jinja2Templates(directory=APP_DIR / "templates")
templates.env.filters |= {
    "euro": formatting.euro, "area": formatting.area, "day": formatting.day,
    "moment": formatting.moment, "json_list": formatting.json_list,
}
templates.env.globals["reference_date"] = settings.reference_date


def get_db():
    """One database connection per request."""
    conn = db.connect(settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


@app.exception_handler(reports.NotFound)
def handle_not_found(request: Request, error: reports.NotFound):
    return error_page(request, 404, str(error))


@app.exception_handler(worklist.InvalidValue)
def handle_invalid_value(request: Request, error: worklist.InvalidValue):
    return error_page(request, 400, str(error))


def error_page(request: Request, status_code: int, message: str):
    return templates.TemplateResponse(request, "error.html", {"message": message},
                                      status_code=status_code)


# --- Portfolio ---

@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/worklist")


@app.get("/properties", response_class=HTMLResponse)
def property_list(request: Request, conn: sqlite3.Connection = Depends(get_db)):
    return templates.TemplateResponse(request, "properties.html", {
        "properties": conn.execute(
            "SELECT * FROM property_summary ORDER BY owner_code, property_no").fetchall(),
        "total": conn.execute("SELECT * FROM portfolio_total").fetchone(),
    })


@app.get("/properties/{owner_code}/{property_no}", response_class=HTMLResponse)
def property_detail(request: Request, owner_code: str, property_no: int,
                    conn: sqlite3.Connection = Depends(get_db)):
    summary = conn.execute(
        "SELECT * FROM property_summary WHERE owner_code = ? AND property_no = ?",
        (owner_code, property_no),
    ).fetchone()
    if summary is None:
        raise reports.NotFound(f"Property {owner_code}/{property_no} not found")
    return templates.TemplateResponse(request, "property.html", {
        "property": summary, "units": reports.units_of(conn, owner_code, property_no),
    })


# --- Report a defect ---

def show_form(request: Request, conn: sqlite3.Connection, property_value: str | None,
              errors: tuple[str, ...] | list[str] = (), unit_id: int | None = None, description: str = "",
              status_code: int = 200):
    """Form in two steps: choose the property, then unit, description and photo."""
    properties = reports.all_properties(conn)
    key = reports.parse_property_key(property_value)
    chosen = next((p for p in properties if (p["owner_code"], p["property_no"]) == key), None)
    if property_value and chosen is None:
        errors = [*errors, "This property does not exist. Please choose one from the list."]
    return templates.TemplateResponse(request, "report_form.html", {
        "properties": properties, "chosen": chosen,
        "units": reports.units_of(conn, *key) if chosen else [],
        "errors": errors, "unit_id": unit_id, "description": description,
        "max_description": reports.MAX_DESCRIPTION,
    }, status_code=status_code)


@app.get("/reports/new", response_class=HTMLResponse)
def new_report(request: Request, property: str | None = None, unit_id: str | None = None,
               conn: sqlite3.Connection = Depends(get_db)):
    """?property=BIRCH/300 skips step 1, &unit_id=... preselects the unit."""
    return show_form(request, conn, property, unit_id=reports.parse_unit_id(unit_id))


@app.post("/reports", response_class=HTMLResponse)
def create_report(request: Request, property: str = Form(""), unit_id: str = Form(""),
                  description: str = Form(""), photo: UploadFile | None = None,
                  conn: sqlite3.Connection = Depends(get_db)):
    """Validate on the server, run the triage, save. Errors show the form again."""
    key = reports.parse_property_key(property)
    if key is None:
        return show_form(request, conn, None, ["Please choose a property."], status_code=400)
    unit = reports.parse_unit_id(unit_id)
    # One byte more than allowed is enough to recognise a file that is too large.
    content = photo.file.read(reports.MAX_PHOTO_BYTES + 1) if photo and photo.filename else None
    errors = reports.validate(conn, key, unit, description, content)
    if errors:
        return show_form(request, conn, property, errors, unit, description, status_code=400)
    result = triage(description)
    photo_file = reports.save_photo(settings.upload_dir, content) if content else None
    report_id = reports.save(conn, key, unit, description, result, photo_file)
    return RedirectResponse(f"/reports/{report_id}", status_code=303)


@app.get("/reports/{report_id}", response_class=HTMLResponse)
def report_saved(request: Request, report_id: int, conn: sqlite3.Connection = Depends(get_db)):
    return templates.TemplateResponse(request, "report_saved.html",
                                      {"report": reports.get(conn, report_id)})


@app.get("/reports/{report_id}/photo")
def report_photo(report_id: int, conn: sqlite3.Connection = Depends(get_db)):
    """The file name comes from the database, never from the address."""
    report = reports.get(conn, report_id)
    if not report["photo_file"]:
        raise reports.NotFound(f"Report {report_id} has no photo")
    path = settings.upload_dir / report["photo_file"]
    if not path.is_file():
        raise reports.NotFound(f"The photo of report {report_id} is missing")
    return FileResponse(path)


# --- Worklist ---

def form_filter(f_property: str = Form(""), f_urgency: str = Form(""), f_trade: str = Form(""),
                f_status: str = Form("")) -> worklist.Filter:
    """Current filter from hidden form fields, so that an action returns to the same list."""
    return worklist.parse_filter(f_property, f_urgency, f_trade, f_status)


@app.get("/worklist", response_class=HTMLResponse)
def show_worklist(request: Request, property: str | None = None, urgency: str | None = None,
                  trade: str | None = None, status: str | None = None, closed: int | None = None,
                  conn: sqlite3.Connection = Depends(get_db)):
    """`closed` is only set by the redirect after closing and shows the message at the top."""
    f = worklist.parse_filter(property, urgency, trade, status)
    properties = reports.all_properties(conn)
    if f.property and f.property not in [(p["owner_code"], p["property_no"]) for p in properties]:
        raise worklist.InvalidValue(f"Unknown property: {property}")
    just_closed = reports.get(conn, closed) if closed else None
    if just_closed and just_closed["status"] != "closed":
        just_closed = None
    counts = worklist.count_by_urgency(conn, f)
    return templates.TemplateResponse(request, "worklist.html", {
        "filter": f,
        "filter_property": "{}/{}".format(*f.property) if f.property else "",
        "properties": properties,
        "reports": worklist.list_reports(conn, f),
        "just_closed": just_closed,
        "urgency_buttons": [
            {"text": f"{level or 'all'} ({counts[level or 'all']})",
             "url": worklist.filter_url(f, urgency=level), "active": f.urgency == level}
            for level in (None, *worklist.URGENCY_LEVELS)
        ],
        "status_buttons": [
            {"text": s, "url": worklist.filter_url(f, status=s), "active": f.status == s}
            for s in worklist.STATUSES
        ],
        "trades": worklist.TRADES, "urgencies": worklist.URGENCIES, "max_note": worklist.MAX_NOTE,
    })


def back_to_row(f: worklist.Filter, report_id: int) -> RedirectResponse:
    return RedirectResponse(f"{worklist.filter_url(f)}#report-{report_id}", status_code=303)


@app.post("/worklist/{report_id}/accept")
def accept_report(report_id: int, f: worklist.Filter = Depends(form_filter),
                  conn: sqlite3.Connection = Depends(get_db)):
    worklist.accept(conn, report_id)
    return back_to_row(f, report_id)


@app.post("/worklist/{report_id}/classify")
def classify_report(report_id: int, trade: str = Form(""), urgency: str = Form(""),
                    f: worklist.Filter = Depends(form_filter),
                    conn: sqlite3.Connection = Depends(get_db)):
    worklist.classify(conn, report_id, trade, urgency)
    return back_to_row(f, report_id)


@app.post("/worklist/{report_id}/close")
def close_report(report_id: int, note: str = Form(""), f: worklist.Filter = Depends(form_filter),
                 conn: sqlite3.Connection = Depends(get_db)):
    """The closed report leaves the default list, so a message with "Reopen" appears instead."""
    worklist.close(conn, report_id, note)
    return RedirectResponse(worklist.filter_url(f, closed=report_id), status_code=303)


@app.post("/worklist/{report_id}/reopen")
def reopen_report(report_id: int, f: worklist.Filter = Depends(form_filter),
                  conn: sqlite3.Connection = Depends(get_db)):
    worklist.reopen(conn, report_id)
    return back_to_row(f, report_id)
