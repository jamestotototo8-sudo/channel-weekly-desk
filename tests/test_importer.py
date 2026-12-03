"""Importer tests. Small CSVs here are synthetic and hand-written; the messy export is
real sample rows with listed alterations (see data/sample/messy_meta_export.csv)."""
import io

import pytest
from openpyxl import Workbook

from desk import importer, sample

GOOD = b"""date,channel,spend,impressions,clicks,currency
2024-01-01,google_pmax,100.00,10000,200,USD
2024-01-02,google_pmax,50.00,2000,10,USD
2024-01-01,tiktok,25.50,5000,40,USD
"""


def total_spend(conn):
    return conn.execute("SELECT ROUND(COALESCE(SUM(spend), 0), 2) FROM channel_daily").fetchone()[0]


def test_good_file_loads_and_reconciles(conn):
    r = importer.import_file(conn, "good.csv", GOOD, account="acme")
    assert (r.rows_read, r.accepted, r.rejected, r.duplicates) == (3, 3, 0, 0)
    # 100.00 + 50.00 + 25.50 = 175.50
    assert r.source_money == r.loaded_money == 175.5
    assert total_spend(conn) == 175.5
    assert r.reconciles


def test_dry_run_reports_the_same_counts_and_writes_nothing(conn):
    pre = importer.import_file(conn, "good.csv", GOOD, account="acme", dry_run=True)
    assert pre.import_id is None and total_spend(conn) == 0
    assert importer.list_imports(conn) == []
    assert (pre.accepted, pre.loaded_money) == (3, 175.5)
    assert pre.preview[0] == {"account": "acme", "date": "2024-01-01", "channel": "google_pmax", "spend": 100.0,
                              "impressions": 10000, "clicks": 200, "conversions": None, "conversion_value": None}
    real = importer.import_file(conn, "good.csv", GOOD, account="acme")
    assert (real.accepted, real.loaded_money, real.preview) == (pre.accepted, pre.loaded_money, pre.preview)


def test_undo_removes_exactly_the_rows_an_import_loaded(conn):
    first = importer.import_file(conn, "good.csv", GOOD, account="acme")
    second = importer.import_file(conn, "more.csv", b"date,channel,spend,impressions,clicks,currency\n"
                                                    b"2024-01-03,google_pmax,9.99,100,1,USD\n", account="acme")
    assert total_spend(conn) == 185.49
    assert importer.delete_import(conn, second.import_id) == 1
    assert total_spend(conn) == 175.5  # 185.49 - 9.99
    assert [i["id"] for i in importer.list_imports(conn)] == [first.import_id]
    # after undo the same file loads again instead of counting as duplicates
    assert importer.import_file(conn, "more.csv", b"date,channel,spend,impressions,clicks,currency\n"
                                                  b"2024-01-03,google_pmax,9.99,100,1,USD\n", account="acme").accepted == 1


def test_reimporting_the_same_file_adds_no_spend(conn):
    importer.import_file(conn, "good.csv", GOOD, account="acme")
    r = importer.import_file(conn, "good.csv", GOOD, account="acme")
    assert (r.accepted, r.duplicates, r.loaded_money, r.duplicate_money) == (0, 3, 0.0, 175.5)
    assert total_spend(conn) == 175.5


def test_changed_value_for_a_loaded_day_is_rejected_not_overwritten(conn):
    first = importer.import_file(conn, "good.csv", GOOD, account="acme")
    changed = GOOD.replace(b"100.00,10000", b"120.00,10000")
    r = importer.import_file(conn, "restated.csv", changed, account="acme")
    assert r.rejected == 1 and r.reasons == {"conflicts with loaded row": 1}
    assert f"import #{first.import_id}" in r.rejects[0]["reason"]
    assert total_spend(conn) == 175.5


BAD = b"""date,channel,spend,impressions,clicks,currency
2024-01-01,google_pmax,100.00,10000,200,USD
not-a-date,google_pmax,10.00,100,1,USD
2024-01-03,myspace,20.00,100,1,USD
2024-01-04,google_pmax,-5.00,100,1,USD
2024-01-05,google_pmax,7.25,100,101,USD
2024-01-06,google_pmax,3.00,100,1,EUR
2024-01-07,google_pmax,abc,100,1,USD
2024-01-08,google_pmax,4.00,,1,USD
"""


def test_each_bad_row_is_rejected_with_its_reason(conn):
    r = importer.import_file(conn, "bad.csv", BAD, account="acme")
    assert r.accepted == 1
    assert r.reasons == {
        "bad date": 1, "unknown channel": 1, "negative value": 1, "clicks above impressions": 1,
        "currency mismatch": 1, "not a number": 1, "missing value": 1,
    }
    assert [x["line"] for x in r.rejects] == [3, 4, 5, 6, 7, 8, 9]


