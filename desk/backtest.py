"""Which budget spread method would have paced past campaigns better.

For each completed campaign, take the budget to be exactly what was spent in the end
(a plan whose total was right), and ask how each method's expected-to-date compared
with the real spend on every day from day 7 on (the first days are too few to judge).

* error (percentage points) = |expected share of the total to date - actual share to date|
* false alarm = a day the pace flag would have said ahead or behind (outside +-ON_PACE_BAND)
  although the campaign ended exactly on budget. Every such flag is caused by the
  spread shape, not by over- or under-spending.

The weekday method is recommended for a channel only when it cuts false-alarm days by
at least MIN_GAIN_PP percentage points; a smaller gain is within noise, and the straight
line is easier to explain to a budget owner.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from collections import defaultdict

from . import spread
from .pacing import ON_PACE_BAND

FIRST_JUDGED_DAY = 7
MIN_GAIN_PP = 5.0


def campaign_days(conn: sqlite3.Connection, c: dict) -> list[tuple[dt.date, float]]:
    rows = dict(conn.execute(
        "SELECT date, spend FROM channel_daily WHERE account = ? AND channel = ? AND date BETWEEN ? AND ?",
        (c["account"], c["channel"], c["start_date"], c["end_date"])).fetchall())
    return [(d, rows.get(d.isoformat(), 0.0)) for d in
            spread.days(dt.date.fromisoformat(c["start_date"]), dt.date.fromisoformat(c["end_date"]))]


def score_campaign(conn: sqlite3.Connection, c: dict, method: str) -> dict | None:
    """Per-day errors for one campaign, or None when it spent nothing."""
    daily = campaign_days(conn, c)
    total = sum(s for _, s in daily)
    if total <= 0:
        return None
    weights, note = spread.campaign_weights(conn, c, method)
    start, end = daily[0][0], daily[-1][0]
    errors, alarms, cum = [], 0, 0.0
    for i, (day, s) in enumerate(daily, start=1):
        cum += s
        if i < FIRST_JUDGED_DAY:
            continue
        exp_share = spread.expected(1.0, weights, start, end, start, day)
        act_share = cum / total
        errors.append(abs(exp_share - act_share) * 100)
        if exp_share > 0 and abs(act_share / exp_share * 100 - 100) > ON_PACE_BAND:
            alarms += 1
    return {"errors": errors, "alarms": alarms, "fallback": note is not None}


def compare_methods(conn: sqlite3.Connection, account: str) -> list[dict]:
    """One row per channel and method over the account's completed campaigns."""
    campaigns = [dict(r) for r in conn.execute(
        "SELECT * FROM campaigns WHERE account = ? AND status = 'completed' ORDER BY channel, start_date",
        (account,))]
    acc: dict[tuple[str, str], dict] = defaultdict(lambda: {"errors": [], "alarms": 0, "campaigns": 0,
                                                            "fallbacks": 0})
    for c in campaigns:
        for method in spread.METHODS:
            s = score_campaign(conn, c, method)
            if s is None:
                continue
            a = acc[(c["channel"], method)]
            a["errors"] += s["errors"]
            a["alarms"] += s["alarms"]
            a["campaigns"] += 1
            a["fallbacks"] += s["fallback"]
    out = []
    for (channel, method), a in sorted(acc.items()):
        n = len(a["errors"])
        out.append({
            "channel": channel, "method": method, "campaigns": a["campaigns"], "days_judged": n,
            "mean_error_pp": round(sum(a["errors"]) / n, 2) if n else None,
            "false_alarm_days": a["alarms"],
            "false_alarm_pct": round(a["alarms"] / n * 100, 1) if n else None,
            "fell_back_to_straight_line": a["fallbacks"] if method == "weekday" else 0,
        })
    return out


def recommend(rows: list[dict]) -> dict[str, str]:
    """Per channel: 'weekday' if it has at least MIN_GAIN_PP fewer false-alarm days (as % of days judged)."""
    by_ch: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in rows:
        by_ch[r["channel"]][r["method"]] = r
    out = {}
    for ch, m in by_ch.items():
        gain = (m["straight_line"]["false_alarm_pct"] or 0) - (m["weekday"]["false_alarm_pct"] or 0)
        if gain >= MIN_GAIN_PP:
            out[ch] = "weekday"
        else:
            out[ch] = "straight_line"
    return out
