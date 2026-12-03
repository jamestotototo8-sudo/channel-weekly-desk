"""Weekly report and export tests. The fixture is synthetic and hand-checked.

Week 2024-W01 (1-7 Jan) vs 2023-W52 (25-31 Dec), one channel (tiktok), 7 days each:
  2023-W52: 100.00/day, 10,000 impr, 100 clicks/day -> spend 700,  CTR 1.00%
  2024-W01: 120.00/day, 10,000 impr, 150 clicks/day -> spend 840,  CTR 1.50%
Outcomes: 2023-W52 7 purchases/day, revenue 300/day; 2024-W01 10/day, revenue 420/day.
Campaign: tiktok 2024-01-01..2024-01-31, budget 3,100 (100/day) -> W01 budget 700.
"""
import csv
import datetime as dt
import io

import pytest
from openpyxl import load_workbook

from desk import importer, plan, report, report_html


@pytest.fixture
def two_weeks(conn):
    ch = ["date,channel,spend,impressions,clicks,currency"]
    out = ["date,purchases,revenue,currency"]
    d = dt.date(2023, 12, 25)
    while d <= dt.date(2024, 1, 7):
        new = d >= dt.date(2024, 1, 1)
        ch.append(f"{d},tiktok,{120 if new else 100}.00,10000,{150 if new else 100},USD")
        out.append(f"{d},{10 if new else 7},{420 if new else 300}.00,USD")
        d += dt.timedelta(days=1)
    importer.import_file(conn, "c.csv", "\n".join(ch).encode(), account="acme")
    importer.import_file(conn, "o.csv", "\n".join(out).encode(), "outcomes", account="acme")
    plan.create_campaign(conn, account="acme", name="=HYPERLINK(\"http://x\")", utm_campaign="jan_tiktok",
                         channel="tiktok", budget=3100, start_date="2024-01-01", end_date="2024-01-31",
                         owner="@owner", status="active")
    return conn


def test_report_numbers(two_weeks):
    r = report.weekly_report(two_weeks, "acme")
    assert (r["week"], r["previous_week"], r["week_start"], r["week_end"]) == \
        ("2024-W01", "2023-W52", "2024-01-01", "2024-01-07")
    (c,) = r["channels"]
    # spend 840 vs 700 -> +20.0%; budget 700 -> 120.0% of budget
    assert (c["spend"], c["spend_prev"], c["spend_change_pct"]) == (840.0, 700.0, 20.0)
    assert (c["budget"], c["spend_pct_of_budget"]) == (700.0, 120.0)
    # CTR 1,050 / 70,000 = 1.5% vs 700 / 70,000 = 1.0% -> +50.0%
    assert c["ctr"] == pytest.approx(0.015) and c["ctr_change_pct"] == 50.0
    assert c["cpa"] is None
    b = r["blended"]
    # blended CPA 840 / 70 = 12.00 (prev 700 / 49 = 14.2857); ROAS 2,940 / 840 = 3.5 (prev 2,100 / 700 = 3.0)
    assert b["blended_cpa"] == pytest.approx(12.0) and b["blended_roas"] == pytest.approx(3.5)
    assert b["blended_roas_change_pct"] == pytest.approx(16.7)


def test_explanations_are_plain_sentences(two_weeks):
    lines = report.weekly_report(two_weeks, "acme")["explanations"]
    assert lines[0] == "Total paid spend was 840.00 USD, up 20.0% from 700.00 USD the week before."
    assert lines[1].startswith("Across the whole business, each 1.00 USD of paid spend was matched by 3.50 USD")
    assert any(l.startswith("Channel CPA and ROAS are not computable for 1 channel(s)") for l in lines)
    assert "tiktok spent 120% of its weekly budget (840.00 USD against 700.00 USD)." in lines
    assert "tiktok click-through rate moved +50.0% (1.00% to 1.50%)." in lines


def test_csv_matches_report_and_marks_withheld(two_weeks):
    r = report.weekly_report(two_weeks, "acme")
    rows = list(csv.reader(io.StringIO(report.to_csv(r))))
    header, data = rows[1], rows[2]
    rec = dict(zip(header, data))
    assert float(rec["Spend"]) == 840.0 and float(rec["CTR"]) == pytest.approx(0.015)
    assert rec["CPA"].startswith("not computable: conversions are only recorded for the whole business")


def test_xlsx_reopens_with_same_values_and_neutralised_text(two_weeks):
    r = report.weekly_report(two_weeks, "acme")
    wb = load_workbook(io.BytesIO(report.to_xlsx(r)))
    assert wb.sheetnames == ["Summary", "Channels", "Campaigns", "Definitions"]
    ch = wb["Channels"]
    header = [c.value for c in ch[1]]
    rec = dict(zip(header, [c.value for c in ch[2]]))
    assert rec["Spend"] == r["channels"][0]["spend"] == 840.0
    assert rec["CTR"] == pytest.approx(r["channels"][0]["ctr"])
    assert ch.cell(2, header.index("CTR") + 1).number_format == "0.00%"
    camp = wb["Campaigns"]
    name, owner = camp.cell(2, 1).value, camp.cell(2, 3).value
    assert name == "'=HYPERLINK(\"http://x\")" and owner == "'@owner"
    assert camp.cell(2, 1).data_type == "s"  # stored as text, not as a formula


