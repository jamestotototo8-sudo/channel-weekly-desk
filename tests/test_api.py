"""FastAPI TestClient tests: endpoints, uploads, errors and downloads, on the real sample."""
import io
import re

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from desk import sample
from desk.api import create_app

ACC = "brand-ac9965a4"


@pytest.fixture(scope="module")
def client():
    app = create_app(":memory:")
    with TestClient(app) as c:
        yield c


def test_accounts_and_definitions(client):
    accs = client.get("/api/accounts").json()
    assert [a["key"] for a in accs] == ["brand-3340d86d", "brand-ac9965a4", "brand-cea862c0"]
    d = client.get("/api/definitions").json()
    assert d["metrics"]["ctr"]["formula"] == "clicks / impressions"


def test_dashboard_payload(client):
    r = client.get("/api/dashboard", params={"account": ACC})
    assert r.status_code == 200
    body = r.json()
    assert body["weeks"][0] == "2021-W42" and body["weeks"][-1] == "2024-W01"
    assert body["withheld"]["cpa"]["share_pct"] == 100.0
    # TikTok spend stops in late December: those two weeks have no impressions, so CTR is withheld
    assert body["withheld"]["ctr"]["reasons"] == {"no impressions recorded": 2}
    assert [s["stage"] for s in body["funnel"]["stages"]][-1] == "Purchases"
    assert body["blended_total"]["blended_roas"] > 0


def test_dashboard_filters_and_errors(client):
    r = client.get("/api/dashboard", params={"account": ACC, "channel": "tiktok", "week": "2023-W50"})
    body = r.json()
    assert {x["channel"] for x in body["channel_week"]} == {"tiktok"}
    assert body["funnel"]["withheld"].startswith("purchases are recorded for the whole business")
    assert client.get("/api/dashboard", params={"account": "nope"}).json() == {"error": "unknown account 'nope'"}
    assert client.get("/api/dashboard", params={"account": ACC, "channel": "radio"}).status_code == 400
    assert client.get("/api/dashboard", params={"account": ACC, "week": "1999-W01"}).status_code == 400


def test_campaign_create_status_and_errors(client):
    body = {"account": ACC, "name": "Spring Display Test", "channel": "google_display", "budget": 500,
            "start_date": "2024-03-01", "end_date": "2024-03-31", "owner": "Analyst C"}
    r = client.post("/api/campaigns", json=body)
    assert r.status_code == 201 and r.json()["utm_campaign"] == "spring_display_test"
    cid = r.json()["id"]
    again = client.post("/api/campaigns", json=dict(body, name="Other"))
    assert again.status_code == 422 and "overlaps" in again.json()["error"]
    assert client.post(f"/api/campaigns/{cid}/status", json={"status": "active"}).status_code == 422
    assert client.post(f"/api/campaigns/{cid}/status", json={"status": "planned"}).json()["status"] == "planned"
    assert client.post("/api/campaigns/99999/status", json={"status": "planned"}).status_code == 404
    pacing_rows = client.get("/api/campaigns", params={"account": ACC}).json()
    assert any(p["name"] == "Spring Display Test" and p["flag"] == "not started" for p in pacing_rows)


def test_upload_messy_export_then_reimport_and_rejects_file(client):
    files = {"file": ("messy_meta_export.csv", sample.MESSY_CSV.read_bytes(), "text/csv")}
    r = client.post("/api/import", data={"account": ACC}, files=files)
    assert r.status_code == 200
    res = r.json()
    assert (res["rows_read"], res["accepted"], res["rejected"], res["duplicates"]) == (30, 10, 5, 15)
    assert res["reconciles"] is True
    rej = client.get(f"/api/imports/{res['import_id']}/rejected.csv")
    assert rej.status_code == 200 and rej.text.count("\n") == 6  # header + 5 rows
    again = client.post("/api/import", data={"account": ACC}, files=files).json()
    assert again["accepted"] == 0 and again["loaded_money"] == 0
    assert client.delete(f"/api/imports/{res['import_id']}").json() == {"removed_rows": 10}


