"""How a campaign budget is expected to be spent over its days.

Two methods:

* straight_line: every campaign day gets the same share of the budget.
  Right when the channel spends evenly through the week, or when there is no history.
* weekday: each day gets a weight from the channel's own recent history,
      weight(weekday) = share of the look-back spend that fell on that weekday x 7,
  so a weekday with average spend has weight 1.0. Right when the channel reliably
  spends more on some days (weekend-heavy social, weekday-heavy search), because the
  straight line would then call a normal Monday "ahead of plan".

Expected spend for a set of days = budget x (sum of their weights / sum of the
campaign's weights). With all weights 1 that is budget x days / campaign days.
"""
from __future__ import annotations

import datetime as dt
import sqlite3

METHODS = ("straight_line", "weekday")
LOOKBACK_DAYS = 56          # 8 weeks before the campaign starts
MIN_WEEKS_PER_WEEKDAY = 4   # each weekday needs this many days with data in the look-back
FLAT = [1.0] * 7


def weekday_weights(daily_spend: dict[dt.date, float]) -> tuple[list[float], str | None]:
    """Monday-first weights from {date: spend}. Returns (weights, reason) where reason
    says why the flat profile was used instead, or None when the history was enough."""
    totals, counts = [0.0] * 7, [0] * 7
    for day, spend in daily_spend.items():
        totals[day.weekday()] += spend
        counts[day.weekday()] += 1
    if min(counts) < MIN_WEEKS_PER_WEEKDAY:
        return FLAT, (f"fewer than {MIN_WEEKS_PER_WEEKDAY} weeks of history for every weekday; "
                      "straight line used")
    # average spend per weekday, so one missing Tuesday does not make Tuesdays look cheap
    avg = [t / c for t, c in zip(totals, counts)]
    if sum(avg) <= 0:
        return FLAT, "no spend in the look-back window; straight line used"
    return [a / sum(avg) * 7 for a in avg], None


def history_weights(conn: sqlite3.Connection, account: str, channel: str, start: dt.date,
                    lookback_days: int = LOOKBACK_DAYS) -> tuple[list[float], str | None]:
    """Weekday weights from the `lookback_days` before `start` (the campaign never sees its own spend)."""
    rows = conn.execute(
        "SELECT date, spend FROM channel_daily WHERE account = ? AND channel = ? AND date >= ? AND date < ?",
        (account, channel, (start - dt.timedelta(days=lookback_days)).isoformat(), start.isoformat()))
    return weekday_weights({dt.date.fromisoformat(d): s for d, s in rows})


def campaign_weights(conn: sqlite3.Connection, c: dict, method: str) -> tuple[list[float], str | None]:
    if method not in METHODS:
        raise ValueError(f"pacing method must be one of: {', '.join(METHODS)}")
    if method == "straight_line":
        return FLAT, None
    return history_weights(conn, c["account"], c["channel"], dt.date.fromisoformat(c["start_date"]))


def days(start: dt.date, end: dt.date):
    for i in range((end - start).days + 1):
        yield start + dt.timedelta(days=i)


def expected(budget: float, weights: list[float], start: dt.date, end: dt.date,
             upto_from: dt.date, upto_to: dt.date) -> float:
    """Budget expected for the days upto_from..upto_to that fall inside the campaign start..end."""
    total = sum(weights[d.weekday()] for d in days(start, end))
    if total <= 0:  # every campaign day falls on weekdays that never spent: fall back to days
        weights, total = FLAT, (end - start).days + 1
    lo, hi = max(start, upto_from), min(end, upto_to)
    part = sum(weights[d.weekday()] for d in days(lo, hi)) if lo <= hi else 0.0
    return budget * part / total
