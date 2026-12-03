"""Replaying completed campaigns to see how well pacing flags would have worked.

For each completed campaign, take the budget to be exactly what was spent in the end
(a plan whose total was right), and look at every day from day 7 on (the first days are too
few to judge): the expected share of the total to date under a spread method, and the actual
share spent to date.

* error (percentage points) = |expected share to date - actual share to date|
* false alarm = a day the pace flag would have said ahead or behind although the campaign
  ended exactly on budget. Every such flag is caused by the spread shape or the band, not by
  over- or under-spending.
* caught = in a replay of the same campaign that ended 20% over (or under) its budget, with the
  same day-to-day shape, a day the flag says ahead (or behind).

compare_methods: which spread method raises fewer false alarms, per channel. A method other
than the straight line is recommended only when it cuts false-alarm days by at least MIN_GAIN_PP
percentage points; a smaller gain is within noise, and the straight line is easier to explain.
A method that lacked history for a campaign falls back to the straight line for it and scores
the same; the fall-back count is reported so the comparison can be read with that in mind.
flag_rates: false alarms and caught over/underspends by band rule and how far into the
campaign the check is made.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from collections import defaultdict

from . import spread
from .pacing import BAND_RULES, pace_band, pace_flag

FIRST_JUDGED_DAY = 7
MIN_GAIN_PP = 5.0
MISS = 0.2  # replayed campaigns end 20% over or under budget


def campaign_days(conn: sqlite3.Connection, c: dict) -> list[tuple[dt.date, float]]:
    rows = dict(conn.execute(
        "SELECT date, spend FROM channel_daily WHERE account = ? AND channel = ? AND date BETWEEN ? AND ?",
        (c["account"], c["channel"], c["start_date"], c["end_date"])).fetchall())
    return [(d, rows.get(d.isoformat(), 0.0)) for d in
            spread.days(dt.date.fromisoformat(c["start_date"]), dt.date.fromisoformat(c["end_date"]))]


def judged_days(conn: sqlite3.Connection, c: dict, method: str) -> tuple[list[dict], bool] | None:
    """Each judged day of one campaign as {day, days_total, expected_share, actual_share}, plus
    whether the method fell back to the straight line. None when the campaign spent nothing."""
    daily = campaign_days(conn, c)
    total = sum(s for _, s in daily)
    if total <= 0:
        return None
    profile, note = spread.campaign_profile(conn, c, method)
    start, end = daily[0][0], daily[-1][0]
    out, cum = [], 0.0
    for i, (day, s) in enumerate(daily, start=1):
        cum += s
        if i >= FIRST_JUDGED_DAY:
            out.append({"day": i, "days_total": len(daily), "actual_share": cum / total,
                        "expected_share": spread.expected(1.0, profile, start, end, start, day)})
    return out, note is not None


def flag(d: dict, band_rule: str, spent_vs_budget: float = 1.0) -> str | None:
    """The pace flag on a judged day if the campaign spent `spent_vs_budget` x its budget in the end."""
    if d["expected_share"] <= 0:
        return None
    pace = d["actual_share"] * spent_vs_budget / d["expected_share"] * 100
    return pace_flag(pace, pace_band(band_rule, d["day"], d["days_total"]))


def completed_campaigns(conn: sqlite3.Connection, account: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT * FROM campaigns WHERE account = ? AND status = 'completed' ORDER BY channel, start_date",
        (account,))]


def compare_methods(conn: sqlite3.Connection, account: str) -> list[dict]:
    """One row per channel and method over the account's completed campaigns."""
    acc: dict[tuple[str, str], dict] = defaultdict(lambda: {"days": [], "campaigns": 0, "fallbacks": 0})
    for c in completed_campaigns(conn, account):
        for method in spread.METHODS:
            scored = judged_days(conn, c, method)
            if scored is None:
                continue
            a = acc[(c["channel"], method)]
            a["days"] += scored[0]
            a["campaigns"] += 1
            a["fallbacks"] += scored[1]
    out = []
    for (channel, method), a in sorted(acc.items(), key=lambda item: (item[0][0], spread.METHODS.index(item[0][1]))):
        n = len(a["days"])
        alarms = sum(flag(d, "fixed") not in (None, "on pace") for d in a["days"])
        out.append({
            "channel": channel, "method": method, "campaigns": a["campaigns"], "days_judged": n,
            "mean_error_pp": round(sum(abs(d["expected_share"] - d["actual_share"]) for d in a["days"]) / n * 100, 2)
            if n else None,
            "false_alarm_days": alarms,
            "false_alarm_pct": round(alarms / n * 100, 1) if n else None,
            "fell_back_to_straight_line": a["fallbacks"],
        })
    return out


def flag_rates(conn: sqlite3.Connection, account: str) -> list[dict]:
    """Per spread method, band rule and stretch of the campaign (days 7-13, 14-20, 21-27, 28 on),
    all channels together: share of days with a false alarm, and share of days a real 20%
    overspend or underspend would have been caught.

    Pace compares totals to date, so early in a campaign one uneven day moves it a lot; a fixed band
    therefore raises most of its false alarms in the first weeks. A wider early band raises fewer,
    at the price of catching a real miss later."""
    acc: dict[tuple[str, str, int], dict] = defaultdict(lambda: {"n": 0, "false": 0, "over": 0, "under": 0})
    for c in completed_campaigns(conn, account):
        for method in spread.METHODS:
            scored = judged_days(conn, c, method)
            for d in scored[0] if scored else []:
                for rule in BAND_RULES:
                    a = acc[(method, rule, min(3, (d["day"] - FIRST_JUDGED_DAY) // 7))]
                    a["n"] += 1
                    a["false"] += flag(d, rule) not in (None, "on pace")
                    a["over"] += flag(d, rule, 1 + MISS) == "ahead of plan"
                    a["under"] += flag(d, rule, 1 - MISS) == "behind plan"
    out = []
    def in_page_order(item):
        method, rule, k = item[0]
        return spread.METHODS.index(method), BAND_RULES.index(rule), k
    for (method, rule, k), a in sorted(acc.items(), key=in_page_order):
        first = FIRST_JUDGED_DAY + 7 * k
        out.append({"method": method, "band_rule": rule, "days": f"{first}-{first + 6}" if k < 3 else f"{first} on",
                    "days_judged": a["n"], "false_alarm_days": a["false"],
                    "false_alarm_pct": round(a["false"] / a["n"] * 100, 1),
                    "overspend_caught_pct": round(a["over"] / a["n"] * 100, 1),
                    "underspend_caught_pct": round(a["under"] / a["n"] * 100, 1)})
    return out


def recommend(rows: list[dict]) -> dict[str, str]:
    """Per channel: the method with the fewest false-alarm days (as % of days judged), if that is at
    least MIN_GAIN_PP below the straight line; otherwise the straight line."""
    by_ch: dict[str, dict[str, float]] = defaultdict(dict)
    for r in rows:
        by_ch[r["channel"]][r["method"]] = r["false_alarm_pct"] or 0
    out = {}
    for ch, pct in by_ch.items():
        best = min(pct, key=lambda m: (pct[m], m != "straight_line"))
        out[ch] = best if pct["straight_line"] - pct[best] >= MIN_GAIN_PP else "straight_line"
    return out
