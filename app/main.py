import json
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import anthropic
import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from psycopg.rows import dict_row

load_dotenv(Path(__file__).parent.parent / ".env")

from .ingest import process_note, process_voice
from .plan import (generate_plan, update_plan, update_settings, get_report,
                   get_history, list_reports, MODELS, DEFAULT_MODEL,
                   STATUSES, SECTION_LABELS, DEFAULT_SECTION_ORDER)

ROOT = Path(__file__).parent

VALID_VIEWS = ("capture", "list", "dashboard")

VALID_FIELDS = [
    "finance", "fitness", "legal", "medical", "property",
    "retail", "education", "software", "marketing", "hr", "other",
]


def _conn():
    return psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row)


@asynccontextmanager
async def lifespan(app: FastAPI):
    conn = _conn()
    try:
        conn.execute("ALTER TABLE items ADD COLUMN IF NOT EXISTS target_audience TEXT DEFAULT ''")
        conn.execute("ALTER TABLE items ADD COLUMN IF NOT EXISTS demand SMALLINT")
        conn.execute("ALTER TABLE reports ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ")
        conn.execute("ALTER TABLE reports ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'design'")
        conn.execute("ALTER TABLE reports ADD COLUMN IF NOT EXISTS section_order TEXT")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS report_history (
                id             BIGSERIAL PRIMARY KEY,
                report_id      BIGINT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
                action         TEXT NOT NULL,
                problem        TEXT NOT NULL,
                occurred_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
                model          TEXT,
                input_tokens   INT,
                output_tokens  INT,
                cost_usd       NUMERIC(10, 6)
            )
        """)
        for col_def in ("model TEXT", "input_tokens INT", "output_tokens INT", "cost_usd NUMERIC(10,6)"):
            col_name = col_def.split()[0]
            col_type = col_def.split(maxsplit=1)[1]
            conn.execute(f"ALTER TABLE report_history ADD COLUMN IF NOT EXISTS {col_name} {col_type}")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id              BIGSERIAL PRIMARY KEY,
                problem         TEXT NOT NULL,
                created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
                section_summary             TEXT,
                section_solution            TEXT,
                section_arch_technical      TEXT,
                section_arch_nontechnical   TEXT,
                section_market_demand       TEXT,
                section_sales_strategy      TEXT,
                section_revenue_model       TEXT,
                section_timeline            TEXT,
                section_learning            TEXT,
                section_impact              TEXT
            )
        """)
    finally:
        conn.close()
    yield


app = FastAPI(title="Idea Engine", lifespan=lifespan)
templates = Jinja2Templates(directory=ROOT / "templates")


VALID_SORTS = ("score", "demand")


@app.get("/", response_class=HTMLResponse)
def root():
    return RedirectResponse("/plan", status_code=302)


@app.get("/ideas", response_class=HTMLResponse)
def index(request: Request, view: str = "dashboard", sort: str = "score", field_filter: str = ""):
    if view not in VALID_VIEWS:
        view = "dashboard"
    if sort not in VALID_SORTS:
        sort = "score"

    items, total, categories = [], 0, []

    conn = _conn()
    try:
        categories = sorted({
            r["field"] for r in
            conn.execute("SELECT DISTINCT field FROM items WHERE field IS NOT NULL AND field != ''").fetchall()
        } | set(VALID_FIELDS))

        if view != "capture":
            order = f"{sort} DESC NULLS LAST, fetched_at DESC"
            items = conn.execute(
                f"SELECT id, source, title, body, summary, field, score, demand, is_pain,"
                f" target_audience, fetched_at FROM items ORDER BY {order} LIMIT 200"
            ).fetchall()
            total = conn.execute("SELECT COUNT(*) AS cnt FROM items").fetchone()["cnt"]

            if view == "dashboard" and field_filter and field_filter != "all":
                items = [it for it in items if (it["field"] or "other") == field_filter]
    finally:
        conn.close()

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "view": view,
            "items": items,
            "total": total,
            "categories": categories,
            "sort": sort,
            "field_filter": field_filter,
            "valid_fields": VALID_FIELDS,
        },
    )


