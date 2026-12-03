"""Reshape tests. The first fixture is a hand-written (synthetic) wide row in the
Conjura column layout; the last test runs against the committed real sample."""
import csv
from pathlib import Path

from desk import conjura

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample" / "conjura_sample.csv"


def wide_row(**overrides):
    row = {
        "MMM_TIMESERIES_ID": "abcdef0123456789",
        "ORGANISATION_VERTICAL": "Apparel",
        "TERRITORY_NAME": "All Territories",
        "DATE_DAY": "2024-01-01",
        "CURRENCY_CODE": "USD",
        "FIRST_PURCHASES": "4",
        "ALL_PURCHASES": "10",
        "ALL_PURCHASES_ORIGINAL_PRICE": "1200.50",
        "ALL_PURCHASES_GROSS_DISCOUNT": "200.25",
        "GOOGLE_PMAX_SPEND": "100.004",
        "GOOGLE_PMAX_CLICKS": "50",
        "GOOGLE_PMAX_IMPRESSIONS": "10000",
        "META_FACEBOOK_SPEND": "40",
        "META_FACEBOOK_CLICKS": "",  # blank: platform reported no clicks
        "META_FACEBOOK_IMPRESSIONS": "8000",
        "DIRECT_CLICKS": "30",
        "ORGANIC_SEARCH_CLICKS": "20",
        "EMAIL_CLICKS": "",
    }
    row.update(overrides)
    return row


def test_channel_rows_only_for_channels_with_cells():
    rows = conjura.to_channel_rows([wide_row()])
    assert [r["channel"] for r in rows] == ["google_pmax", "meta_facebook"]
    pmax, fb = rows
    assert pmax == {
        "date": "2024-01-01", "account": "brand-abcdef01", "channel": "google_pmax",
        "spend": 100.0, "clicks": 50, "impressions": 10000, "currency": "USD",
    }
    assert fb["clicks"] == 0 and fb["impressions"] == 8000 and fb["spend"] == 40.0


def test_outcome_row_revenue_is_price_minus_discount():
    (out,) = conjura.to_outcome_rows([wide_row()])
    # 1200.50 - 200.25 = 1000.25
    assert out["revenue"] == 1000.25
    assert out["purchases"] == 10
    assert out["new_customer_purchases"] == 4
    # 30 direct + 20 organic + blank email = 50
    assert out["nonpaid_visits"] == 50
    assert "channel" not in out  # purchases are brand-wide in this dataset


def test_accounts_label_includes_currency():
    acc = conjura.accounts([wide_row(), wide_row(DATE_DAY="2024-01-02")])
    assert acc == {"brand-abcdef01": {"label": "brand-abcdef01 (Apparel, All Territories, USD)", "currency": "USD"}}


def test_real_sample_spend_is_preserved_by_reshape():
    wide = conjura.read_wide(SAMPLE)
    source = sum(
        float(r[f"{c.upper()}_SPEND"] or 0) for r in wide for c in conjura.PAID_CHANNELS
    )
    reshaped = sum(r["spend"] for r in conjura.to_channel_rows(wide))
    # each cell is rounded to cents, so allow half a cent per channel row
    assert abs(source - reshaped) < 0.005 * len(conjura.to_channel_rows(wide))
    assert len(conjura.to_outcome_rows(wide)) == len(wide) == 2597  # 812 + 847 + 938 days (fetch_data.py prints them)
    assert len(conjura.accounts(wide)) == 3
