"""Campaign plan: channel, budget, dates, owner, status, with the rules a plan sheet should enforce.

Rules
* one plan line per account and channel at a time: two live campaigns on the same
  channel with overlapping dates are refused, because the data has spend per channel,
  not per campaign, and the spend would be counted against both budgets;
* a campaign's UTM campaign value is a lowercase slug and unique per account;
* status changes follow TRANSITIONS; 'completed' and 'cancelled' are final;
* what can be edited depends on status (EDITABLE): before launch everything but the
  account; once live, only the budget, end date, owner, name and note, because links
  carrying the UTM value are already out and the start has already happened. A live
  campaign's budget cannot be cut below what it has already spent, and its end date
  cannot move before the last day it spent. Every edit is logged with who, when and why.
"""
from __future__ import annotations

import datetime as dt
import re
import sqlite3

from .conjura import PAID_CHANNELS

STATUSES = ["draft", "planned", "active", "paused", "completed", "cancelled"]
TRANSITIONS = {
    "draft": {"planned", "cancelled"},
    "planned": {"active", "draft", "cancelled"},
    "active": {"paused", "completed"},
    "paused": {"active", "completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}
SLUG = re.compile(r"^[a-z0-9]+(?:[_-][a-z0-9]+)*$")
ILLUSTRATIVE = "illustrative budget: 28-day average daily spend before the start x campaign days"


PRE_LAUNCH = {"name", "channel", "budget", "start_date", "end_date", "owner", "utm_campaign", "note"}
LIVE = {"name", "budget", "end_date", "owner", "note"}
EDITABLE = {"draft": PRE_LAUNCH, "planned": PRE_LAUNCH, "active": LIVE, "paused": LIVE,
            "completed": set(), "cancelled": set()}


class PlanError(ValueError):
    pass


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _date(value, label: str) -> dt.date:
    try:
        return value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value))
    except ValueError:
        raise PlanError(f"{label} must be a date as YYYY-MM-DD, got '{value}'") from None


def validate(conn: sqlite3.Connection, c: dict, campaign_id: int | None = None) -> dict:
    """Return a cleaned copy of campaign fields or raise PlanError with every problem found."""
    errors = []
    out = dict(c)
    if not str(c.get("name", "")).strip():
        errors.append("name is required")
    if not conn.execute("SELECT 1 FROM accounts WHERE key = ?", (c.get("account"),)).fetchone():
        errors.append(f"unknown account '{c.get('account')}'")
    if c.get("channel") not in PAID_CHANNELS:
        errors.append(f"channel must be one of: {', '.join(PAID_CHANNELS)}")
    try:
        out["budget"] = round(float(c.get("budget")), 2)
        if out["budget"] <= 0:
            errors.append("budget must be more than 0")
    except (TypeError, ValueError):
        errors.append("budget must be a number")
    try:
        start, end = _date(c.get("start_date"), "start_date"), _date(c.get("end_date"), "end_date")
        if end < start:
            errors.append("end_date is before start_date")
        out["start_date"], out["end_date"] = start.isoformat(), end.isoformat()
    except PlanError as exc:
        errors.append(str(exc))
    if not str(c.get("owner", "")).strip():
        errors.append("owner is required")
    out["status"] = c.get("status") or "draft"
    if out["status"] not in STATUSES:
        errors.append(f"status must be one of: {', '.join(STATUSES)}")
    out["utm_campaign"] = c.get("utm_campaign") or slugify(str(c.get("name", "")))
    if not SLUG.match(out["utm_campaign"]):
        errors.append("utm_campaign must be lowercase letters, digits, '_' or '-'")
    out.setdefault("note", "")
    if errors:
        raise PlanError("; ".join(errors))

    clash = conn.execute(
        "SELECT name, start_date, end_date FROM campaigns WHERE account = ? AND channel = ? "
        "AND status != 'cancelled' AND start_date <= ? AND end_date >= ? AND id IS NOT ?",
        (out["account"], out["channel"], out["end_date"], out["start_date"], campaign_id),
    ).fetchone()
    if clash:
        raise PlanError(
            f"overlaps '{clash['name']}' ({clash['start_date']} to {clash['end_date']}) on the same channel; "
            "spend is reported per channel, so it would count against both budgets"
        )
    taken = conn.execute(
        "SELECT name FROM campaigns WHERE account = ? AND utm_campaign = ? AND id IS NOT ?",
        (out["account"], out["utm_campaign"], campaign_id),
    ).fetchone()
    if taken:
        raise PlanError(f"utm_campaign '{out['utm_campaign']}' is already used by '{taken['name']}'")
    return out