@app.post("/ingest/text")
async def ingest_text(title: str = Form(""), body: str = Form(...), field: str = Form("")):
    conn = _conn()
    try:
        process_note(anthropic.Anthropic(), conn, body.strip(), title.strip(), field.strip())
    finally:
        conn.close()
    return RedirectResponse("/?view=list", status_code=303)


@app.post("/ingest/voice")
async def ingest_voice(audio: UploadFile = File(...), field: str = Form("")):
    suffix = Path(audio.filename or "audio.wav").suffix or ".wav"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await audio.read())
        tmp_path = Path(tmp.name)
    conn = _conn()
    try:
        process_voice(anthropic.Anthropic(), conn, tmp_path, field.strip())
    finally:
        conn.close()
        tmp_path.unlink(missing_ok=True)
    return RedirectResponse("/?view=list", status_code=303)


@app.get("/plan", response_class=HTMLResponse)
def plan_form(request: Request):
    conn = _conn()
    try:
        reports = list_reports(conn)
    finally:
        conn.close()
    return templates.TemplateResponse(request, "plan.html", {
        "reports": reports, "report": None, "models": MODELS, "default_model": DEFAULT_MODEL,
        "statuses": STATUSES,
    })


@app.post("/plan")
async def plan_submit(problem: str = Form(...), model: str = Form(DEFAULT_MODEL)):
    conn = _conn()
    try:
        report_id = generate_plan(anthropic.Anthropic(), conn, problem.strip(), model)
    finally:
        conn.close()
    return RedirectResponse(f"/plan/{report_id}", status_code=303)


@app.get("/plan/{report_id}", response_class=HTMLResponse)
def plan_view(request: Request, report_id: int):
    conn = _conn()
    try:
        report = get_report(conn, report_id)
        reports = list_reports(conn)
        history = get_history(conn, report_id) if report else []
    finally:
        conn.close()
    if report is None:
        return HTMLResponse("report not found", status_code=404)
    section_order = json.loads(report["section_order"]) if report.get("section_order") else DEFAULT_SECTION_ORDER
    return templates.TemplateResponse(request, "plan.html", {
        "reports": reports, "report": report, "history": history,
        "models": MODELS, "default_model": DEFAULT_MODEL,
        "statuses": STATUSES, "section_labels": SECTION_LABELS,
        "section_order": section_order,
    })


@app.post("/plan/{report_id}/update")
async def plan_update(report_id: int, problem: str = Form(...), model: str = Form(DEFAULT_MODEL)):
    conn = _conn()
    try:
        update_plan(anthropic.Anthropic(), conn, report_id, problem.strip(), model)
    finally:
        conn.close()
    return RedirectResponse(f"/plan/{report_id}#idea", status_code=303)


@app.post("/plan/{report_id}/status")
async def plan_status_update(report_id: int, status: str = Form(...)):
    conn = _conn()
    try:
        conn.execute("UPDATE reports SET status = %s WHERE id = %s", (status, report_id))
    finally:
        conn.close()
    return JSONResponse({"ok": True})


@app.post("/plan/{report_id}/delete")
async def plan_delete(report_id: int):
    conn = _conn()
    try:
        conn.execute("DELETE FROM reports WHERE id = %s", (report_id,))
    finally:
        conn.close()
    return RedirectResponse("/plan", status_code=303)


@app.post("/plan/{report_id}/settings")
async def plan_settings(report_id: int, status: str = Form("design"), section_order: str = Form("")):
    order = json.loads(section_order) if section_order else DEFAULT_SECTION_ORDER
    conn = _conn()
    try:
        update_settings(conn, report_id, status, order)
    finally:
        conn.close()
    return RedirectResponse(f"/plan/{report_id}#settings", status_code=303)
