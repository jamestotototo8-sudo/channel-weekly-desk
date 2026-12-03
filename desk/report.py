"""Weekly report: per-channel and blended figures for one ISO week, the change from the
week before, a plain-English line for each finding, and CSV / .xlsx export.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import sqlite3

from openpyxl import Workbook
from openpyxl.styles import Font

from . import analytics, metrics, pacing, plan

NOT_COMPUTABLE = "not computable"
BIG_MOVE_PCT = 20.0


def latest_week(conn: sqlite3.Connection, account: str) -> str | None:
    last = pacing.last_data_date(conn, account)
    return pacing.iso_week(last) if last else None


def previous_week(week: str) -> str:
    year, num = week.split("-W")
    monday = dt.date.fromisocalendar(int(year), int(num), 1)
    return pacing.iso_week(monday - dt.timedelta(days=7))


def week_dates(week: str) -> tuple[str, str]:
    year, num = week.split("-W")
    monday = dt.date.fromisocalendar(int(year), int(num), 1)
    return monday.isoformat(), (monday + dt.timedelta(days=6)).isoformat()


def _change(new, old) -> float | None:
    v = metrics.pct_change(new, old).value
    return round(v, 1) if v is not None else None


def weekly_report(conn: sqlite3.Connection, account: str, week: str | None = None,
                  method: str = "straight_line") -> dict:
    acc = conn.execute("SELECT * FROM accounts WHERE key = ?", (account,)).fetchone()
    if acc is None:
        raise ValueError(f"unknown account '{account}'")
    week = week or latest_week(conn, account)
    if week is None:
        raise ValueError("no data loaded for this account")
    prev = previous_week(week)
    cur_rows = {r["channel"]: r for r in analytics.channel_table(conn, account, week)}
    prev_rows = {r["channel"]: r for r in analytics.channel_table(conn, account, prev)}
    budgets = {r["channel"]: r for r in pacing.weekly_spend_vs_budget(conn, account, method=method) if r["week"] == week}

    channels = []
    for ch in sorted(set(cur_rows) | set(budgets)):
        c = cur_rows.get(ch)
        p = prev_rows.get(ch, {})
        b = budgets.get(ch, {})
        row = {
            "channel": ch,
            "spend": c["spend"] if c else 0.0,
            "spend_prev": p.get("spend"),
            "spend_change_pct": _change(c["spend"] if c else 0.0, p.get("spend")),
            "budget": b.get("budget", 0.0),
            "spend_pct_of_budget": b.get("spend_pct_of_budget"),
            "impressions": c["impressions"] if c else 0,
            "clicks": c["clicks"] if c else 0,
        }
        for name in analytics.RATIO_METRICS:
            row[name] = c[name] if c else None
            row[f"{name}_reason"] = c[f"{name}_reason"] if c else "no rows loaded for this week"
        row["ctr_prev"] = p.get("ctr")
        row["ctr_change_pct"] = _change(row["ctr"], p.get("ctr"))
        row["notes"] = b.get("notes", "data for 0 of 7 days" if not c else "")
        channels.append(row)

    blended_now = analytics.blended_total(conn, account, week)
    blended_prev = analytics.blended_total(conn, account, prev)
    blended = {k: blended_now[k] for k in blended_now}
    for k in ("spend", "purchases", "revenue", "blended_cpa", "blended_roas", "blended_conversion_rate"):
        blended[f"{k}_prev"] = blended_prev[k]
        blended[f"{k}_change_pct"] = _change(blended_now[k], blended_prev[k])

    campaigns = [pacing.campaign_pacing(conn, c, min(dt.date.fromisoformat(week_dates(week)[1]),
                                                     pacing.last_data_date(conn, account)), method)
                 for c in plan.list_campaigns(conn, account)
                 if c["status"] != "cancelled" and c["start_date"] <= week_dates(week)[1]
                 and c["end_date"] >= week_dates(week)[0]]
    start, end = week_dates(week)
    report = {
        "account": account, "label": acc["label"], "currency": acc["currency"], "week": week,
        "week_start": start, "week_end": end, "previous_week": prev, "pacing_method": method,
        "channels": channels, "blended": blended, "campaigns": campaigns,
    }
    report["explanations"] = explain(report)
    return report


def _money(x: float, cur: str) -> str:
    return f"{x:,.2f} {cur}"


def explain(r: dict) -> list[str]:
    """One plain sentence per finding, in the order an analyst would read them out."""
    cur, b, lines = r["currency"], r["blended"], []
    if b["spend_prev"]:
        direction = "up" if b["spend"] >= b["spend_prev"] else "down"
        lines.append(f"Total paid spend was {_money(b['spend'], cur)}, {direction} "
                     f"{abs(b['spend_change_pct']):.1f}% from {_money(b['spend_prev'], cur)} the week before.")
    else:
        lines.append(f"Total paid spend was {_money(b['spend'], cur)}; there is no previous week to compare.")
    incomplete = [c["channel"] for c in r["channels"] if c["notes"] and "data for" in c["notes"]]
    if incomplete:
        lines.append(f"{len(incomplete)} channel(s) have missing days this week ({', '.join(incomplete)}), "
                     "so total spend is understated and the blended figures below look better than they are; "
                     "load the missing export before reading them.")
    if b["blended_roas"] is not None:
        lines.append(
            f"Across the whole business, each 1.00 {cur} of paid spend was matched by "
            f"{b['blended_roas']:.2f} {cur} of revenue (blended ROAS), and a purchase cost "
            f"{_money(b['blended_cpa'], cur)} of paid spend on average (blended CPA). "
            "These are blended figures: they include purchases that no ad caused, and cannot be split by channel.")
    else:
        lines.append(f"Blended ROAS is {NOT_COMPUTABLE}: {b['blended_roas_reason']}.")
    withheld = [c["channel"] for c in r["channels"] if c["cpa"] is None and c["spend"]]
    if withheld:
        reason = next(c["cpa_reason"] for c in r["channels"] if c["channel"] == withheld[0])
        lines.append(f"Channel CPA and ROAS are {NOT_COMPUTABLE} for {len(withheld)} channel(s): {reason}.")
    for c in r["channels"]:
        if c["notes"] and "data for" in c["notes"]:
            # missing days would read as under-spend; say the week is incomplete instead
            lines.append(f"{c['channel']}: {c['notes']}; its weekly figures are incomplete "
                         "and are not compared with budget.")
            continue
        if c["spend_pct_of_budget"] is not None and c["spend_pct_of_budget"] > 110:
            lines.append(f"{c['channel']} spent {c['spend_pct_of_budget']:.0f}% of its weekly budget "
                         f"({_money(c['spend'], cur)} against {_money(c['budget'], cur)}).")
        elif c["spend_pct_of_budget"] is not None and c["spend_pct_of_budget"] < 90:
            lines.append(f"{c['channel']} spent only {c['spend_pct_of_budget']:.0f}% of its weekly budget "
                         f"({_money(c['spend'], cur)} against {_money(c['budget'], cur)}).")
        if c["ctr_change_pct"] is not None and abs(c["ctr_change_pct"]) >= BIG_MOVE_PCT:
            lines.append(f"{c['channel']} click-through rate moved {c['ctr_change_pct']:+.1f}% "
                         f"({c['ctr_prev'] * 100:.2f}% to {c['ctr'] * 100:.2f}%).")
    return lines


# ---------------------------------------------------------------- export

CHANNEL_COLUMNS = [
    ("channel", "Channel"), ("spend", "Spend"), ("spend_prev", "Spend previous week"),
    ("spend_change_pct", "Spend change %"), ("budget", "Weekly budget (illustrative in demo)"),
    ("spend_pct_of_budget", "Spend % of budget"), ("impressions", "Impressions"), ("clicks", "Clicks"),
    ("ctr", "CTR"), ("ctr_change_pct", "CTR change %"), ("cpc", "CPC"), ("cpm", "CPM"),
    ("conversion_rate", "Conversion rate"), ("cpa", "CPA"), ("roas", "ROAS"), ("notes", "Notes"),
]
WITH_REASON = {"ctr", "cpc", "cpm", "conversion_rate", "cpa", "roas"}


def safe_text(value):
    """Stop spreadsheet apps from running user text as a formula (CSV/formula injection)."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _cell(row: dict, key: str):
    v = row.get(key)
    if key in WITH_REASON and v is None:
        return f"{NOT_COMPUTABLE}: {row[key + '_reason']}"
    return safe_text(v)