def test_loaded_plus_rejected_spend_equals_source_total(conn):
    r = importer.import_file(conn, "bad.csv", BAD, account="acme")
    # source cells that parse: 100 + 10 + 20 + (-5) + 7.25 + 3 + 4 = 139.25 ('abc' cannot be read)
    assert r.source_money == 139.25
    assert r.loaded_money == 100.0
    assert r.rejected_money == 39.25
    assert r.loaded_money + r.rejected_money == r.source_money
    assert r.unparsed_money == 1


def test_rejected_rows_file_keeps_original_cells(conn):
    r = importer.import_file(conn, "bad.csv", BAD, account="acme")
    text = importer.rejected_csv(conn, r.import_id)
    lines = text.strip().splitlines()
    assert lines[0] == "line,reason,date,channel,spend,impressions,clicks,currency"
    assert lines[1].startswith('3,"unrecognised date \'not-a-date\'')
    assert len(lines) == 1 + 7


def test_missing_required_column_fails_the_whole_file(conn):
    with pytest.raises(importer.ImportError_, match="required column"):
        importer.import_file(conn, "x.csv", b"date,channel,spend\n2024-01-01,tiktok,1\n", account="acme")


def test_user_mapping_and_semicolon_delimiter(conn):
    data = b"Tag;Kanal;Kosten;Impr;Klicks;Currency\n2024-01-01;tiktok;12.5;1000;20;USD\n"
    r = importer.import_file(conn, "de.csv", data, account="acme",
                             mapping={"date": "Tag", "channel": "Kanal", "spend": "Kosten", "clicks": "Klicks"})
    assert r.accepted == 1 and r.columns["impressions"] == "Impr"


def test_currency_from_header_and_day_first_dates(conn):
    data = b"Day,Cost (USD),Impressions,Clicks\n31/01/2024,\"1,000.50\",100,5\n"
    r = importer.import_file(conn, "ads.csv", data, account="acme", channel="google_shopping",
                             date_format="DD/MM/YYYY")
    assert r.accepted == 1
    row = conn.execute("SELECT date, spend, channel FROM channel_daily").fetchone()
    assert tuple(row) == ("2024-01-31", 1000.5, "google_shopping")


def test_ambiguous_dates_are_not_guessed(conn):
    data = b"Day,Cost,Impressions,Clicks,Currency\n03/01/2024,1,100,5,USD\n"
    r = importer.import_file(conn, "ads.csv", data, account="acme", channel="tiktok")
    assert r.accepted == 0 and "choose a date format" in r.rejects[0]["reason"]


def test_xlsx_export_with_real_dates(conn):
    import datetime as dt
    wb = Workbook()
    ws = wb.active
    ws.append(["Date", "Channel", "Spend", "Impressions", "Clicks", "Currency"])
    ws.append([dt.datetime(2024, 1, 1), "Performance Max", 100.0, 10000, 200, "USD"])
    ws.append([dt.date(2024, 1, 2), "YouTube", 20.0, 3000, 9, "USD"])
    buf = io.BytesIO()
    wb.save(buf)
    r = importer.import_file(conn, "sheet.xlsx", buf.getvalue(), account="acme")
    assert r.accepted == 2
    chans = [x[0] for x in conn.execute("SELECT channel FROM channel_daily ORDER BY date")]
    assert chans == ["google_pmax", "google_video"]


def test_bad_workbook_is_reported(conn):
    with pytest.raises(importer.ImportError_, match="could not open"):
        importer.import_file(conn, "broken.xlsx", b"not a zip", account="acme")


def test_outcome_file(conn):
    data = b"date,purchases,revenue,currency\n2024-01-01,12,900.00,USD\n2024-01-01,12,900.00,USD\n"
    r = importer.import_file(conn, "orders.csv", data, "outcomes", account="acme")
    assert (r.accepted, r.duplicates, r.source_money, r.loaded_money, r.duplicate_money) == (1, 1, 1800.0, 900.0, 900.0)
    assert r.reconciles


def test_messy_meta_export_against_the_real_sample(demo):
    """30 lines: 14 days already loaded, 1 repeated line, 4 altered rows, 1 Total line."""
    r = importer.import_file(demo, "messy_meta_export.csv", sample.MESSY_CSV.read_bytes(),
                             account="brand-ac9965a4")
    try:
        assert r.rows_read == 30
        assert r.duplicates == 15
        assert r.reasons == {"negative value": 1, "not a number": 1, "currency mismatch": 1,
                             "clicks above impressions": 1, "bad date": 1}
        assert r.accepted == 10
        assert r.reconciles
    finally:
        importer.delete_import(demo, r.import_id)
