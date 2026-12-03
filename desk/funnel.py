"""Funnel: impressions -> clicks -> visits -> purchases, only at the level the data supports.

* impressions -> paid clicks: per channel (platforms report both per channel);
* paid clicks + non-paid visits -> purchases: business-wide only, because purchases
  are not split by channel in the source. With a channel filter, the purchase stage
  is withheld with the reason instead of being guessed.
"""
from __future__ import annotations

import sqlite3

from . import analytics


def funnel(conn: sqlite3.Connection, account: str, week: str | None = None,
           channel: str | None = None) -> dict:
    rows = [r for r in analytics.channel_rows(conn, account, channel) if week is None or r["week"] == week]
    impressions = sum(r["impressions"] for r in rows)
    clicks = sum(r["clicks"] for r in rows)
    attributed = rows and all(r["conversions"] is not None for r in rows)
    stages = [
        {"stage": "Paid impressions", "value": impressions, "level": "channel"},
        {"stage": "Paid clicks", "value": clicks, "level": "channel"},
    ]
    if channel and attributed:
        stages.append({"stage": "Conversions (attributed)", "value": sum(r["conversions"] for r in rows),
                       "level": "channel"})
        withheld = None
    elif channel:
        withheld = ("purchases are recorded for the whole business, so they cannot be placed under "
                    f"{channel}; clear the channel filter to see the blended funnel")
    else:
        biz = [r for r in analytics.outcome_rows(conn, account) if week is None or r["week"] == week]
        nonpaid = sum(r["nonpaid_visits"] for r in biz)
        stages.append({"stage": "All visits (paid clicks + non-paid)", "value": clicks + nonpaid,
                       "level": "business"})
        stages.append({"stage": "Purchases", "value": sum(r["purchases"] for r in biz), "level": "business"})
        withheld = None if biz else "no business outcome rows loaded for this period"
    for prev, cur in zip(stages, stages[1:]):
        cur["rate_from_previous"] = cur["value"] / prev["value"] if prev["value"] else None
    stages[0]["rate_from_previous"] = None
    for s in stages:
        if s["stage"].startswith("All visits"):
            # visits include non-paid traffic, so they are not a share of paid clicks
            s["rate_from_previous"] = None
    return {"account": account, "week": week, "channel": channel, "stages": stages, "withheld": withheld}
