"""Measure what the desk does on the committed real sample. Every number in README.md comes from here.

Usage:
    python bench/measure.py            # full run, writes bench/results.md
    python bench/measure.py --quick    # fewer timing repeats (used in CI), prints only

Sections:
1. Import reconciliation: rows read / accepted / rejected / duplicated and money totals,
   for the sample load and for the messy Meta-style export.
2. Ratio of sums vs mean of daily ratios: how far the common spreadsheet shortcut is
   from the correct figure, per metric, on each account.
3. Withheld metric cells: share of channel-week cells where a metric is not computable, and why.
4. Pacing back-test on the completed illustrative monthly campaigns: straight line vs
   weekday-weighted vs same-days-last-year vs seasonal spread (false-alarm days, mean error; all campaigns,
   then like for like where a year earlier is in the sample), and fixed vs tapered pace band
   (false alarms against caught over/underspends, by how far into the campaign).
5. Timing: sample load throughput and API latency through the FastAPI TestClient.
"""
from __future__ import annotations

import argparse
import datetime as dt
import platform
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from desk import analytics, backtest, db, importer, plan, sample, spread  # noqa: E402
from desk.api import create_app  # noqa: E402


def md_table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def reconciliation() -> str:
    conn = db.connect()
    ch, out = sample.load_sample(conn)
    messy = importer.import_file(conn, "messy_meta_export.csv", sample.MESSY_CSV.read_bytes(),
                                 account=sample.HELD_BACK_ACCOUNT)
    again = importer.import_file(conn, "messy_meta_export.csv (again)", sample.MESSY_CSV.read_bytes(),
                                 account=sample.HELD_BACK_ACCOUNT)
    rows = []
    for r in (ch, out, messy, again):
        rows.append([r.filename, r.kind, r.rows_read, r.accepted, r.rejected, r.duplicates,
                     f"{r.source_money:,.2f}", f"{r.loaded_money:,.2f}", f"{r.rejected_money:,.2f}",
                     f"{r.duplicate_money:,.2f}", "yes" if r.reconciles else "NO"])
    reasons = ", ".join(f"{k}: {v}" for k, v in sorted(messy.reasons.items()))
    return (md_table(["file", "kind", "read", "accepted", "rejected", "duplicates", "money in file",
                      "loaded", "rejected", "duplicate", "reconciles"], rows)
            + f"\n\nRejected rows in the messy export, by reason: {reasons}.\n"
            + "Money is spend for channel files and revenue for outcome files, in each account's own currency "
              "(the sample mixes USD and GBP accounts, so the first two totals add different currencies "
              "and are only useful as a check that the columns balance).")


def ratio_gaps(conn) -> str:
    rows = []
    worst = defaultdict(lambda: (0.0, ""))
    for acc in db.accounts(conn):
        by_metric = defaultdict(list)
        for g in analytics.ratio_gap(conn, acc["key"]):
            if g["gap_pct"] is None:
                continue
            by_metric[g["metric"]].append(g)
            if abs(g["gap_pct"]) > abs(worst[g["metric"]][0]):
                worst[g["metric"]] = (g["gap_pct"], f"{acc['key']} / {g['channel']}")
        for metric, gs in by_metric.items():
            mean_abs = statistics.mean(abs(g["gap_pct"]) for g in gs)
            big = max(gs, key=lambda g: abs(g["gap_pct"]))
            rows.append([acc["key"], metric, len(gs), f"{mean_abs:.2f}%", f"{big['gap_pct']:+.2f}%", big["channel"]])
    return md_table(["account", "metric", "channels", "mean absolute gap", "largest gap", "channel with largest gap"],
                    rows)


def withheld(conn) -> str:
    rows = []
    for acc in db.accounts(conn):
        cells = analytics.channel_week_table(conn, acc["key"])
        for metric, w in analytics.withheld_share(cells).items():
            reasons = "; ".join(f"{k} ({v})" for k, v in w["reasons"].items()) or "-"
            rows.append([acc["key"], metric, w["cells"], w["withheld"], f"{w['share_pct']}%", reasons])
    return md_table(["account", "metric", "channel-week cells", "withheld", "share", "reasons (cells)"], rows)


