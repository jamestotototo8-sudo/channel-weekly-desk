"""How a campaign budget is expected to be spent over its days.

A spread method gives each campaign day a weight; the budget expected for a set of days is
    budget x (sum of their weights / sum of the campaign's weights).
Four methods:

* straight_line: every day weighs 1, so budget to date = budget x days elapsed / campaign days.
  Right when the channel spends evenly, or when there is no history.
* weekday: each weekday's weight comes from the channel's own recent history,
      weight(weekday) = share of the look-back spend that fell on that weekday x 7,
  so a weekday with average spend has weight 1.0. Right when the channel reliably spends
  more on some days of the week (weekend-heavy social, weekday-heavy search).
* last_year: each day weighs what the channel spent on the same day 52 weeks (364 days)
  earlier, so Monday lines up with Monday. A campaign that contains Black Friday is shifted so
  that Black Friday lines up with last year's (53 weeks back in the years 364 days would miss it). It carries the within-month and seasonal shape
  (month-end pushes, the November ramp-up) that the other two cannot. Right when the channel
  ran a similar flight a year ago; it needs a full year of history and copies last year's
  one-off days along with its pattern.

* seasonal: last_year for a campaign with any day in the November-December peak, the straight
  line for every other campaign. Chosen because last year's shape cut false alarms in the
  2023 peak and raised them in other months; on the held-out 2022 peak it helped one brand of
  three (README, Results), so it is an option, not the default.

Each method falls back to the straight line, with the reason, when its history is missing.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from typing import Callable

Profile = Callable[[dt.date], float]  # weight of one campaign day

METHODS = ("straight_line", "weekday", "last_year", "seasonal")
PEAK_MONTHS = (11, 12)      # seasonal method: November and December
LOOKBACK_DAYS = 56          # weekday method: 8 weeks before the campaign starts
MIN_WEEKS_PER_WEEKDAY = 4   # each weekday needs this many days with data in the look-back
YEAR_AGO = dt.timedelta(days=364)  # 52 weeks: the same weekday a year earlier
FLAT = [1.0] * 7


def black_friday(year: int) -> dt.date:
    """The day after US Thanksgiving, which is the fourth Thursday of November."""
    first = dt.date(year, 11, 1)
    thanksgiving = first + dt.timedelta(days=(3 - first.weekday()) % 7 + 21)
    return thanksgiving + dt.timedelta(days=1)


def year_ago_shift(start: dt.date, end: dt.date) -> dt.timedelta:
    """How far back "the same days last year" are for a campaign start..end: 52 weeks, unless the
    campaign contains Black Friday and last year's fell a week later in the calendar, then 53.
    Black Friday moves 1-2 calendar days earlier each year and jumps back a week every five or six
    years (29 Nov 2024 against 24 Nov 2023), so 364 days usually, not always, lines it up."""
    for year in {start.year, end.year}:
        bf = black_friday(year)
        if start <= bf <= end:
            return bf - black_friday(year - 1)
    return YEAR_AGO


def flat(day: dt.date) -> float:
    return 1.0


def by_weekday(weights: list[float]) -> Profile:
    """Profile from seven Monday-first weights."""
    return lambda day: weights[day.weekday()]


def days(start: dt.date, end: dt.date):
    for i in range((end - start).days + 1):
        yield start + dt.timedelta(days=i)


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


def in_peak(start: dt.date, end: dt.date) -> bool:
    return any(d.month in PEAK_MONTHS for d in days(start, end))


def last_year_profile(daily_spend: dict[dt.date, float], start: dt.date,
                      end: dt.date) -> tuple[Profile, str | None]:
    """Profile for the campaign start..end from {date: spend} of the same channel a year earlier
    (year_ago_shift). Every one of those earlier days must have a row (a day with no row is
    unknown, not zero)."""
    shift = year_ago_shift(start, end)
    weeks = shift.days // 7
    earlier = [d - shift for d in days(start, end)]
    missing = sum(d not in daily_spend for d in earlier)
    if missing:
        return flat, (f"no data for {missing} of {len(earlier)} days {weeks} weeks earlier; "
                      "straight line used")
    if sum(daily_spend[d] for d in earlier) <= 0:
        return flat, f"no spend on the same days {weeks} weeks earlier; straight line used"
    return (lambda day: daily_spend[day - shift]), None


def _channel_spend(conn: sqlite3.Connection, account: str, channel: str,
                   first: dt.date, last: dt.date) -> dict[dt.date, float]:
    rows = conn.execute(
        "SELECT date, spend FROM channel_daily WHERE account = ? AND channel = ? AND date BETWEEN ? AND ?",
        (account, channel, first.isoformat(), last.isoformat()))
    return {dt.date.fromisoformat(d): s for d, s in rows}


def campaign_profile(conn: sqlite3.Connection, c: dict, method: str) -> tuple[Profile, str | None]:
    """The day weights for campaign `c` under `method`, and why the straight line was used instead
    (None when the method had the history it needs). Only spend before the campaign is read."""
    if method not in METHODS:
        raise ValueError(f"pacing method must be one of: {', '.join(METHODS)}")
    start, end = dt.date.fromisoformat(c["start_date"]), dt.date.fromisoformat(c["end_date"])
    if method == "weekday":
        history = _channel_spend(conn, c["account"], c["channel"],
                                 start - dt.timedelta(days=LOOKBACK_DAYS), start - dt.timedelta(days=1))
        weights, note = weekday_weights(history)
        return by_weekday(weights), note
    if method == "seasonal" and not in_peak(start, end):
        return flat, None
    if method in ("last_year", "seasonal"):
        shift = year_ago_shift(start, end)
        return last_year_profile(
            _channel_spend(conn, c["account"], c["channel"], start - shift, end - shift), start, end)
    return flat, None


def expected(budget: float, profile: Profile, start: dt.date, end: dt.date,
             upto_from: dt.date, upto_to: dt.date) -> float:
    """Budget expected for the days upto_from..upto_to that fall inside the campaign start..end."""
    total = sum(profile(d) for d in days(start, end))
    if total <= 0:  # every campaign day has zero weight: fall back to counting days
        profile, total = flat, (end - start).days + 1
    lo, hi = max(start, upto_from), min(end, upto_to)
    part = sum(profile(d) for d in days(lo, hi)) if lo <= hi else 0.0
    return budget * part / total
