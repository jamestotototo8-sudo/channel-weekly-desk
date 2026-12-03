"""Channel x week metric tables built from the loaded rows, using desk.metrics for every ratio."""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Iterable

from . import metrics as m
from .pacing import iso_week

RATIO_METRICS = ["ctr", "cpc", "cpm", "conversion_rate", "cpa", "roas"]


def channel_rows(conn: sqlite3.Connection, account: str, channel: str | None = None) -> list[dict]:
    sql = "SELECT date, channel, spend, impressions, clicks, conversions, conversion_value " \
          "FROM channel_daily WHERE account = ?"
    params: list = [account]
    if channel:
        sql += " AND channel = ?"
        params.append(channel)
    rows = [dict(r) for r in conn.execute(sql + " ORDER BY date, channel", params)]
    for r in rows:
        r["week"] = iso_week(r["date"])
    return rows


def outcome_rows(conn: sqlite3.Connection, account: str) -> list[dict]:
    rows = [dict(r) for r in conn.execute(
        "SELECT date, purchases, new_customer_purchases, revenue, nonpaid_visits FROM outcomes_daily "
        "WHERE account = ? ORDER BY date", (account,))]
    for r in rows:
        r["week"] = iso_week(r["date"])
    return rows


def _week_filter(week: str | Iterable[str] | None):
    """None keeps every week; a week name keeps that week; a collection keeps those weeks."""
    if week is None:
        return lambda w: True
    weeks = {week} if isinstance(week, str) else set(week)
    return weeks.__contains__


def _metric_row(totals: m.ChannelTotals, **keys) -> dict:
    row = dict(keys, spend=totals.spend, impressions=totals.impressions, clicks=totals.clicks,
               data_days=totals.rows)
    for name, res in m.channel_metrics(totals).items():
        row[name] = res.value
        row[f"{name}_reason"] = res.reason
    return row


def channel_week_table(conn: sqlite3.Connection, account: str, channel: str | None = None,
                       week: str | None = None) -> list[dict]:
    """One row per ISO week and channel with spend, volumes and every channel metric."""
    groups: dict[tuple, list] = defaultdict(list)
    for r in channel_rows(conn, account, channel):
        if week is None or r["week"] == week:
            groups[(r["week"], r["channel"])].append(r)
    return [_metric_row(m.sum_channel_rows(rows), week=w, channel=ch)
            for (w, ch), rows in sorted(groups.items())]


def channel_table(conn: sqlite3.Connection, account: str, week: str | Iterable[str] | None = None) -> list[dict]:
    """One row per channel for the whole period, one week, or a set of weeks."""
    keep = _week_filter(week)
    groups: dict[str, list] = defaultdict(list)
    for r in channel_rows(conn, account):
        if keep(r["week"]):
            groups[r["channel"]].append(r)
    return [_metric_row(m.sum_channel_rows(rows), channel=ch) for ch, rows in sorted(groups.items())]


def blended_by_week(conn: sqlite3.Connection, account: str) -> list[dict]:
    """All paid spend against business-wide outcomes, per ISO week."""
    paid: dict[str, list] = defaultdict(list)
    for r in channel_rows(conn, account):
        paid[r["week"]].append(r)
    biz: dict[str, list] = defaultdict(list)
    for r in outcome_rows(conn, account):
        biz[r["week"]].append(r)
    out = []
    for w in sorted(set(paid) | set(biz)):
        t = m.sum_channel_rows(paid.get(w, []))
        b = m.sum_business_rows(biz.get(w, []))
        row = {"week": w, "spend": t.spend, "impressions": t.impressions, "clicks": t.clicks,
               "purchases": b.purchases, "new_customer_purchases": b.new_customer_purchases,
               "revenue": b.revenue, "nonpaid_visits": b.nonpaid_visits, "outcome_days": b.rows}
        for name, res in m.blended_metrics(t.spend, t.clicks, b).items():
            row[name] = res.value
            row[f"{name}_reason"] = res.reason
        out.append(row)
    return out


def blended_total(conn: sqlite3.Connection, account: str, week: str | Iterable[str] | None = None) -> dict:
    keep = _week_filter(week)
    paid = [r for r in channel_rows(conn, account) if keep(r["week"])]
    biz = [r for r in outcome_rows(conn, account) if keep(r["week"])]
    t, b = m.sum_channel_rows(paid), m.sum_business_rows(biz)
    out = {"spend": t.spend, "clicks": t.clicks, "impressions": t.impressions, "purchases": b.purchases,
           "revenue": b.revenue, "nonpaid_visits": b.nonpaid_visits}
    for name, res in m.blended_metrics(t.spend, t.clicks, b).items():
        out[name] = res.value
        out[f"{name}_reason"] = res.reason
    return out


def withheld_share(rows: list[dict]) -> dict[str, dict]:
    """Per metric: how many cells are withheld, out of how many, and why."""
    out = {}
    for name in RATIO_METRICS:
        reasons: dict[str, int] = defaultdict(int)
        for r in rows:
            if r[name] is None:
                reasons[r[f"{name}_reason"]] += 1
        n = sum(reasons.values())
        out[name] = {"withheld": n, "cells": len(rows),
                     "share_pct": round(n / len(rows) * 100, 1) if rows else None,
                     "reasons": dict(reasons)}
    return out


GAP_METRICS = {  # metric -> (numerator field, denominator field, scale)
    "ctr": ("clicks", "impressions", 1.0),
    "cpc": ("spend", "clicks", 1.0),
    "cpm": ("spend", "impressions", 1000.0),
}


def ratio_gap(conn: sqlite3.Connection, account: str) -> list[dict]:
    """Ratio of sums vs the mean of daily ratios, per channel and metric, over the whole period.

    gap_pct = (naive - correct) / correct x 100. Blended CPA and ROAS are compared the same way
    using all paid spend per day against that day's purchases and revenue.
    """
    out = []
    by_ch: dict[str, list] = defaultdict(list)
    for r in channel_rows(conn, account):
        by_ch[r["channel"]].append(r)
    for ch, rows in sorted(by_ch.items()):
        t = m.sum_channel_rows(rows)
        for name, (num, den, scale) in GAP_METRICS.items():
            correct = m.CHANNEL_METRICS[name](t).value
            naive = m.mean_of_daily_ratios(rows, num, den, scale)
            out.append(_gap_row(ch, name, correct, naive))
    daily_spend: dict[str, float] = defaultdict(float)
    for r in channel_rows(conn, account):
        daily_spend[r["date"]] += r["spend"]
    days = [dict(o, spend=daily_spend[o["date"]]) for o in outcome_rows(conn, account) if o["date"] in daily_spend]
    if days:
        b = m.sum_business_rows(days)
        spend = sum(d["spend"] for d in days)
        out.append(_gap_row("all paid (blended)", "blended_cpa", m.blended_cpa(spend, b).value,
                            m.mean_of_daily_ratios(days, "spend", "purchases")))
        out.append(_gap_row("all paid (blended)", "blended_roas", m.blended_roas(spend, b).value,
                            m.mean_of_daily_ratios(days, "revenue", "spend")))
    return out


def _gap_row(channel: str, metric: str, correct, naive) -> dict:
    gap = None
    if correct and naive is not None:
        gap = round((naive - correct) / correct * 100, 2)
    return {"channel": channel, "metric": metric, "ratio_of_sums": correct, "mean_of_daily_ratios": naive,
            "gap_pct": gap}