def to_csv(r: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([safe_text(f"Weekly report {r['week']} ({r['week_start']} to {r['week_end']}), "
                          f"{r['label']}, amounts in {r['currency']}, budget spread: {r['pacing_method']}")])
    w.writerow([h for _, h in CHANNEL_COLUMNS])
    for row in r["channels"]:
        w.writerow([_cell(row, k) for k, _ in CHANNEL_COLUMNS])
    b = r["blended"]
    w.writerow([])
    w.writerow(["Blended (all paid channels vs business-wide outcomes)", "This week", "Previous week", "Change %"])
    for key, label in BLENDED_ROWS:
        w.writerow([label, _blended(b, key), b.get(f"{key}_prev"), b.get(f"{key}_change_pct")])
    w.writerow([])
    w.writerow(["What the numbers say"])
    for line in r["explanations"]:
        w.writerow([safe_text(line)])
    return buf.getvalue()


BLENDED_ROWS = [("spend", "Paid spend"), ("purchases", "Purchases"), ("revenue", "Revenue"),
                ("blended_cpa", "Blended CPA"), ("blended_roas", "Blended ROAS"),
                ("blended_conversion_rate", "Blended conversion rate")]


def _blended(b: dict, key: str):
    v = b.get(key)
    if v is None and f"{key}_reason" in b:
        return f"{NOT_COMPUTABLE}: {b[key + '_reason']}"
    return v


FORMATS = {"Spend": "#,##0.00", "Spend previous week": "#,##0.00", "Weekly budget (illustrative in demo)": "#,##0.00",
           "CTR": "0.00%", "Conversion rate": "0.00%", "CPC": "#,##0.00", "CPM": "#,##0.00", "CPA": "#,##0.00",
           "ROAS": "0.00", "Impressions": "#,##0", "Clicks": "#,##0"}


def to_xlsx(r: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append([safe_text(f"Weekly report {r['week']} ({r['week_start']} to {r['week_end']})")])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([safe_text(f"Account: {r['label']}; amounts in {r['currency']}; "
                         f"budget spread: {r['pacing_method']}")])
    ws.append([])
    ws.append(["Blended (all paid channels vs business-wide outcomes)", "This week", "Previous week", "Change %"])
    for key, label in BLENDED_ROWS:
        ws.append([label, _blended(r["blended"], key), r["blended"].get(f"{key}_prev"),
                   r["blended"].get(f"{key}_change_pct")])
    ws.append([])
    ws.append(["What the numbers say"])
    for line in r["explanations"]:
        ws.append([safe_text(line)])
    ws.column_dimensions["A"].width = 60

    ch = wb.create_sheet("Channels")
    headers = [h for _, h in CHANNEL_COLUMNS]
    ch.append(headers)
    for row in r["channels"]:
        ch.append([_cell(row, k) for k, _ in CHANNEL_COLUMNS])
    for i, h in enumerate(headers, start=1):
        ch.cell(1, i).font = Font(bold=True)
        fmt = FORMATS.get(h)
        if fmt:
            for rr in range(2, ch.max_row + 1):
                if isinstance(ch.cell(rr, i).value, (int, float)):
                    ch.cell(rr, i).number_format = fmt

    cp = wb.create_sheet("Campaigns")
    cols = ["name", "channel", "owner", "status", "start_date", "end_date", "budget", "spend",
            "expected_to_date", "pace_pct", "flag", "note"]
    cp.append(cols)
    for c in r["campaigns"]:
        cp.append([safe_text(c[k]) for k in cols])

    d = wb.create_sheet("Definitions")
    d.append(["Metric", "Name", "Formula", "Needs"])
    for key, (label, formula, needs) in metrics.DEFINITIONS.items():
        d.append([key, label, formula, needs])
    d.append([])
    d.append(["Ratios are computed as sum of numerator / sum of denominator for the week, "
              "never as an average of daily ratios."])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
