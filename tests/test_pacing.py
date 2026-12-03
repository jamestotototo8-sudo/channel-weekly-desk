"""Pacing tests on a synthetic, hand-checked fixture.

Campaign: tiktok, 2024-03-01 (a Friday) to 2024-03-31, budget 3,100 -> 100.00 per day.
Spend:    120.00 per day from 2024-03-01 to 2024-03-10 (10 days).
"""
import datetime as dt

import pytest

from desk import importer, pacing, plan


@pytest.fixture
def march(conn):
    lines = ["date,channel,spend,impressions,clicks,currency"]
    for day in range(1, 11):
        lines.append(f"2024-03-{day:02d},tiktok,120.00,1000,10,USD")
    importer.import_file(conn, "m.csv", "\n".join(lines).encode(), account="acme")
    cid = plan.create_campaign(conn, account="acme", name="March TikTok", channel="tiktok", budget=3100,
                               start_date="2024-03-01", end_date="2024-03-31", owner="A", status="active")
    return conn, plan.get_campaign(conn, cid)


@pytest.mark.parametrize("day,week", [
    ("2023-12-31", "2023-W52"),  # Sunday closes 2023's last ISO week
    ("2024-01-01", "2024-W01"),
    ("2024-12-30", "2025-W01"),  # Monday of a week that belongs to the next ISO year
    ("2021-01-03", "2020-W53"),  # 2020 has 53 ISO weeks
])
def test_iso_week_across_year_ends(day, week):
    assert pacing.iso_week(day) == week


def test_campaign_pacing_to_last_data_day(march):
    conn, c = march
    p = pacing.campaign_pacing(conn, c)
    assert p["as_of"] == "2024-03-10"
    # 10 days x 120 = 1,200 spent; 10 of 31 days elapsed -> expected 3,100 x 10/31 = 1,000
    assert (p["spend"], p["days_elapsed"], p["expected_to_date"]) == (1200.0, 10, 1000.0)
    # pace = 1,200 / 1,000 = 120% -> more than 10 points ahead
    assert p["pace_pct"] == 120.0 and p["flag"] == "ahead of plan"
    # 1,200 / 3,100 = 38.7% of budget used; 1,900 left
    assert (p["spend_pct_of_budget"], p["remaining"]) == (38.7, 1900.0)


def test_pacing_before_start_and_missing_days(march):
    conn, c = march
    early = pacing.campaign_pacing(conn, c, as_of=dt.date(2024, 2, 20))
    assert early["flag"] == "not started" and early["pace_pct"] is None
    late = pacing.campaign_pacing(conn, c, as_of=dt.date(2024, 3, 12))
    # 12 days elapsed, data for 10; expected 3,100 x 12/31 = 1,200 -> exactly on pace
    assert late["pace_pct"] == 100.0
    assert late["flag"] == "on pace; data missing for 2 of 12 days"


def test_weekly_budget_is_prorated_and_partial_weeks_marked(march):
    conn, _ = march
    weeks = {w["week"]: w for w in pacing.weekly_spend_vs_budget(conn, "acme")}
    # 2024-W09 = Mon 26 Feb .. Sun 3 Mar: campaign covers Fri-Sun = 3 days
    w9 = weeks["2024-W09"]
    assert (w9["budget"], w9["spend"], w9["plan_days"], w9["data_days"]) == (300.0, 360.0, 3, 3)
    assert w9["partial"] and "campaign covers 3 of 7 days" in w9["notes"]
    # 2024-W10 = 4..10 Mar: full week of plan and data: budget 700, spend 840, 120%
    w10 = weeks["2024-W10"]
    assert (w10["budget"], w10["spend"], w10["spend_pct_of_budget"], w10["partial"]) == (700.0, 840.0, 120.0, False)
    # 2024-W13 = 25..31 Mar: budget but no data yet
    assert weeks["2024-W13"]["spend"] == 0 and weeks["2024-W13"]["notes"] == "data for 0 of 7 days"
    # weekly budgets add back to the campaign budget: 300 + 700 x 4 = 3,100
    assert sum(w["budget"] for w in weeks.values()) == pytest.approx(3100.0)


def test_unplanned_spend_is_flagged(conn):
    importer.import_file(conn, "x.csv", b"date,channel,spend,impressions,clicks,currency\n"
                                        b"2024-05-06,google_display,10,100,1,USD\n", account="acme")
    (w,) = pacing.weekly_spend_vs_budget(conn, "acme")
    assert w["spend_pct_of_budget"] is None and "unplanned spend" in w["notes"]


def test_channel_rollup(march):
    conn, _ = march
    # a completed February campaign on the same channel is left out: only the live March one counts
    plan.create_campaign(conn, account="acme", name="Feb TikTok", channel="tiktok", budget=2900,
                         start_date="2024-02-01", end_date="2024-02-29", owner="A", status="completed")
    (row,) = pacing.channel_spend_vs_budget(conn, "acme")
    assert (row["budget"], row["spend"], row["pace_pct"], row["campaigns"]) == (3100.0, 1200.0, 120.0, 1)
    assert (row["band_pct"], row["flag"]) == (10.0, "ahead of plan")
    # tapered band on day 10 of 31: 10 x sqrt(31 / 10) = 17.6; 120 > 117.6, still ahead
    (row,) = pacing.channel_spend_vs_budget(conn, "acme", band_rule="tapered")
    assert (row["band_pct"], row["flag"]) == (17.6, "ahead of plan")
    # on day 5 the same 120% is inside the tapered band, 10 x sqrt(31 / 5) = 24.9
    (row,) = pacing.channel_spend_vs_budget(conn, "acme", as_of=dt.date(2024, 3, 5), band_rule="tapered")
    assert (row["pace_pct"], row["band_pct"], row["flag"]) == (120.0, 24.9, "on pace")