def like_for_like(conn, account: str) -> list[list]:
    """False-alarm share per method on the campaigns every method can spread from its own history."""
    campaigns = [c for c in backtest.completed_campaigns(conn, account)
                 if spread.campaign_profile(conn, c, "last_year")[1] is None]
    out = []
    for method in spread.METHODS:
        tally = defaultdict(lambda: [0, 0])  # season -> [days judged, false alarms]
        for c in campaigns:
            scored = backtest.judged_days(conn, c, method)
            season = f"peak {c['start_date'][:4]}" if c["start_date"][5:7] in ("11", "12") else "other"
            for d in scored[0] if scored else []:
                for key in (season, "all"):
                    tally[key][0] += 1
                    tally[key][1] += backtest.flag(d, "fixed") not in (None, "on pace")
        pct = {k: f"{v[1] / v[0] * 100:.1f}%" if v[0] else "-" for k, v in tally.items()}
        peaks = sum(c["start_date"][5:7] in ("11", "12") for c in campaigns)
        out.append([account, method, len(campaigns), peaks, tally["all"][0], pct["all"],
                    pct.get("peak 2022", "-"), pct.get("peak 2023", "-"), pct.get("other", "-")])
    return out


def spread_backtest() -> str:
    conn = db.connect()
    sample.load_sample(conn, hold_back=False)
    rows, shapes, by_week, seasonal = [], [], [], []
    for acc in db.accounts(conn):
        daily = {dt.date.fromisoformat(d): s for d, s in conn.execute(
            "SELECT date, SUM(spend) FROM channel_daily WHERE account = ? GROUP BY date", (acc["key"],))}
        weights, _ = spread.weekday_weights(daily)
        shapes.append([acc["key"]] + [f"{w:.3f}" for w in weights])
        plan.build_demo_plan(conn, acc["key"])
        per_channel = backtest.compare_methods(conn, acc["key"])
        chosen = backtest.recommend(per_channel)
        by_week += [[acc["key"], r["method"], r["band_rule"], r["days"], r["days_judged"],
                     f"{r['false_alarm_pct']}%", f"{r['overspend_caught_pct']}%", f"{r['underspend_caught_pct']}%"]
                    for r in backtest.flag_rates(conn, acc["key"])]
        seasonal += like_for_like(conn, acc["key"])
        for method in spread.METHODS:
            rs = [r for r in per_channel if r["method"] == method]
            days = sum(r["days_judged"] for r in rs)
            err = sum(r["mean_error_pp"] * r["days_judged"] for r in rs) / days
            alarms = sum(r["false_alarm_days"] for r in rs)
            better = sum(1 for r in rs if chosen[r["channel"]] == method)
            rows.append([acc["key"], method, len(rs), days, f"{err:.2f}", f"{alarms} ({alarms / days * 100:.1f}%)",
                         f"{better} of {len(rs)}"])
    return ("Weekday weights of all paid spend over the whole sample (1.000 = an average day):\n\n"
            + md_table(["account", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], shapes) + "\n\n"
            + md_table(["account", "method", "channels", "campaign-days judged", "mean error (pp)",
                        "false-alarm days", "channels where recommended"], rows)
            + "\n\nLike for like: only campaigns whose days a year earlier are all in the sample (so the "
              "last-year method did not fall back), split by campaign month. Fixed +-10% band. "
              "The seasonal rule was chosen after seeing the 2023 peak; the 2022 peak (judged against 2021) was "
              "added to the sample afterwards and played no part in choosing it.\n\n"
            + md_table(["account", "method", "campaigns", "of which Nov-Dec", "days judged", "false alarms, all months",
                        "Nov-Dec 2022 (held out)", "Nov-Dec 2023 (rule chosen here)", "other months"], seasonal)
            + "\n\nFlag rates by band rule and how far into the campaign the check is made (all channels). "
              f"Caught = days flagged ahead (behind) in a replay where the campaign ended {backtest.MISS:.0%} over "
              "(under) budget with the same daily shape. Tapered band = +-10% x sqrt(campaign days / days elapsed).\n\n"
            + md_table(["account", "spread", "band", "days into the campaign", "days judged", "false alarms",
                        "overspend caught", "underspend caught"], by_week))