def test_bad_uploads(client):
    def post(content, name="x.csv", **data):
        return client.post("/api/import", data={"account": ACC, **data}, files={"file": (name, content, "text/csv")})

    assert post(b"").json() == {"error": "the file is empty"}
    r = post(b"date,spend\n2024-01-01,3\n")
    assert r.status_code == 400 and "required column(s) not found" in r.json()["error"]
    assert post(b"not a zip", name="x.xlsx").status_code == 400
    assert post(b"a,b\n1,2\n", mapping="[1]").json()["error"].startswith("mapping must be JSON")
    assert post(b"a\n", account="nope").status_code == 404
    assert post(b"x" * (5 * 1024 * 1024 + 1)).status_code == 413


def test_utm_endpoints(client):
    r = client.post("/api/utm/build", json={"account": ACC, "base_url": "https://shop.example.com/?ref=1#top",
                                            "utm_campaign": "tiktok_2023_12"}).json()
    assert r["url"] == ("https://shop.example.com/?ref=1&utm_source=tiktok&utm_medium=paid_social"
                        "&utm_campaign=tiktok_2023_12#top")
    bad = client.post("/api/utm/build", json={"account": ACC, "base_url": "https://x.example",
                                              "utm_campaign": "not_planned"}).json()
    assert bad["url"] is None and any("not a planned campaign" in e for e in bad["errors"])
    chk = client.post("/api/utm/check", json={"account": ACC, "url": r["url"]}).json()
    assert chk["errors"] == []


def test_report_json_csv_xlsx_agree(client):
    j = client.get("/api/report", params={"account": ACC, "week": "2023-W50"}).json()
    csv_r = client.get("/api/report.csv", params={"account": ACC, "week": "2023-W50"})
    assert csv_r.headers["content-disposition"] == f'attachment; filename="weekly-{ACC}-2023-W50.csv"'
    x = client.get("/api/report.xlsx", params={"account": ACC, "week": "2023-W50"})
    wb = load_workbook(io.BytesIO(x.content))
    ws = wb["Channels"]
    header = [c.value for c in ws[1]]
    by_channel = {row[0]: dict(zip(header, row)) for row in ws.iter_rows(min_row=2, values_only=True)}
    for ch in j["channels"]:
        assert by_channel[ch["channel"]]["Spend"] == ch["spend"]
        assert by_channel[ch["channel"]]["Clicks"] == ch["clicks"]
    assert client.get("/api/report", params={"account": ACC, "week": "2024-W99"}).status_code == 400


def test_ratio_gap_endpoint(client):
    rows = client.get("/api/ratio-gap", params={"account": ACC}).json()
    assert {r["metric"] for r in rows} >= {"ctr", "cpc", "cpm", "blended_cpa", "blended_roas"}


def test_dashboard_page_and_static_assets(client):
    page = client.get("/")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    for asset in ("/static/app.js", "/static/style.css", "/static/vendor/echarts/echarts.min.js"):
        assert asset in page.text
        assert client.get(asset).status_code == 200
    assert "illustrative" in page.text  # budgets are labelled as not real plans
    assert "CC BY 4.0" in page.text      # data attribution is on the page
    assert "Budget spread" in page.text and "method-table" in page.text
    assert "Pace band" in page.text and "flag-rates-table" in page.text
    # every chart has a table with its numbers, for readers who cannot use the chart
    charts = re.findall(r'id="(chart-[a-z-]+)" class="chart"', page.text)
    assert len(charts) == 6 and all(f'id="{c}-table"' in page.text for c in charts)


