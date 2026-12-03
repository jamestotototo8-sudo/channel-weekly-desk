"""Reshape the Conjura MMM file (figshare 25314841) into the two row types the desk loads.

The source has one row per brand time series per day, with one column per paid
channel and metric (GOOGLE_PMAX_SPEND, META_FACEBOOK_CLICKS, ...). Ad platforms
export long rows instead (one row per day and channel), so this module turns the
wide row into:

* channel rows: date, account, channel, spend, clicks, impressions, currency
* outcome rows: date, account, purchases, new_customer_purchases, revenue,
  nonpaid_visits, currency

Purchases and revenue in this dataset are recorded for the whole brand, not per
channel. That is why outcome rows carry no channel, and why the metrics module
withholds channel CPA and ROAS for this data.
"""
from __future__ import annotations

import csv
from pathlib import Path

PAID_CHANNELS = [
    "google_paid_search",
    "google_shopping",
    "google_pmax",
    "google_display",
    "google_video",
    "meta_facebook",
    "meta_instagram",
    "meta_other",
    "tiktok",
]

# Traffic the dataset records without spend (direct, organic, email ...).
NONPAID_SOURCES = [
    "direct",
    "branded_search",
    "organic_search",
    "email",
    "referral",
    "all_other",
]


def _num(value: str) -> float:
    """Blank cells in the source mean 'not used that day'; treat them as 0."""
    value = (value or "").strip()
    return float(value) if value else 0.0


def account_key(row: dict) -> str:
    """Short, stable account name built from the anonymised time-series id."""
    return "brand-" + row["MMM_TIMESERIES_ID"][:8]


def account_label(row: dict) -> str:
    vertical = row.get("ORGANISATION_VERTICAL") or "unlabelled vertical"
    return f"{account_key(row)} ({vertical}, {row['TERRITORY_NAME']}, {row['CURRENCY_CODE']})"


def read_wide(path: str | Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def to_channel_rows(wide_rows: list[dict]) -> list[dict]:
    """One row per day and paid channel that has any spend, click or impression cell."""
    out = []
    for row in wide_rows:
        for channel in PAID_CHANNELS:
            prefix = channel.upper()
            cells = [row.get(f"{prefix}_{m}", "") for m in ("SPEND", "CLICKS", "IMPRESSIONS")]
            if not any((c or "").strip() for c in cells):
                continue
            out.append(
                {
                    "date": row["DATE_DAY"],
                    "account": account_key(row),
                    "channel": channel,
                    "spend": round(_num(cells[0]), 2),
                    "clicks": int(_num(cells[1])),
                    "impressions": int(_num(cells[2])),
                    "currency": row["CURRENCY_CODE"],
                }
            )
    return out


def to_outcome_rows(wide_rows: list[dict]) -> list[dict]:
    """One row per day with brand-wide purchases, revenue and non-paid visits.

    Revenue is the merchandise value after discount:
    ALL_PURCHASES_ORIGINAL_PRICE - ALL_PURCHASES_GROSS_DISCOUNT.
    """
    out = []
    for row in wide_rows:
        revenue = _num(row["ALL_PURCHASES_ORIGINAL_PRICE"]) - _num(row["ALL_PURCHASES_GROSS_DISCOUNT"])
        nonpaid = sum(_num(row.get(f"{s.upper()}_CLICKS", "")) for s in NONPAID_SOURCES)
        out.append(
            {
                "date": row["DATE_DAY"],
                "account": account_key(row),
                "purchases": int(_num(row["ALL_PURCHASES"])),
                "new_customer_purchases": int(_num(row["FIRST_PURCHASES"])),
                "revenue": round(revenue, 2),
                "nonpaid_visits": int(nonpaid),
                "currency": row["CURRENCY_CODE"],
            }
        )
    return out


def accounts(wide_rows: list[dict]) -> dict[str, dict]:
    """account key -> {label, currency} for every time series in the file."""
    out: dict[str, dict] = {}
    for row in wide_rows:
        out.setdefault(account_key(row), {"label": account_label(row), "currency": row["CURRENCY_CODE"]})
    return out


def write_rows(path: str | Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError("nothing to write")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
