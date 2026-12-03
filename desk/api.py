"""FastAPI app: JSON endpoints for the dashboard page, upload, plan, UTM and report downloads."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import (analytics, backtest, db, funnel, importer, metrics, pacing, plan, report, report_html, sample,
               spread, utm)
from .conjura import PAID_CHANNELS

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


class CampaignIn(BaseModel):
    account: str
    name: str
    channel: str
    budget: float
    start_date: str
    end_date: str
    owner: str
    status: str = "draft"
    utm_campaign: str | None = None
    note: str = ""


class StatusIn(BaseModel):
    status: str
    changed_by: str = ""
    reason: str = ""


class CampaignEdit(BaseModel):
    changes: dict
    changed_by: str
    reason: str = ""


class UtmIn(BaseModel):
    account: str
    base_url: str
    utm_campaign: str
    source: str | None = None
    medium: str | None = None
    content: str | None = None
    term: str | None = None


class UtmCheckIn(BaseModel):
    account: str
    url: str


def create_app(db_path: str | Path = "desk.sqlite3", load_demo: bool = True) -> FastAPI:
    app = FastAPI(title="channel-weekly-desk")
    conn = db.connect(db_path)
    lock = threading.Lock()  # one SQLite connection shared by the worker threads
    if load_demo and not db.accounts(conn):
        sample.load_demo(conn)
    app.state.conn = conn

    def account_or_404(key: str) -> dict:
        row = conn.execute("SELECT * FROM accounts WHERE key = ?", (key,)).fetchone()
        if row is None:
            raise HTTPException(404, f"unknown account '{key}'")
        return dict(row)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code)

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    def check_method(method: str, band: str = "fixed") -> None:
        if method not in spread.METHODS:
            raise HTTPException(400, f"pacing method must be one of: {', '.join(spread.METHODS)}")
        if band not in pacing.BAND_RULES:
            raise HTTPException(400, f"band rule must be one of: {', '.join(pacing.BAND_RULES)}")

    @app.get("/api/accounts")
    def accounts():
        with lock:
            return db.accounts(conn)

    @app.get("/api/definitions")
    def definitions():
        return {
            "channels": PAID_CHANNELS,
            "statuses": plan.STATUSES,
            "transitions": {k: sorted(v) for k, v in plan.TRANSITIONS.items()},
            "editable": {k: sorted(v) for k, v in plan.EDITABLE.items()},
            "metrics": {k: {"label": a, "formula": b, "needs": c} for k, (a, b, c) in metrics.DEFINITIONS.items()},
            "date_formats": list(importer.DATE_FORMATS),
            "pacing_methods": list(spread.METHODS),
            "band_rules": list(pacing.BAND_RULES),
            "comparisons": list(report.COMPARISONS),
        }

    @app.get("/api/dashboard")
    def dashboard(account: str, channel: str | None = None, week: str | None = None,
                  method: str = "straight_line", band: str = "fixed"):
        if channel and channel not in PAID_CHANNELS:
            raise HTTPException(400, f"unknown channel '{channel}'")
        check_method(method, band)
        with lock:
            acc = account_or_404(account)
            cw = analytics.channel_week_table(conn, account, channel)
            weeks = sorted({r["week"] for r in cw})
            if week and week not in weeks:
                raise HTTPException(400, f"no data for week '{week}'")
            return {
                "account": acc,
                "weeks": weeks,
                "channel_week": cw,
                "channel_table": analytics.channel_table(conn, account, week),
                "blended_by_week": analytics.blended_by_week(conn, account),
                "blended_total": analytics.blended_total(conn, account, week),
                "weekly_budget": pacing.weekly_spend_vs_budget(conn, account, channel, method),
                "channel_budget": pacing.channel_spend_vs_budget(conn, account, method=method, band_rule=band),
                "funnel": funnel.funnel(conn, account, week, channel),
                "withheld": analytics.withheld_share(cw),
            }

    @app.get("/api/ratio-gap")
    def ratio_gap(account: str):
        with lock:
            account_or_404(account)
            return analytics.ratio_gap(conn, account)

    @app.get("/api/pacing-methods")
    def pacing_methods(account: str):
        with lock:
            account_or_404(account)
            rows = backtest.compare_methods(conn, account)
            by_week = backtest.flag_rates(conn, account)
        return {"rows": rows, "flag_rates": by_week, "miss_pct": backtest.MISS * 100, "recommended": backtest.recommend(rows), "min_gain_pp": backtest.MIN_GAIN_PP,
                "first_judged_day": backtest.FIRST_JUDGED_DAY, "band_pct": pacing.ON_PACE_BAND}

    # ------------------------------------------------------------ plan
    def plan_call(fn, *args, **kwargs):
        with lock:
            try:
                return fn(conn, *args, **kwargs)
            except plan.PlanError as exc:
                code = 404 if str(exc).startswith("no campaign") else 422
                raise HTTPException(code, str(exc)) from None

    @app.get("/api/campaigns")
    def campaigns(account: str, method: str = "straight_line", band: str = "fixed"):
        check_method(method, band)
        with lock:
            account_or_404(account)
            return [pacing.campaign_pacing(conn, c, method=method, band_rule=band)
                    for c in plan.list_campaigns(conn, account)]

    @app.post("/api/campaigns", status_code=201)
    def create_campaign(body: CampaignIn):
        cid = plan_call(plan.create_campaign, **body.model_dump())
        return plan_call(plan.get_campaign, cid)

    @app.post("/api/campaigns/{campaign_id}/status")
    def set_status(campaign_id: int, body: StatusIn):
        return plan_call(plan.change_status, campaign_id, body.status, body.changed_by, body.reason)

    @app.patch("/api/campaigns/{campaign_id}")
    def edit_campaign(campaign_id: int, body: CampaignEdit):
        if not body.changes:
            raise HTTPException(400, "no changes given")
        return plan_call(plan.update_campaign, campaign_id, body.changes, body.changed_by, body.reason)

    @app.get("/api/campaigns/{campaign_id}/changes")
    def campaign_changes(campaign_id: int):
        return plan_call(plan.change_log, campaign_id)

    # ------------------------------------------------------------ import
    @app.post("/api/import")
    async def upload(file: UploadFile = File(...), kind: str = Form("channel"), account: str = Form(...),
                     channel: str = Form(""), currency: str = Form(""), date_format: str = Form("auto"),
                     mapping: str = Form(""), preview: bool = Form(False)):
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "file is larger than 5 MB; split it by month")
        if not data:
            raise HTTPException(400, "the file is empty")
        try:
            mapping_dict = json.loads(mapping) if mapping.strip() else None
            if mapping_dict is not None and not isinstance(mapping_dict, dict):
                raise ValueError
        except ValueError:
            raise HTTPException(400, 'mapping must be JSON like {"spend": "Cost"}') from None
        with lock:
            account_or_404(account)
            try:
                res = importer.import_file(conn, file.filename or "upload.csv", data, kind, account=account,
                                           channel=channel or None, currency=currency or None,
                                           mapping=mapping_dict, date_format=date_format, dry_run=preview)
            except importer.ImportError_ as exc:
                raise HTTPException(400, str(exc)) from None
            return res.as_dict()

    @app.get("/api/imports")
    def imports():
        with lock:
            return importer.list_imports(conn)

    @app.get("/api/imports/{import_id}/rejected.csv")
    def rejected(import_id: int):
        with lock:
            text = importer.rejected_csv(conn, import_id)
        if text is None:
            raise HTTPException(404, f"no import with id {import_id}")
        return Response(text, media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="import-{import_id}-rejected.csv"'})

    @app.delete("/api/imports/{import_id}")
    def delete_import(import_id: int):
        with lock:
            if importer.rejected_csv(conn, import_id) is None:
                raise HTTPException(404, f"no import with id {import_id}")
            return {"removed_rows": importer.delete_import(conn, import_id)}

    # ------------------------------------------------------------ UTM
    def known(account: str) -> set[str]:
        return {c["utm_campaign"] for c in plan.list_campaigns(conn, account) if c["status"] != "cancelled"}

    @app.post("/api/utm/build")
    def utm_build(body: UtmIn):
        with lock:
            account_or_404(body.account)
            camp = conn.execute("SELECT channel FROM campaigns WHERE account = ? AND utm_campaign = ?",
                                (body.account, body.utm_campaign)).fetchone()
            return utm.build_link(body.base_url, body.utm_campaign, camp["channel"] if camp else None,
                                  source=body.source, medium=body.medium, content=body.content, term=body.term,
                                  known_campaigns=known(body.account))

    @app.post("/api/utm/check")
    def utm_check(body: UtmCheckIn):
        with lock:
            account_or_404(body.account)
            return utm.check_link(body.url, known(body.account))

    # ------------------------------------------------------------ report
    def build_report(account: str, week: str | None, method: str, compare: str, band: str) -> dict:
        check_method(method, band)
        account_or_404(account)
        try:
            return report.weekly_report(conn, account, week, method, compare, band)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.get("/api/report")
    def weekly(account: str, week: str | None = None, method: str = "straight_line",
               compare: str = "previous_week", band: str = "fixed"):
        with lock:
            return build_report(account, week, method, compare, band)

    @app.get("/report/print", response_class=HTMLResponse)
    def weekly_print(account: str, week: str | None = None, method: str = "straight_line",
                     compare: str = "previous_week", band: str = "fixed"):
        with lock:
            r = build_report(account, week, method, compare, band)
        return HTMLResponse(report_html.to_html(r))

    @app.get("/api/report.csv")
    def weekly_csv(account: str, week: str | None = None, method: str = "straight_line",
               compare: str = "previous_week", band: str = "fixed"):
        with lock:
            r = build_report(account, week, method, compare, band)
        return Response(report.to_csv(r), media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="weekly-{account}-{r["week"]}.csv"'})

    @app.get("/api/report.xlsx")
    def weekly_xlsx(account: str, week: str | None = None, method: str = "straight_line",
               compare: str = "previous_week", band: str = "fixed"):
        with lock:
            r = build_report(account, week, method, compare, band)
        return Response(report.to_xlsx(r),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="weekly-{account}-{r["week"]}.xlsx"'})

    if STATIC.exists():
        app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