def test_pacing_method_changes_budget_to_date_but_not_spend(client):
    base = {"account": ACC}
    sl = client.get("/api/campaigns", params=base).json()
    wd = client.get("/api/campaigns", params=dict(base, method="weekday")).json()
    assert [c["spend"] for c in sl] == [c["spend"] for c in wd]
    assert {c["method"] for c in wd} == {"weekday"}
    # completed campaigns are fully elapsed: both methods expect the whole budget
    for a, b in zip(sl, wd):
        if a["status"] == "completed":
            assert a["expected_to_date"] == b["expected_to_date"] == a["budget"]
    assert client.get("/api/campaigns", params=dict(base, method="monthly")).status_code == 400
    assert client.get("/api/dashboard", params=dict(base, method="x")).json()["error"].startswith("pacing method")
    rep = client.get("/api/report.csv", params=dict(base, method="weekday")).text
    assert "budget spread: weekday" in rep.splitlines()[0]
    ly = client.get("/api/campaigns", params=dict(base, method="last_year")).json()
    assert [c["spend"] for c in sl] == [c["spend"] for c in ly]
    # the first campaigns have no data 52 weeks earlier and say so; later ones use last year's shape
    notes = [c["method_note"] for c in ly]
    assert "52 weeks earlier; straight line used" in notes[0] and None in notes


def test_band_rule_changes_flags_not_pace(client):
    base = {"account": ACC}
    fixed = client.get("/api/campaigns", params=base).json()
    tapered = client.get("/api/campaigns", params=dict(base, band="tapered")).json()
    assert [c["pace_pct"] for c in fixed] == [c["pace_pct"] for c in tapered]
    for f, t in zip(fixed, tapered):
        if f["pace_pct"] is not None:
            assert f["band_pct"] == 10.0 and t["band_pct"] >= 10.0
    r = client.get("/api/campaigns", params=dict(base, band="loose"))
    assert r.status_code == 400 and r.json()["error"].startswith("band rule must be one of")
    rep = client.get("/api/report.csv", params=dict(base, band="tapered")).text
    assert "pace band: tapered" in rep.splitlines()[0]
    # the channel chart follows the band too, and covers only the live (January 2024) campaigns
    ch_fixed = client.get("/api/dashboard", params=base).json()["channel_budget"]
    ch_tapered = client.get("/api/dashboard", params=dict(base, band="tapered")).json()["channel_budget"]
    assert {r["campaigns"] for r in ch_fixed} == {1}
    assert [r["pace_pct"] for r in ch_fixed] == [r["pace_pct"] for r in ch_tapered]
    # day 7 of 31: tapered band 10 x sqrt(31 / 7) = 21.0
    assert {r["band_pct"] for r in ch_fixed} == {10.0} and {r["band_pct"] for r in ch_tapered} == {21.0}
    assert client.get("/api/dashboard", params=dict(base, band="loose")).status_code == 400


def test_pacing_methods_backtest_endpoint(client):
    body = client.get("/api/pacing-methods", params={"account": ACC}).json()
    methods = {(r["channel"], r["method"]) for r in body["rows"]}
    assert {m for ch, m in methods if ch == "tiktok"} == {"straight_line", "weekday", "last_year", "seasonal"}
    assert set(body["recommended"]) == {r["channel"] for r in body["rows"]}
    # the sample has two years per brand: campaigns in the first year have no year-earlier data
    by_method = {r["method"]: r for r in body["rows"] if r["channel"] == "google_paid_search"}
    assert 0 < by_method["last_year"]["fell_back_to_straight_line"] < by_method["last_year"]["campaigns"]
    assert by_method["straight_line"]["fell_back_to_straight_line"] == 0
    # every judged day appears once in the flag-rate split, per method and band rule
    for method in ("straight_line", "weekday", "last_year", "seasonal"):
        for band in ("fixed", "tapered"):
            assert (sum(r["days_judged"] for r in body["flag_rates"] if (r["method"], r["band_rule"]) == (method, band))
                    == sum(r["days_judged"] for r in body["rows"] if r["method"] == method))
    assert client.get("/api/pacing-methods", params={"account": "nope"}).status_code == 404


