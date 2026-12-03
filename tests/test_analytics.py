"""Analytics and funnel tests. The first fixture is synthetic and hand-checked; the last
tests run on the real sample."""
import pytest

from desk import analytics, funnel, importer

CH = b"""date,channel,spend,impressions,clicks,currency
2024-01-01,google_pmax,100.00,10000,200,USD
2024-01-02,google_pmax,50.00,2000,10,USD
2024-01-01,tiktok,30.00,6000,90,USD
2024-01-08,google_pmax,40.00,4000,40,USD
"""
OUT = b"""date,purchases,new_customer_purchases,revenue,nonpaid_visits,currency
2024-01-01,7,3,500.00,40,USD
2024-01-02,5,2,400.00,50,USD
"""


@pytest.fixture
def loaded(conn):
    importer.import_file(conn, "c.csv", CH, account="acme")
    importer.import_file(conn, "o.csv", OUT, "outcomes", account="acme")
    return conn


def test_channel_week_rows(loaded):
    rows = analytics.channel_week_table(loaded, "acme")
    assert [(r["week"], r["channel"]) for r in rows] == [
        ("2024-W01", "google_pmax"), ("2024-W01", "tiktok"), ("2024-W02", "google_pmax")]
    w1 = rows[0]
    # 2024-W01 pmax: spend 150, impr 12,000, clicks 210 -> CTR 1.75%, CPM 12.50
    assert (w1["spend"], w1["ctr"], w1["cpm"]) == (150.0, pytest.approx(0.0175), pytest.approx(12.5))
    assert w1["cpa"] is None and "whole business" in w1["cpa_reason"]


def test_blended_by_week(loaded):
    w1, w2 = analytics.blended_by_week(loaded, "acme")
    # W01: spend 150 + 30 = 180; clicks 210 + 90 = 300; purchases 12; revenue 900; non-paid 90
    assert (w1["spend"], w1["purchases"], w1["revenue"]) == (180.0, 12, 900.0)
    assert w1["blended_cpa"] == pytest.approx(15.0)        # 180 / 12
    assert w1["blended_roas"] == pytest.approx(5.0)        # 900 / 180
    assert w1["blended_conversion_rate"] == pytest.approx(12 / 390)  # 12 / (300 + 90)
    # W02 has spend but no outcome rows -> withheld, not 0
    assert w2["blended_cpa"] is None and "no business outcome rows" in w2["blended_cpa_reason"]


def test_withheld_share(loaded):
    share = analytics.withheld_share(analytics.channel_week_table(loaded, "acme"))
    assert share["ctr"]["withheld"] == 0
    assert share["cpa"] == {"withheld": 3, "cells": 3, "share_pct": 100.0,
                            "reasons": {analytics.m.BRAND_WIDE_REASON: 3}}


def test_ratio_gap(loaded):
    gaps = {(g["channel"], g["metric"]): g for g in analytics.ratio_gap(loaded, "acme")}
    g = gaps[("google_pmax", "ctr")]
    # sums: clicks 250 / impr 16,000 = 0.015625; daily CTRs 0.02, 0.005, 0.01 -> mean 0.011667
    assert g["ratio_of_sums"] == pytest.approx(0.015625)
    assert g["mean_of_daily_ratios"] == pytest.approx(0.035 / 3)
    assert g["gap_pct"] == pytest.approx(-25.33, abs=0.01)
    # blended CPA over days with outcomes: day1 spend 130 / 7, day2 50 / 5 -> sums 180 / 12 = 15
    b = gaps[("all paid (blended)", "blended_cpa")]
    assert b["ratio_of_sums"] == pytest.approx(15.0)
    assert b["mean_of_daily_ratios"] == pytest.approx((130 / 7 + 10) / 2)


def test_funnel_blended(loaded):
    f = funnel.funnel(loaded, "acme", week="2024-W01")
    assert [s["value"] for s in f["stages"]] == [18000, 300, 390, 12]
    assert f["stages"][1]["rate_from_previous"] == pytest.approx(300 / 18000)
    assert f["stages"][3]["rate_from_previous"] == pytest.approx(12 / 390)
    assert f["stages"][2]["rate_from_previous"] is None  # 390 visits are not a subset of 300 paid clicks
    assert f["withheld"] is None


def test_funnel_with_channel_filter_withholds_purchases(loaded):
    f = funnel.funnel(loaded, "acme", channel="tiktok")
    assert [s["stage"] for s in f["stages"]] == ["Paid impressions", "Paid clicks"]
    assert "whole business" in f["withheld"]


def test_real_sample_withholds_every_channel_cpa(demo):
    share = analytics.withheld_share(analytics.channel_week_table(demo, "brand-ac9965a4"))
    assert share["cpa"]["share_pct"] == 100.0 and share["roas"]["share_pct"] == 100.0
    blended = analytics.blended_total(demo, "brand-ac9965a4")
    assert blended["blended_roas"] is not None and blended["blended_roas"] > 0
