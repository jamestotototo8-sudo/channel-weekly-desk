"""Spend against budget: per campaign to date, and per channel and ISO week.

How a budget is spread over a campaign's days is chosen by `method` (see spread.py):
straight line (every day equal), weekday-weighted from the channel's last 8 weeks, or shaped
like the same days a year earlier (52 weeks, or 53 to line up Black Friday).
A week's budget for a channel is the sum, over its campaigns, of the budget expected
for the campaign days inside that week. Weeks are ISO weeks, Monday to Sunday, named like
2024-W01; the ISO year can differ from the calendar year at a year end
(2024-12-30 is in 2025-W01).

A campaign is "on pace" while spend to date is within a band around the expected spend to date.
Two band rules:

* fixed: +-10% on every day.
* tapered: +-10% x sqrt(campaign days / days elapsed), so +-20% a quarter of the way in and
  +-10% on the last day. A total of n days wobbles less, relative to its size, as n grows (for
  independent days, like 1 / sqrt(n)), so early in a flight the same wobble is no evidence of
  over- or under-spending. backtest.flag_rates shows what each rule costs and catches.
"""
from __future__ import annotations

import datetime as dt
import math
import sqlite3

from . import spread

ON_PACE_BAND = 10.0  # percent either side of the expected spend to date
BAND_RULES = ("fixed", "tapered")


def pace_band(rule: str, days_elapsed: int, days_total: int) -> float:
    """Half-width of the on-pace band, in percent of the expected spend to date."""
    if rule not in BAND_RULES:
        raise ValueError(f"band rule must be one of: {', '.join(BAND_RULES)}")
    if rule == "fixed":
        return ON_PACE_BAND
    return ON_PACE_BAND * math.sqrt(days_total / days_elapsed)


def pace_flag(pace_pct: float, band: float) -> str:
    if pace_pct > 100 + band:
        return "ahead of plan"
    if pace_pct < 100 - band:
        return "behind plan"
    return "on pace"


def iso_week(d: dt.date | str) -> str:
    d = dt.date.fromisoformat(d) if isinstance(d, str) else d
    year, week, _ = d.isocalendar()
    return f"{year}-W{week:02d}"


def week_monday(d: dt.date | str) -> dt.date:
    d = dt.date.fromisoformat(d) if isinstance(d, str) else d
    return d - dt.timedelta(days=d.weekday())


def overlap_days(a_start: dt.date, a_end: dt.date, b_start: dt.date, b_end: dt.date) -> int:
    return max(0, (min(a_end, b_end) - max(a_start, b_start)).days + 1)


def last_data_date(conn: sqlite3.Connection, account: str) -> dt.date | None:
    row = conn.execute("SELECT MAX(date) FROM channel_daily WHERE account = ?", (account,)).fetchone()
    return dt.date.fromisoformat(row[0]) if row[0] else None


def campaign_pacing(conn: sqlite3.Connection, c: dict, as_of: dt.date | None = None,
                    method: str = "straight_line", band_rule: str = "fixed") -> dict:
    """Where a campaign stands on `as_of` (default: the account's last day with data)."""
    profile, method_note = spread.campaign_profile(conn, c, method)
    as_of = as_of or last_data_date(conn, c["account"]) or dt.date.today()
    start, end = dt.date.fromisoformat(c["start_date"]), dt.date.fromisoformat(c["end_date"])
    total_days = (end - start).days + 1
    upto = min(end, as_of)
    elapsed = max(0, (upto - start).days + 1)
    band = pace_band(band_rule, max(1, elapsed), total_days)
    spend, data_days = conn.execute(
        "SELECT COALESCE(SUM(spend), 0), COUNT(DISTINCT date) FROM channel_daily "
        "WHERE account = ? AND channel = ? AND date BETWEEN ? AND ?",
        (c["account"], c["channel"], c["start_date"], upto.isoformat()),
    ).fetchone()
    spend = round(spend, 2)
    expected = round(spread.expected(c["budget"], profile, start, end, start, upto), 2)
    out = {
        "campaign_id": c["id"], "name": c["name"], "channel": c["channel"], "status": c["status"],
        "owner": c["owner"], "utm_campaign": c["utm_campaign"], "start_date": c["start_date"], "end_date": c["end_date"],
        "budget": c["budget"], "spend": spend, "as_of": as_of.isoformat(),
        "days_total": total_days, "days_elapsed": elapsed, "days_with_data": data_days,
        "spend_pct_of_budget": round(spend / c["budget"] * 100, 1),
        "expected_to_date": expected, "remaining": round(c["budget"] - spend, 2),
        "pace_pct": None, "band_pct": None, "flag": None, "note": c.get("note", ""),
        "method": method, "method_note": method_note, "band_rule": band_rule,
    }
    if elapsed == 0:
        out["flag"] = "not started"
        return out
    out["pace_pct"] = round(spend / expected * 100, 1)
    out["band_pct"] = round(band, 1)
    out["flag"] = "over budget" if spend > c["budget"] else pace_flag(out["pace_pct"], out["band_pct"])
    if data_days < elapsed:
        out["flag"] += f"; data missing for {elapsed - data_days} of {elapsed} days"
    return out