def test_campaign_edit_and_change_log(client):
    body = {"account": ACC, "name": "Summer Display Test", "channel": "google_display", "budget": 800,
            "start_date": "2024-06-01", "end_date": "2024-06-30", "owner": "Analyst C"}
    cid = client.post("/api/campaigns", json=body).json()["id"]
    r = client.patch(f"/api/campaigns/{cid}", json={"changes": {"budget": 950, "owner": "Analyst D"},
                                                   "changed_by": "Analyst C", "reason": "handover"})
    assert r.status_code == 200 and (r.json()["budget"], r.json()["owner"]) == (950.0, "Analyst D")
    log = client.get(f"/api/campaigns/{cid}/changes").json()
    assert [(x["field"], x["new_value"], x["reason"]) for x in log] == [("budget", "950.0", "handover"),
                                                                       ("owner", "Analyst D", "handover")]
    bad = client.patch(f"/api/campaigns/{cid}", json={"changes": {"status": "active"}, "changed_by": "C"})
    assert bad.status_code == 422 and "cannot change status" in bad.json()["error"]
    assert client.patch(f"/api/campaigns/{cid}", json={"changes": {}, "changed_by": "C"}).status_code == 400
    assert client.patch("/api/campaigns/99999", json={"changes": {"budget": 1}, "changed_by": "C"}).status_code == 404
    assert client.get("/api/definitions").json()["editable"]["completed"] == []


def test_completed_demo_campaign_is_read_only(client):
    done = next(c for c in client.get("/api/campaigns", params={"account": ACC}).json() if c["status"] == "completed")
    r = client.patch(f"/api/campaigns/{done['campaign_id']}", json={"changes": {"budget": 1}, "changed_by": "C"})
    assert r.status_code == 422 and "nothing (final status)" in r.json()["error"]


def test_preview_loads_nothing_and_undo_removes_an_import(client):
    before = client.get("/api/imports").json()
    files = {"file": ("x.csv", b"date,channel,spend,impressions,clicks,currency\n2030-01-01,tiktok,7.00,70,7,USD\n",
                      "text/csv")}
    pre = client.post("/api/import", data={"account": ACC, "preview": "true"}, files=files).json()
    assert pre["import_id"] is None and pre["accepted"] == 1 and pre["preview"][0]["spend"] == 7.0
    assert client.get("/api/imports").json() == before
    done = client.post("/api/import", data={"account": ACC}, files=files).json()
    assert done["import_id"] is not None
    assert client.delete(f"/api/imports/{done['import_id']}").json() == {"removed_rows": 1}
    assert client.get("/api/imports").json() == before
    assert client.delete(f"/api/imports/{done['import_id']}").status_code == 404


def test_printable_report_page(client):
    r = client.get("/report/print", params={"account": ACC, "week": "2023-W50", "compare": "trailing_4_weeks"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "Weekly report 2023-W50" in r.text and "the average week of 2023-W46 to 2023-W49" in r.text
    assert "CC BY 4.0" in r.text and "illustrative" in r.text
    bad = client.get("/report/print", params={"account": ACC, "band": "loose"})
    assert bad.status_code == 400 and "band rule" in bad.json()["error"]


def test_report_comparison_choice(client):
    base = {"account": ACC, "week": "2023-W50"}
    t4 = client.get("/api/report", params=dict(base, compare="trailing_4_weeks")).json()
    assert t4["comparison_weeks"] == ["2023-W46", "2023-W47", "2023-W48", "2023-W49"]
    head = client.get("/api/report.csv", params=dict(base, compare="trailing_4_weeks")).text.splitlines()[0]
    assert "compared with the average week of 2023-W46 to 2023-W49" in head
    bad = client.get("/api/report", params=dict(base, compare="last_year"))
    assert bad.status_code == 400 and "comparison must be one of" in bad.json()["error"]


def test_page_is_readable_by_a_screen_reader(client):
    """Every table has a name, every chart names itself and points to its table, results are announced,
    and every header cell the script writes says which way it heads (scope)."""
    page = client.get("/").text
    tables = re.findall(r"<table[^>]*>", page)
    assert tables and all('aria-label="' in t for t in tables)
    charts = re.findall(r'<div id="chart-[^"]+" class="chart"[^>]*>', page)
    assert len(charts) == 6 and all('role="img" aria-label="Chart: ' in c for c in charts)
    for area in ("campaign-msg", "import-result", "utm-result", "utm-check-result"):
        assert re.search(rf'id="{area}" aria-live="polite"', page)
    script = client.get("/static/app.js").text
    assert re.findall(r"<th(?! scope=)", script) == []