def test_printable_page_shows_the_same_numbers_escaped(two_weeks):
    r = report.weekly_report(two_weeks, "acme", band_rule="tapered")
    page = report_html.to_html(r)
    # channel row: spend 840 vs 700, +20.0%, 120.0% of a 700 budget, CTR 1.50%
    assert "<td>840.00 USD</td><td>700.00 USD</td><td>+20.0%</td><td>700.00 USD</td><td>120.0</td><td>1.50%</td>" in page
    # blended ROAS 3.50 vs 3.00, +16.7%
    assert "<td>Blended ROAS</td><td>3.50</td><td>3.00</td><td>+16.7%</td>" in page
    assert "not computable: conversions are only recorded for the whole business" in page
    # campaign day 7 of 31, spend 840 against 700 expected: pace 120.0%, tapered band 10 x sqrt(31 / 7) = 21.0%
    assert "120.0% (+-21.0%)" in page and "pace band: tapered" in page
    # user text is escaped, never markup
    assert "=HYPERLINK(&quot;http://x&quot;)" in page and '"http://x"' not in page
    assert r["explanations"][0] in page and "illustrative" in page


def test_safe_text():
    assert report.safe_text("=1+1") == "'=1+1"
    assert report.safe_text("-5") == "'-5"
    assert report.safe_text("plain") == "plain"
    assert report.safe_text(-5) == -5  # numbers are left alone


def test_unknown_account(conn):
    with pytest.raises(ValueError, match="unknown account"):
        report.weekly_report(conn, "nope")


def test_real_sample_report(demo):
    r = report.weekly_report(demo, "brand-ac9965a4")
    assert r["week"] == "2024-W01"
    # the held-back Meta week shows up as missing data, not as a fall in spend to 0 explained away
    fb = next(c for c in r["channels"] if c["channel"] == "meta_facebook")
    assert fb["spend"] == 0.0 and "data for 0 of 7 days" in fb["notes"]
    assert ("meta_facebook: data for 0 of 7 days; its weekly figures are incomplete "
            "and are not compared with budget.") in r["explanations"]
    assert any(l.startswith("2 channel(s) have missing days this week (meta_facebook, meta_instagram)")
               for l in r["explanations"])
    assert not any(l.startswith("meta_facebook spent") for l in r["explanations"])


@pytest.fixture
def five_weeks(conn):
    """Synthetic: 2023-W49..W52 spend 80, 90, 100, 110 a day (560, 630, 700, 770 a week), then
    2024-W01 at 120 a day (840). 10,000 impressions and 100 clicks a day throughout (CTR 1%).
    Outcomes 7 purchases and 300.00 revenue a day throughout."""
    ch = ["date,channel,spend,impressions,clicks,currency"]
    out = ["date,purchases,revenue,currency"]
    d = dt.date(2023, 12, 4)
    while d <= dt.date(2024, 1, 7):
        daily = 120 if d >= dt.date(2024, 1, 1) else 80 + 10 * ((d - dt.date(2023, 12, 4)).days // 7)
        ch.append(f"{d},tiktok,{daily}.00,10000,100,USD")
        out.append(f"{d},7,300.00,USD")
        d += dt.timedelta(days=1)
    importer.import_file(conn, "c.csv", "\n".join(ch).encode(), account="acme")
    importer.import_file(conn, "o.csv", "\n".join(out).encode(), "outcomes", account="acme")
    return conn


def test_trailing_four_weeks_vs_previous_week_by_hand(five_weeks):
    wow = report.weekly_report(five_weeks, "acme", compare="previous_week")
    t4 = report.weekly_report(five_weeks, "acme", compare="trailing_4_weeks")
    assert t4["comparison_weeks"] == ["2023-W49", "2023-W50", "2023-W51", "2023-W52"]
    # week before: 840 vs 770 -> +9.1%
    assert (wow["channels"][0]["spend_prev"], wow["channels"][0]["spend_change_pct"]) == (770.0, 9.1)
    # 4-week average: (560 + 630 + 700 + 770) / 4 = 665; 840 / 665 - 1 = +26.3%
    assert (t4["channels"][0]["spend_prev"], t4["channels"][0]["spend_change_pct"]) == (665.0, 26.3)
    # blended ROAS over the 4 weeks is a ratio of sums: 28 x 300 / 2,660 = 3.158; now 2,100 / 840 = 2.5
    b = t4["blended"]
    assert b["blended_roas_prev"] == pytest.approx(8400 / 2660)
    assert b["blended_roas_change_pct"] == pytest.approx(-20.8)
    # purchases are a weekly average too: 4 x 49 / 4 = 49
    assert b["purchases_prev"] == 49
    assert t4["explanations"][0] == ("Total paid spend was 840.00 USD, up 26.3% from 665.00 USD "
                                     "the average week of 2023-W49 to 2023-W52.")


def test_short_history_is_noted_not_hidden(two_weeks):
    r = report.weekly_report(two_weeks, "acme", compare="trailing_4_weeks")
    (c,) = r["channels"]
    # only 2023-W52 has data: the average is over that one week (700, not 700 / 4 = 175),
    # and the note says the base is thin
    assert c["spend_prev"] == 700.0 and "comparison has data for 7 of 28 days" in c["notes"]
    assert r["blended"]["spend_prev"] == 700.0
    with pytest.raises(ValueError, match="comparison must be one of"):
        report.weekly_report(two_weeks, "acme", compare="last_year")