def timing(repeats: int) -> str:
    load_times = []
    rows_loaded = 0
    for _ in range(repeats):
        conn = db.connect()
        t0 = time.perf_counter()
        ch, out = sample.load_sample(conn)
        load_times.append(time.perf_counter() - t0)
        rows_loaded = ch.rows_read + out.rows_read
        conn.close()
    load_med = statistics.median(load_times)

    client = TestClient(create_app(":memory:"))
    acc = sample.HELD_BACK_ACCOUNT
    endpoints = [
        ("GET /api/dashboard (all weeks)", f"/api/dashboard?account={acc}"),
        ("GET /api/dashboard (one channel, one week)", f"/api/dashboard?account={acc}&channel=google_pmax&week=2023-W50"),
        ("GET /api/report.xlsx", f"/api/report.xlsx?account={acc}&week=2023-W50"),
        ("GET /api/ratio-gap", f"/api/ratio-gap?account={acc}"),
    ]
    rows = [["load sample through the importer (wide CSV -> long rows -> SQLite)", repeats,
             f"{load_med * 1000:.1f} ms", f"{rows_loaded / load_med:,.0f} rows/s ({rows_loaded} rows)"]]
    n = max(5, repeats * 4)
    for label, url in endpoints:
        assert client.get(url).status_code == 200
        ts = []
        for _ in range(n):
            t0 = time.perf_counter()
            client.get(url)
            ts.append(time.perf_counter() - t0)
        ts.sort()
        p95 = ts[min(len(ts) - 1, int(round(0.95 * (len(ts) - 1))))]
        rows.append([label, n, f"{statistics.median(ts) * 1000:.1f} ms", f"p95 {p95 * 1000:.1f} ms"])
    env = f"Python {platform.python_version()} on {platform.system()} {platform.machine()}"
    return md_table(["what", "runs", "median", "other"], rows) + f"\n\nMeasured with {env}; timings vary by machine."


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="fewer repeats, do not write bench/results.md")
    args = ap.parse_args()
    conn = db.connect()
    sample.load_sample(conn, hold_back=False)  # full sample for the metric sections
    text = "\n\n".join([
        "# Measured results\n\nProduced by `python bench/measure.py` on the committed sample "
        f"(data/sample/conjura_sample.csv, {conn.execute('SELECT COUNT(*) FROM outcomes_daily').fetchone()[0]} "
        "days across 3 brand time series).",
        "## 1. Import reconciliation\n\nThe sample load holds back one Meta week, as the demo does; the messy export then brings it in, and is imported twice to show that a re-import adds nothing.\n\n" + reconciliation(),
        "## 2. Ratio of sums vs mean of daily ratios\n\n"
        "gap = (mean of daily ratios - ratio of sums) / ratio of sums, over each account's whole sample. "
        "Positive means the shortcut overstates the metric.\n\n" + ratio_gaps(conn),
        "## 3. Withheld channel-week cells (full sample, nothing held back)\n\n" + withheld(conn),
        "## 4. Budget spread back-test\n\n"
        "Completed illustrative monthly campaigns, budget set to what each really spent. From day "
        f"{backtest.FIRST_JUDGED_DAY} on, a false alarm is a day whose pace is outside +-10% of the expected "
        "spend to date although the month ended exactly on budget. Error = |expected - actual share of the total "
        "spent to date|. A method other than the straight line is recommended for a channel only if it cuts "
        "false-alarm days by at least "
        f"{backtest.MIN_GAIN_PP:.0f} points.\n\n" + spread_backtest(),
        "## 5. Timing\n\n" + timing(3 if args.quick else 10),
    ]) + "\n"
    print(text)
    if not args.quick:
        (ROOT / "bench" / "results.md").write_text(text)


if __name__ == "__main__":
    main()
