"""Metric definitions, computed as ratios of sums, each with its data requirement.

Rule 1: a ratio over a period or a group is sum(numerator) / sum(denominator).
        Averaging daily ratios gives a quiet day the same weight as a busy one.
Rule 2: a metric that needs data the source does not have returns no value and a
        reason. It never returns 0 or infinity in place of "unknown".
Rule 3: channel conversion rate, CPA and ROAS need conversions attributed to that
        channel. When a source only records purchases for the whole business, only
        the blended versions (all paid spend vs all purchases) can be shown.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

BRAND_WIDE_REASON = (
    "conversions are only recorded for the whole business, not per channel; "
    "see the blended figures"
)

DEFINITIONS = {
    "ctr": ("Click-through rate", "clicks / impressions", "impressions > 0"),
    "cpc": ("Cost per click", "spend / clicks", "clicks > 0"),
    "cpm": ("Cost per thousand impressions", "spend / impressions x 1000", "impressions > 0"),
    "conversion_rate": (
        "Conversion rate", "channel conversions / clicks",
        "conversions attributed to the channel, clicks > 0",
    ),
    "cpa": ("Cost per acquisition", "spend / channel conversions",
            "conversions attributed to the channel, conversions > 0"),
    "roas": ("Return on ad spend", "channel conversion value / spend",
             "conversion value attributed to the channel, spend > 0"),
    "blended_conversion_rate": (
        "Blended conversion rate", "all purchases / all visits (paid clicks + non-paid visits)",
        "business-wide purchases and visits, visits > 0",
    ),
    "blended_cpa": ("Blended cost per purchase", "all paid spend / all purchases",
                    "business-wide purchases > 0"),
    "blended_cac": ("Blended new-customer acquisition cost", "all paid spend / new-customer purchases",
                    "business-wide new-customer purchases > 0"),
    "blended_roas": ("Blended ROAS (marketing efficiency ratio)", "all revenue / all paid spend",
                     "business-wide revenue, spend > 0"),
}


@dataclass(frozen=True)
class MetricResult:
    name: str
    value: float | None
    reason: str | None = None

    @property
    def computable(self) -> bool:
        return self.value is not None

    def as_dict(self) -> dict:
        return {"metric": self.name, "value": self.value, "reason": self.reason}


@dataclass
class ChannelTotals:
    """Sums for one channel over some period. conversions=None means 'not recorded'."""

    spend: float = 0.0
    impressions: int = 0
    clicks: int = 0
    conversions: float | None = None
    conversion_value: float | None = None
    rows: int = 0
    attribution_reason: str | None = BRAND_WIDE_REASON


@dataclass
class BusinessTotals:
    """Business-wide outcomes for the same period as the spend they are set against."""

    purchases: int = 0
    new_customer_purchases: int = 0
    revenue: float = 0.0
    nonpaid_visits: int = 0
    rows: int = 0


def sum_channel_rows(rows: Iterable[dict]) -> ChannelTotals:
    """Add up channel rows. Conversions count only if every row has them."""
    t = ChannelTotals()
    with_conv = 0
    conv = value = 0.0
    for r in rows:
        t.rows += 1
        t.spend += r["spend"]
        t.impressions += r["impressions"]
        t.clicks += r["clicks"]
        if r.get("conversions") is not None:
            with_conv += 1
            conv += r["conversions"]
            value += r.get("conversion_value") or 0.0
    t.spend = round(t.spend, 2)
    if t.rows and with_conv == t.rows:
        t.conversions, t.conversion_value, t.attribution_reason = conv, round(value, 2), None
    elif with_conv:
        t.attribution_reason = (
            f"conversions recorded on only {with_conv} of {t.rows} rows; "
            "a partial total would understate them"
        )
    return t


def sum_business_rows(rows: Iterable[dict]) -> BusinessTotals:
    b = BusinessTotals()
    for r in rows:
        b.rows += 1
        b.purchases += r["purchases"]
        b.new_customer_purchases += r.get("new_customer_purchases") or 0
        b.revenue += r["revenue"]
        b.nonpaid_visits += r.get("nonpaid_visits") or 0
    b.revenue = round(b.revenue, 2)
    return b


def _ratio(name: str, num: float, den: float, zero_reason: str, scale: float = 1.0) -> MetricResult:
    if not den:
        return MetricResult(name, None, zero_reason)
    return MetricResult(name, num / den * scale)


def ctr(t: ChannelTotals) -> MetricResult:
    return _ratio("ctr", t.clicks, t.impressions, "no impressions recorded")


def cpc(t: ChannelTotals) -> MetricResult:
    return _ratio("cpc", t.spend, t.clicks, "no clicks recorded")


def cpm(t: ChannelTotals) -> MetricResult:
    return _ratio("cpm", t.spend, t.impressions, "no impressions recorded", scale=1000.0)


def conversion_rate(t: ChannelTotals) -> MetricResult:
    if t.conversions is None:
        return MetricResult("conversion_rate", None, t.attribution_reason)
    return _ratio("conversion_rate", t.conversions, t.clicks, "no clicks recorded")


def cpa(t: ChannelTotals) -> MetricResult:
    if t.conversions is None:
        return MetricResult("cpa", None, t.attribution_reason)
    return _ratio("cpa", t.spend, t.conversions, "no conversions recorded, cost per conversion is undefined")


def roas(t: ChannelTotals) -> MetricResult:
    if t.conversion_value is None:
        return MetricResult("roas", None, t.attribution_reason)
    return _ratio("roas", t.conversion_value, t.spend, "no spend recorded")


def blended_conversion_rate(paid_clicks: int, b: BusinessTotals) -> MetricResult:
    if not b.rows:
        return MetricResult("blended_conversion_rate", None, "no business outcome rows loaded for this period")
    return _ratio("blended_conversion_rate", b.purchases, paid_clicks + b.nonpaid_visits, "no visits recorded")


def blended_cpa(spend: float, b: BusinessTotals) -> MetricResult:
    if not b.rows:
        return MetricResult("blended_cpa", None, "no business outcome rows loaded for this period")
    return _ratio("blended_cpa", spend, b.purchases, "no purchases recorded")


def blended_cac(spend: float, b: BusinessTotals) -> MetricResult:
    if not b.rows:
        return MetricResult("blended_cac", None, "no business outcome rows loaded for this period")
    return _ratio("blended_cac", spend, b.new_customer_purchases, "no new-customer purchases recorded")


def blended_roas(spend: float, b: BusinessTotals) -> MetricResult:
    if not b.rows:
        return MetricResult("blended_roas", None, "no business outcome rows loaded for this period")
    return _ratio("blended_roas", b.revenue, spend, "no spend recorded")


CHANNEL_METRICS = {"ctr": ctr, "cpc": cpc, "cpm": cpm,
                   "conversion_rate": conversion_rate, "cpa": cpa, "roas": roas}


def channel_metrics(t: ChannelTotals) -> dict[str, MetricResult]:
    return {name: fn(t) for name, fn in CHANNEL_METRICS.items()}


def blended_metrics(spend: float, paid_clicks: int, b: BusinessTotals) -> dict[str, MetricResult]:
    return {
        "blended_conversion_rate": blended_conversion_rate(paid_clicks, b),
        "blended_cpa": blended_cpa(spend, b),
        "blended_cac": blended_cac(spend, b),
        "blended_roas": blended_roas(spend, b),
    }


def mean_of_daily_ratios(rows: Iterable[dict], num: str, den: str, scale: float = 1.0) -> float | None:
    """The common spreadsheet mistake, kept only to measure how far off it is.

    Averages each row's own ratio, skipping rows whose denominator is 0.
    """
    ratios = [r[num] / r[den] * scale for r in rows if r[den]]
    return sum(ratios) / len(ratios) if ratios else None


def pct_change(new: float | None, old: float | None) -> MetricResult:
    """Week-on-week change in percent; undefined when the old value is 0 or unknown."""
    if new is None or old is None:
        return MetricResult("pct_change", None, "one of the two weeks has no value")
    if old == 0:
        return MetricResult("pct_change", None, "previous week was 0, a percent change is undefined")
    return MetricResult("pct_change", (new - old) / old * 100.0)