def weekly_spend_vs_budget(conn: sqlite3.Connection, account: str, channel: str | None = None,
                           method: str = "straight_line") -> list[dict]:
    """One row per ISO week and channel that has spend or budget."""
    params: list = [account]
    ch_sql = ""
    if channel:
        ch_sql = " AND channel = ?"
        params.append(channel)
    spend_rows = conn.execute(
        f"SELECT date, channel, spend FROM channel_daily WHERE account = ?{ch_sql}", params).fetchall()
    campaigns = [dict(r) for r in conn.execute(
        f"SELECT * FROM campaigns WHERE account = ? AND status != 'cancelled'{ch_sql}", params)]

    cells: dict[tuple[str, str], dict] = {}

    def cell(monday: dt.date, ch: str) -> dict:
        key = (monday.isoformat(), ch)
        if key not in cells:
            cells[key] = {"week": iso_week(monday), "week_start": monday.isoformat(), "channel": ch,
                          "spend": 0.0, "budget": 0.0, "data_days": set(), "plan_days": 0}
        return cells[key]

    for r in spend_rows:
        c = cell(week_monday(r["date"]), r["channel"])
        c["spend"] += r["spend"]
        c["data_days"].add(r["date"])
    for camp in campaigns:
        start, end = dt.date.fromisoformat(camp["start_date"]), dt.date.fromisoformat(camp["end_date"])
        profile, _ = spread.campaign_profile(conn, camp, method)
        monday = week_monday(start)
        while monday <= end:
            sunday = monday + dt.timedelta(days=6)
            days = overlap_days(start, end, monday, sunday)
            c = cell(monday, camp["channel"])
            c["budget"] += spread.expected(camp["budget"], profile, start, end, monday, sunday)
            c["plan_days"] += days
            monday += dt.timedelta(days=7)

    out = []
    for key in sorted(cells):
        c = cells[key]
        c["spend"], c["budget"] = round(c["spend"], 2), round(c["budget"], 2)
        c["data_days"] = len(c["data_days"])
        c["variance"] = round(c["spend"] - c["budget"], 2)
        notes = []
        if c["data_days"] < 7:
            notes.append(f"data for {c['data_days']} of 7 days")
        if 0 < c["plan_days"] < 7:
            notes.append(f"campaign covers {c['plan_days']} of 7 days")
        if c["budget"]:
            c["spend_pct_of_budget"] = round(c["spend"] / c["budget"] * 100, 1)
        else:
            c["spend_pct_of_budget"] = None
            if c["spend"]:
                notes.append("no planned budget this week (unplanned spend)")
        c["partial"] = bool(c["data_days"] < 7 or 0 < c["plan_days"] < 7)
        c["notes"] = "; ".join(notes)
        out.append(c)
    return out


def channel_spend_vs_budget(conn: sqlite3.Connection, account: str, as_of: dt.date | None = None,
                            method: str = "straight_line", band_rule: str = "fixed") -> list[dict]:
    """Per channel, its live (active or paused) campaigns: budget, budget expected to date, spend
    inside campaign dates, pace and flag. Completed months are left out, because their spend equals
    their whole budget and would pull every channel's pace towards 100%.

    The band uses the channel's campaign days added up (elapsed and total), so with one live
    campaign per channel, which the plan rules enforce for overlapping dates, it is that campaign's band."""
    by_ch: dict[str, dict] = {}
    for camp in conn.execute("SELECT * FROM campaigns WHERE account = ? AND status IN ('active', 'paused') "
                             "ORDER BY channel", (account,)):
        p = campaign_pacing(conn, dict(camp), as_of, method)
        row = by_ch.setdefault(p["channel"], {"channel": p["channel"], "budget": 0.0, "expected_to_date": 0.0,
                                              "spend": 0.0, "campaigns": 0, "days_elapsed": 0, "days_total": 0})
        for k in ("budget", "expected_to_date", "spend", "days_elapsed", "days_total"):
            row[k] += p[k]
        row["campaigns"] += 1
    out = []
    for row in by_ch.values():
        for k in ("budget", "expected_to_date", "spend"):
            row[k] = round(row[k], 2)
        row["spend_pct_of_budget"] = round(row["spend"] / row["budget"] * 100, 1)
        row["pace_pct"] = row["band_pct"] = None
        row["flag"] = "not started"
        if row["expected_to_date"]:
            row["pace_pct"] = round(row["spend"] / row["expected_to_date"] * 100, 1)
            row["band_pct"] = round(pace_band(band_rule, row["days_elapsed"], row["days_total"]), 1)
            row["flag"] = ("over budget" if row["spend"] > row["budget"]
                           else pace_flag(row["pace_pct"], row["band_pct"]))
        out.append(row)
    return out