FIELDS = ["account", "name", "channel", "budget", "start_date", "end_date", "owner", "status",
          "utm_campaign", "note"]


def create_campaign(conn: sqlite3.Connection, **fields) -> int:
    c = validate(conn, fields)
    with conn:
        cur = conn.execute(
            f"INSERT INTO campaigns({', '.join(FIELDS)}) VALUES ({', '.join('?' * len(FIELDS))})",
            tuple(c[f] for f in FIELDS),
        )
    return cur.lastrowid


def get_campaign(conn: sqlite3.Connection, campaign_id: int) -> dict:
    row = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if row is None:
        raise PlanError(f"no campaign with id {campaign_id}")
    return dict(row)


def list_campaigns(conn: sqlite3.Connection, account: str | None = None) -> list[dict]:
    sql = "SELECT * FROM campaigns" + (" WHERE account = ?" if account else "") + \
          " ORDER BY account, start_date, channel"
    return [dict(r) for r in conn.execute(sql, (account,) if account else ())]


def _log(conn: sqlite3.Connection, campaign_id: int, by: str, field: str, old, new, reason: str) -> None:
    conn.execute(
        "INSERT INTO campaign_changes(campaign_id, changed_at, changed_by, field, old_value, new_value, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (campaign_id, dt.datetime.now().isoformat(timespec="seconds"), by, field, str(old), str(new), reason))


def _spent_so_far(conn: sqlite3.Connection, c: dict) -> tuple[float, str | None]:
    return tuple(conn.execute(
        "SELECT COALESCE(SUM(spend), 0), MAX(CASE WHEN spend > 0 THEN date END) FROM channel_daily "
        "WHERE account = ? AND channel = ? AND date BETWEEN ? AND ?",
        (c["account"], c["channel"], c["start_date"], c["end_date"])).fetchone())


def update_campaign(conn: sqlite3.Connection, campaign_id: int, changes: dict, changed_by: str,
                    reason: str = "") -> dict:
    """Apply `changes` (field -> new value) if the status allows them; log each changed field."""
    c = get_campaign(conn, campaign_id)
    if not str(changed_by).strip():
        raise PlanError("changed_by is required: say who made the change")
    allowed = EDITABLE[c["status"]]
    refused = sorted(set(changes) - allowed)
    if refused:
        can = ", ".join(sorted(allowed)) or "nothing (final status)"
        raise PlanError(f"a {c['status']} campaign cannot change {', '.join(refused)}; it can change: {can}")
    new = validate(conn, {**c, **changes}, campaign_id)
    if c["status"] in ("active", "paused"):
        spent, last_day = _spent_so_far(conn, c)
        if new["budget"] < round(spent, 2):
            raise PlanError(f"budget {new['budget']:,.2f} is below the {spent:,.2f} already spent")
        if last_day and new["end_date"] < last_day:
            raise PlanError(f"end_date {new['end_date']} is before {last_day}, the last day with spend")
    diff = {f: new[f] for f in changes if new[f] != c[f]}
    with conn:
        for f, v in diff.items():
            _log(conn, campaign_id, changed_by, f, c[f], v, reason)
        if diff:
            conn.execute(f"UPDATE campaigns SET {', '.join(f'{f} = ?' for f in diff)} WHERE id = ?",
                         (*diff.values(), campaign_id))
    return get_campaign(conn, campaign_id)


def change_log(conn: sqlite3.Connection, campaign_id: int) -> list[dict]:
    get_campaign(conn, campaign_id)
    return [dict(r) for r in conn.execute(
        "SELECT changed_at, changed_by, field, old_value, new_value, reason FROM campaign_changes "
        "WHERE campaign_id = ? ORDER BY id", (campaign_id,))]


def change_status(conn: sqlite3.Connection, campaign_id: int, new_status: str, changed_by: str = "",
                  reason: str = "") -> dict:
    c = get_campaign(conn, campaign_id)
    if new_status not in STATUSES:
        raise PlanError(f"status must be one of: {', '.join(STATUSES)}")
    if new_status not in TRANSITIONS[c["status"]]:
        allowed = ", ".join(sorted(TRANSITIONS[c["status"]])) or "none (final status)"
        raise PlanError(f"cannot move from {c['status']} to {new_status}; allowed: {allowed}")
    with conn:
        conn.execute("UPDATE campaigns SET status = ? WHERE id = ?", (new_status, campaign_id))
        _log(conn, campaign_id, changed_by or "unknown", "status", c["status"], new_status, reason)
    c["status"] = new_status
    return c


# ---------------------------------------------------------------- illustrative demo plan

OWNERS = {"google": "Analyst A", "meta": "Analyst B", "tiktok": "Analyst B"}


def _month_starts(first: dt.date, last: dt.date):
    d = dt.date(first.year, first.month, 1)
    if d < first:
        d = dt.date(d.year + d.month // 12, d.month % 12 + 1, 1)
    while d <= last:
        nxt = dt.date(d.year + d.month // 12, d.month % 12 + 1, 1)
        yield d, nxt - dt.timedelta(days=1)
        d = nxt


def _round_budget(x: float) -> float:
    step = 100 if x >= 1000 else 10
    return max(step, round(x / step) * step)


def build_demo_plan(conn: sqlite3.Connection, account: str, lookback_days: int = 28) -> list[int]:
    """Create one calendar-month campaign per channel, with an illustrative budget.

    budget = (spend in the `lookback_days` before the month starts / lookback_days)
             x days in the month, rounded to the nearest 100 (10 below 1,000).
    Months start once a full look-back window of data exists. Status is set from
    the last date with data: past months completed, the current month active.
    """
    first, last = conn.execute(
        "SELECT MIN(date), MAX(date) FROM channel_daily WHERE account = ?", (account,)).fetchone()
    if first is None:
        return []
    first, last = dt.date.fromisoformat(first), dt.date.fromisoformat(last)
    channels = [r[0] for r in conn.execute(
        "SELECT channel FROM channel_daily WHERE account = ? GROUP BY channel HAVING SUM(spend) > 0 "
        "ORDER BY channel", (account,))]
    ids = []
    for start, end in _month_starts(first + dt.timedelta(days=lookback_days), last):
        for ch in channels:
            lb_from = (start - dt.timedelta(days=lookback_days)).isoformat()
            spent = conn.execute(
                "SELECT COALESCE(SUM(spend), 0) FROM channel_daily WHERE account = ? AND channel = ? "
                "AND date >= ? AND date < ?", (account, ch, lb_from, start.isoformat())).fetchone()[0]
            daily = spent / lookback_days
            if daily < 1:  # channel effectively off; no line in the plan
                continue
            days = (end - start).days + 1
            status = "completed" if end <= last else "active"
            ids.append(create_campaign(
                conn, account=account, channel=ch,
                name=f"{ch.replace('_', ' ').title()} {start:%b %Y}",
                utm_campaign=f"{ch}_{start:%Y_%m}",
                budget=_round_budget(daily * days), start_date=start, end_date=end,
                owner=OWNERS[ch.split("_")[0]], status=status, note=ILLUSTRATIVE,
            ))
    return ids
