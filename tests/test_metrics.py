"""Hand-checked metric tests on a tiny synthetic fixture (numbers chosen to be easy to verify)."""
import pytest

from desk import metrics as m

# Two days of one channel.
#   day 1: spend 100.00, impressions 10,000, clicks 200
#   day 2: spend  50.00, impressions  2,000, clicks  10
DAYS = [
    {"spend": 100.0, "impressions": 10_000, "clicks": 200},
    {"spend": 50.0, "impressions": 2_000, "clicks": 10},
]


def test_ctr_cpc_cpm_are_ratios_of_sums():
    t = m.sum_channel_rows(DAYS)
    # totals: spend 150, impressions 12,000, clicks 210
    assert (t.spend, t.impressions, t.clicks) == (150.0, 12_000, 210)
    # CTR = 210 / 12,000 = 0.0175 (1.75%)
    assert m.ctr(t).value == pytest.approx(0.0175)
    # CPC = 150 / 210 = 0.714285...
    assert m.cpc(t).value == pytest.approx(0.7142857, abs=1e-7)
    # CPM = 150 / 12,000 x 1000 = 12.50
    assert m.cpm(t).value == pytest.approx(12.5)


def test_naive_average_of_daily_ctr_differs():
    # day CTRs: 200/10,000 = 0.02 and 10/2,000 = 0.005 -> mean 0.0125, not 0.0175
    assert m.mean_of_daily_ratios(DAYS, "clicks", "impressions") == pytest.approx(0.0125)


def test_channel_conversion_metrics_when_attributed():
    rows = [
        {"spend": 100.0, "impressions": 10_000, "clicks": 200, "conversions": 8, "conversion_value": 480.0},
        {"spend": 50.0, "impressions": 2_000, "clicks": 10, "conversions": 2, "conversion_value": 120.0},
    ]
    t = m.sum_channel_rows(rows)
    # conversion rate = 10 / 210 = 0.047619
    assert m.conversion_rate(t).value == pytest.approx(10 / 210)
    # CPA = 150 / 10 = 15.00
    assert m.cpa(t).value == pytest.approx(15.0)
    # ROAS = 600 / 150 = 4.0
    assert m.roas(t).value == pytest.approx(4.0)


def test_brand_level_conversions_never_give_channel_cpa_or_roas():
    t = m.sum_channel_rows(DAYS)  # rows carry no conversions at all
    for fn in (m.conversion_rate, m.cpa, m.roas):
        r = fn(t)
        assert r.value is None
        assert "whole business" in r.reason


def test_partial_attribution_is_withheld_not_understated():
    rows = [dict(DAYS[0], conversions=8, conversion_value=480.0), DAYS[1]]
    r = m.cpa(m.sum_channel_rows(rows))
    assert r.value is None and "1 of 2 rows" in r.reason


@pytest.mark.parametrize("fn", [m.ctr, m.cpc, m.cpm])
def test_zero_denominators_give_a_reason_not_zero_or_inf(fn):
    r = fn(m.ChannelTotals(spend=10.0))
    assert r.value is None and r.reason.startswith("no ")


def test_zero_conversions_withheld_with_reason():
    t = m.sum_channel_rows([{"spend": 30.0, "impressions": 100, "clicks": 5, "conversions": 0, "conversion_value": 0.0}])
    assert m.cpa(t).value is None and "undefined" in m.cpa(t).reason
    assert m.conversion_rate(t).value == 0.0  # 0 conversions / 5 clicks is a real 0%
    assert m.roas(t).value == 0.0  # 0 value / 30 spend is a real 0


def test_blended_metrics():
    # paid: spend 150, clicks 210. business: 12 purchases (5 new), revenue 900, 90 non-paid visits
    b = m.sum_business_rows([
        {"purchases": 7, "new_customer_purchases": 3, "revenue": 500.0, "nonpaid_visits": 40},
        {"purchases": 5, "new_customer_purchases": 2, "revenue": 400.0, "nonpaid_visits": 50},
    ])
    out = m.blended_metrics(150.0, 210, b)
    # conversion rate = 12 / (210 + 90) = 0.04
    assert out["blended_conversion_rate"].value == pytest.approx(0.04)
    # cost per purchase = 150 / 12 = 12.50
    assert out["blended_cpa"].value == pytest.approx(12.5)
    # new-customer CAC = 150 / 5 = 30.00
    assert out["blended_cac"].value == pytest.approx(30.0)
    # blended ROAS = 900 / 150 = 6.0
    assert out["blended_roas"].value == pytest.approx(6.0)


def test_blended_without_outcome_rows_is_withheld():
    out = m.blended_metrics(150.0, 210, m.BusinessTotals())
    assert all(r.value is None and "no business outcome rows" in r.reason for r in out.values())


def test_pct_change():
    # 120 vs 100 -> +20%
    assert m.pct_change(120.0, 100.0).value == pytest.approx(20.0)
    assert m.pct_change(5.0, 0.0).value is None
    assert m.pct_change(None, 3.0).value is None


def test_every_metric_has_a_written_definition():
    for name in list(m.CHANNEL_METRICS) + ["blended_conversion_rate", "blended_cpa", "blended_cac", "blended_roas"]:
        label, formula, needs = m.DEFINITIONS[name]
        assert label and "/" in formula and needs
