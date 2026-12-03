"""The weekly report as one printable HTML page (print it, or save it as PDF from the browser).

Same content as the CSV and .xlsx exports, from the same report dict, laid out for paper:
the plain-English findings first, then blended figures, channels, campaigns and definitions.
Every value from the data or the user is HTML-escaped.
"""
from __future__ import annotations

from html import escape

from . import metrics
from .report import BLENDED_ROWS, NOT_COMPUTABLE

STYLE = """
body { font: 12px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif; color: #191919; margin: 24px; }
h1 { font-size: 18px; margin: 0 0 4px; } h2 { font-size: 14px; margin: 18px 0 6px; }
.sub { color: #555; margin: 0 0 2px; }
table { border-collapse: collapse; width: 100%; }
th, td { border-bottom: 1px solid #ddd; padding: 3px 6px; text-align: right; vertical-align: top; }
th:first-child, td:first-child, td.text { text-align: left; }
th { color: #555; } td.withheld { color: #555; font-style: italic; text-align: left; }
.noprint { margin-bottom: 12px; }
@media print { .noprint { display: none; } body { margin: 0; } h2 { break-after: avoid; } tr { break-inside: avoid; } }
"""


def _num(v, fmt: str) -> str:
    return "" if v is None else format(v, fmt)


def _metric(row: dict, key: str, fmt) -> str:
    """A table cell for a metric that may be withheld: the value, or 'not computable' with the reason."""
    if row.get(key) is None and row.get(f"{key}_reason"):
        return f'<td class="withheld">{NOT_COMPUTABLE}: {escape(row[key + "_reason"])}</td>'
    return f"<td>{escape(fmt(row.get(key)))}</td>"


def _pace(c: dict) -> str:
    return "" if c["pace_pct"] is None else f"{c['pace_pct']:.1f}% (+-{c['band_pct']:.1f}%)"


def _table(head: list[str], rows: list[str]) -> str:
    return ("<table><tr>" + "".join(f"<th>{escape(h)}</th>" for h in head) + "</tr>"
            + "".join(f"<tr>{r}</tr>" for r in rows) + "</table>")


def to_html(r: dict) -> str:
    cur = r["currency"]

    def money(v):
        return "" if v is None else f"{v:,.2f} {cur}"

    def share(v):
        return "" if v is None else f"{v * 100:.2f}%"

    def change(v):
        return "" if v is None else f"{v:+.1f}%"

    fmt_blended = {"spend": money, "revenue": money, "blended_cpa": money, "purchases": lambda v: _num(v, ",.0f"),
                   "blended_roas": lambda v: _num(v, ".2f"), "blended_conversion_rate": share}

    b = r["blended"]
    blended = [f"<td>{escape(label)}</td>" + _metric(b, key, fmt_blended[key])
               + f"<td>{escape(fmt_blended[key](b.get(key + '_prev')))}</td><td>{change(b.get(key + '_change_pct'))}</td>"
               for key, label in BLENDED_ROWS]
    channels = [
        f"<td>{escape(c['channel'])}</td><td>{money(c['spend'])}</td><td>{money(c['spend_prev'])}</td>"
        f"<td>{change(c['spend_change_pct'])}</td><td>{money(c['budget'])}</td>"
        f"<td>{_num(c['spend_pct_of_budget'], '.1f')}</td>"
        + _metric(c, "ctr", share) + _metric(c, "cpc", money) + _metric(c, "cpm", money)
        + _metric(c, "cpa", money) + _metric(c, "roas", lambda v: _num(v, ".2f"))
        + f'<td class="text">{escape(c["notes"])}</td>'
        for c in r["channels"]]
    campaigns = [
        f"<td>{escape(c['name'])}</td><td class='text'>{escape(c['channel'])}</td><td class='text'>{escape(c['owner'])}</td>"
        f"<td class='text'>{escape(c['status'])}</td><td>{money(c['budget'])}</td><td>{money(c['spend'])}</td>"
        f"<td>{money(c['expected_to_date'])}</td>"
        f"<td>{_pace(c)}</td>"
        f"<td class='text'>{escape(c['flag'] or '')}</td>"
        for c in r["campaigns"]]
    definitions = [f"<td>{escape(label)}</td><td class='text'>{escape(formula)}</td><td class='text'>{escape(needs)}</td>"
                   for label, formula, needs in metrics.DEFINITIONS.values()]

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Weekly report {escape(r['week'])} - {escape(r['account'])}</title><style>{STYLE}</style></head>
<body>
<p class="noprint"><button onclick="window.print()">Print or save as PDF</button></p>
<h1>Weekly report {escape(r['week'])} ({escape(r['week_start'])} to {escape(r['week_end'])})</h1>
<p class="sub">{escape(r['label'])}; amounts in {escape(cur)}; compared with {escape(r['comparison_label'])};
budget spread: {escape(r['pacing_method'])}; pace band: {escape(r['band_rule'])}.</p>
<p class="sub">Data: Conjura MMM dataset on figshare (CC BY 4.0), anonymised brands. Budgets and owners in the demo plan
are illustrative, built from earlier weeks' spend; they are not real plans.</p>
<h2>What the numbers say</h2>
<ul>{''.join(f'<li>{escape(line)}</li>' for line in r['explanations'])}</ul>
<h2>Blended (all paid channels against business-wide outcomes)</h2>
{_table(['', 'This week', 'Comparison', 'Change'], blended)}
<h2>Channels</h2>
{_table(['Channel', 'Spend', 'Spend (comparison)', 'Change', 'Weekly budget', 'Spend % of budget',
         'CTR', 'CPC', 'CPM', 'CPA', 'ROAS', 'Notes'], channels)}
<h2>Campaigns live this week</h2>
{_table(['Campaign', 'Channel', 'Owner', 'Status', 'Budget', 'Spend', 'Budget to date', 'Pace (band)', 'Flag'],
        campaigns) if campaigns else '<p>No campaign was live this week.</p>'}
<h2>Definitions</h2>
{_table(['Metric', 'Formula', 'Needs'], definitions)}
<p class="sub">Ratios are the sum of the numerator over the sum of the denominator for the week, never an average of
daily ratios.</p>
</body></html>
"""
