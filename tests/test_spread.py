"""Budget spread methods on a synthetic, hand-checked fixture.

History: 4 full weeks, Mon 2024-02-05 to Sun 2024-03-03, tiktok spends 100 on each
weekday and 200 on Saturday and Sunday (900 a week).
Weights: weekday average 100, weekend average 200, their sum 900.
    Mon-Fri = 100 / 900 x 7 = 0.7778,  Sat-Sun = 200 / 900 x 7 = 1.5556  (one week sums to 7)
"""
import datetime as dt

import pytest

from desk import backtest, importer, pacing, plan, spread

D = dt.date


def weekend_heavy(first: dt.date, n_days: int) -> dict[dt.date, float]:
    return {first + dt.timedelta(days=i): (200.0 if (first + dt.timedelta(days=i)).weekday() >= 5 else 100.0)
            for i in range(n_days)}


def test_weekday_weights_by_hand():
    w, reason = spread.weekday_weights(weekend_heavy(D(2024, 2, 5), 28))
    assert reason is None
    assert w == pytest.approx([7 / 9] * 5 + [14 / 9] * 2)
    assert sum(w) == pytest.approx(7.0)


def test_weights_use_average_per_weekday_not_total():
    # drop one Tuesday: Tuesdays still average 100, so the weight must not fall
    hist = weekend_heavy(D(2024, 2, 5), 35)
    del hist[D(2024, 2, 6)]
    w, _ = spread.weekday_weights(hist)
    assert w[1] == pytest.approx(7 / 9)


@pytest.mark.parametrize("hist,why", [
    (weekend_heavy(D(2024, 2, 5), 27), "fewer than 4 weeks"),           # 3 Sundays only
    ({D(2024, 2, 5) + dt.timedelta(days=i): 0.0 for i in range(28)}, "no spend"),
])
def test_thin_history_falls_back_to_straight_line(hist, why):
    w, reason = spread.weekday_weights(hist)
    assert w == spread.FLAT and why in reason


def test_expected_spend_by_hand():
    w = spread.by_weekday([7 / 9] * 5 + [14 / 9] * 2)
    mon, sun = D(2024, 3, 4), D(2024, 3, 10)
    # one week, budget 900: Monday gets 900 x 0.7778 / 7 = 100, the weekend 900 x 3.1111 / 7 = 400
    assert spread.expected(900, w, mon, sun, mon, mon) == pytest.approx(100.0)
    assert spread.expected(900, w, mon, sun, D(2024, 3, 9), sun) == pytest.approx(400.0)
    # straight line: Monday = 900 / 7
    assert spread.expected(900, spread.flat, mon, sun, mon, mon) == pytest.approx(900 / 7)
    # days outside the campaign get nothing; the whole campaign gets the whole budget
    assert spread.expected(900, w, mon, sun, D(2024, 3, 11), D(2024, 3, 20)) == 0
    assert spread.expected(900, w, mon, sun, D(2024, 1, 1), D(2024, 12, 31)) == pytest.approx(900.0)


def test_zero_weight_days_fall_back_to_days():
    w = spread.by_weekday([0.0] + [7 / 6] * 6)  # Mondays never spent
    mon = D(2024, 3, 4)
    assert spread.expected(50, w, mon, mon, mon, mon) == 50.0


@pytest.fixture
def two_weeks(conn):
    """History as above, then a campaign Mon 4 March to Sun 17 March, budget 1,800 (two weeks of 900),
    which spends exactly the usual pattern Mon 4 to Fri 8 March: 5 x 100 = 500."""
    lines = ["date,channel,spend,impressions,clicks,currency"]
    for d, s in {**weekend_heavy(D(2024, 2, 5), 28), **weekend_heavy(D(2024, 3, 4), 5)}.items():
        lines.append(f"{d},tiktok,{s:.2f},1000,10,USD")
    importer.import_file(conn, "h.csv", "\n".join(lines).encode(), account="acme")
    cid = plan.create_campaign(conn, account="acme", name="TikTok two weeks", channel="tiktok", budget=1800,
                               start_date="2024-03-04", end_date="2024-03-17", owner="A", status="active")
    return conn, plan.get_campaign(conn, cid)


def test_straight_line_calls_a_normal_week_behind(two_weeks):
    conn, c = two_weeks
    p = pacing.campaign_pacing(conn, c, method="straight_line")
    # 5 of 14 days: 1,800 x 5 / 14 = 642.86 expected; 500 / 642.86 = 77.8% -> behind plan
    assert (p["expected_to_date"], p["pace_pct"], p["flag"]) == (642.86, 77.8, "behind plan")


def test_weekday_method_sees_the_same_week_as_on_pace(two_weeks):
    conn, c = two_weeks
    p = pacing.campaign_pacing(conn, c, method="weekday")
    # 5 weekdays x 0.7778 = 3.8889 of 14 weight: 1,800 x 3.8889 / 14 = 500.00 -> 100%
    assert (p["expected_to_date"], p["pace_pct"], p["flag"]) == (500.0, 100.0, "on pace")
    assert p["method_note"] is None


def test_weekly_budget_follows_the_method_and_still_adds_up(two_weeks):
    conn, _ = two_weeks
    rows = pacing.weekly_spend_vs_budget(conn, "acme", method="weekday")
    budget = {r["week"]: r["budget"] for r in rows}
    # full weeks get 900 under either method; budgets add back to 1,800
    assert (budget["2024-W10"], budget["2024-W11"]) == (900.0, 900.0)
    assert sum(budget.values()) == pytest.approx(1800.0)


def test_unknown_method_is_refused(two_weeks):
    conn, c = two_weeks
    with pytest.raises(ValueError, match="straight_line, weekday, last_year"):
        pacing.campaign_pacing(conn, c, method="monthly")


@pytest.fixture
def completed(two_weeks):
    """Complete the campaign: Sat 9 to Sun 17 March follow the same pattern, so it spends
    900 + 900 = 1,800, exactly its budget."""
    conn, c = two_weeks
    lines = ["date,channel,spend,impressions,clicks,currency"]
    lines += [f"{d},tiktok,{s:.2f},1000,10,USD" for d, s in weekend_heavy(D(2024, 3, 9), 9).items()]
    importer.import_file(conn, "rest.csv", "\n".join(lines).encode(), account="acme")
    plan.change_status(conn, c["id"], "completed")
    return conn


def test_backtest_by_hand(completed):
    rows = {r["method"]: r for r in backtest.compare_methods(completed, "acme")}
    # weekday weights match the real pattern exactly: no error on any judged day
    assert rows["weekday"]["mean_error_pp"] == 0 and rows["weekday"]["false_alarm_days"] == 0
    # straight line, days 7..14 (8 days judged). Actual share after a weekday k days into week 2 is
    # (900 + 100k) / 1,800 and the line says (7 + k) / 14; the gap is k x (1/14 - 1/18) = k x 1.5873 pp.
    # Gaps: Sun 0, Mon..Fri 1..5 units, Sat 2.5 units, Sun 0 -> 17.5 units x 1.5873 / 8 = 3.47 pp
    sl = rows["straight_line"]
    assert (sl["days_judged"], sl["mean_error_pp"]) == (8, 3.47)
    # worst day, Friday: actual 1,400 / 1,800 = 77.8% vs line 12/14 = 85.7% -> pace 90.7%, still on pace
    assert sl["false_alarm_days"] == 0


def test_recommend_needs_a_clear_gain():
    def rows(ch, straight, weekday, last_year):
        return [{"channel": ch, "method": m, "false_alarm_pct": pct}
                for m, pct in (("straight_line", straight), ("weekday", weekday), ("last_year", last_year))]
    # the best method must beat the straight line by 5 points; a tie goes to the straight line
    got = backtest.recommend(rows("tiktok", 60.0, 55.0, 58.0) + rows("meta_other", 24.0, 20.0, 30.0)
                             + rows("google_video", 50.0, 44.0, 38.0) + rows("google_display", 10.0, 10.0, 10.0))
    assert got == {"tiktok": "weekday", "meta_other": "straight_line", "google_video": "last_year",
                   "google_display": "straight_line"}


def test_flag_rates_by_hand(conn):
    """Synthetic: no history (so the weekday and last-year methods fall back to the straight line and
    score the same),
    a 14-day campaign Mon 4 to Sun 17 March that spends 60 a day in week 1 and 140 a day in week 2 (1,400).
    Day k expects k/14 of the total; actual share after day k (k >= 7) is (420 + 140(k-7)) / 1,400.
    Tapered band on day k = 10 x sqrt(14 / k).

        day  actual  expected  pace    tapered band  pace x1.2  pace x0.8
        7    30.0%   50.0%     60.0%   14.14         72.0       48.0
        8    40.0%   57.1%     70.0%   13.23         84.0       56.0
        9    50.0%   64.3%     77.8%   12.47         93.3       62.2
        10   60.0%   71.4%     84.0%   11.83         100.8      67.2
        11   70.0%   78.6%     89.1%   11.28         106.9      71.3
        12   80.0%   85.7%     93.3%   10.80         112.0      74.7
        13   90.0%   92.9%     96.9%   10.38         116.3      77.5
        14   100%    100%      100%    10.00         120.0      80.0

    False alarms in days 7-13: fixed flags days 7-11 (89.1 < 90) = 5; tapered stops at day 10
    (89.1 > 100 - 11.28 = 88.72) = 4.  Overspend (x1.2) caught in days 7-13: days 12 and 13 under both
    (112.0 > 110.80).  Underspend (x0.8) caught on all 7 days under both.  Day 14: no false alarm,
    both misses caught."""
    lines = ["date,channel,spend,impressions,clicks,currency"]
    lines += [f"{D(2024, 3, 4) + dt.timedelta(days=i)},tiktok,{60 if i < 7 else 140}.00,1000,10,USD" for i in range(14)]
    importer.import_file(conn, "ramp.csv", "\n".join(lines).encode(), account="acme")
    cid = plan.create_campaign(conn, account="acme", name="TikTok ramp", channel="tiktok", budget=1400,
                               start_date="2024-03-04", end_date="2024-03-17", owner="A", status="active")
    plan.change_status(conn, cid, "completed")
    got = [(r["method"], r["band_rule"], r["days"], r["days_judged"], r["false_alarm_pct"],
            r["overspend_caught_pct"], r["underspend_caught_pct"]) for r in backtest.flag_rates(conn, "acme")]
    per_method = [("fixed", "7-13", 7, 71.4, 28.6, 100.0), ("fixed", "14-20", 1, 0.0, 100.0, 100.0),
                  ("tapered", "7-13", 7, 57.1, 28.6, 100.0), ("tapered", "14-20", 1, 0.0, 100.0, 100.0)]
    assert got == [(m, *row) for m in spread.METHODS for row in per_method]


def test_pace_band_by_hand():
    assert pacing.pace_band("fixed", 3, 30) == 10.0
    # a quarter of the way in: 10 x sqrt(4) = 20; half way: 10 x sqrt(2) = 14.14; last day: 10
    assert pacing.pace_band("tapered", 7, 28) == pytest.approx(20.0)
    assert pacing.pace_band("tapered", 14, 28) == pytest.approx(14.142, abs=1e-3)
    assert pacing.pace_band("tapered", 28, 28) == pytest.approx(10.0)
    with pytest.raises(ValueError, match="fixed, tapered"):
        pacing.pace_band("loose", 1, 2)


def test_tapered_band_in_campaign_pacing(two_weeks):
    conn, c = two_weeks
    # straight line, day 5 of 14: pace 77.8% (see above). Tapered band 10 x sqrt(14 / 5) = 16.7%,
    # and 77.8 < 100 - 16.7 = 83.3, so it is still behind plan, now with the band shown
    p = pacing.campaign_pacing(conn, c, band_rule="tapered")
    assert (p["pace_pct"], p["band_pct"], p["flag"]) == (77.8, 16.7, "behind plan")
    # a pace of 85% on the same day: behind under the fixed band, on pace under the tapered one
    assert pacing.pace_flag(85.0, pacing.pace_band("fixed", 5, 14)) == "behind plan"
    assert pacing.pace_flag(85.0, pacing.pace_band("tapered", 5, 14)) == "on pace"


# Same days last year. Synthetic: a 28-day campaign Mon 4 March to Sun 31 March 2024; 52 weeks
# earlier is Mon 6 March to Sun 2 April 2023 (364 days back, so Monday lines up with Monday).
# Last year the channel spent 50 a day in its first two weeks and 150 a day in the last two:
# 14 x 50 + 14 x 150 = 2,800.

def ramp_last_year() -> dict[dt.date, float]:
    first = D(2023, 3, 6)
    return {first + dt.timedelta(days=i): (50.0 if i < 14 else 150.0) for i in range(28)}


def test_last_year_profile_by_hand():
    profile, reason = spread.last_year_profile(ramp_last_year(), D(2024, 3, 4), D(2024, 3, 31))
    assert reason is None
    assert (profile(D(2024, 3, 4)), profile(D(2024, 3, 31))) == (50.0, 150.0)
    # budget 4,000: after two weeks last year had spent 700 of 2,800 = 25%, so 1,000 is expected,
    # where the straight line expects half, 2,000
    assert spread.expected(4000, profile, D(2024, 3, 4), D(2024, 3, 31), D(2024, 3, 4), D(2024, 3, 17)) == 1000.0
    # day 21: 700 + 7 x 150 = 1,750 of 2,800 = 62.5% -> 2,500
    assert spread.expected(4000, profile, D(2024, 3, 4), D(2024, 3, 31), D(2024, 3, 4), D(2024, 3, 24)) == 2500.0


@pytest.mark.parametrize("drop,why", [
    (D(2023, 3, 20), "no data for 1 of 28 days 52 weeks earlier"),
    (None, "no spend on the same days"),
])
def test_last_year_falls_back_when_the_year_before_is_missing_or_empty(drop, why):
    hist = ramp_last_year()
    if drop:
        del hist[drop]
    else:
        hist = {d: 0.0 for d in hist}
    profile, reason = spread.last_year_profile(hist, D(2024, 3, 4), D(2024, 3, 31))
    assert profile is spread.flat and why in reason


def test_last_year_method_in_campaign_pacing(conn):
    """Same ramp last year; this year the campaign (budget 4,000) spends 70 a day for 14 days = 980."""
    lines = ["date,channel,spend,impressions,clicks,currency"]
    lines += [f"{d},tiktok,{s:.2f},1000,10,USD" for d, s in ramp_last_year().items()]
    lines += [f"{D(2024, 3, 4) + dt.timedelta(days=i)},tiktok,70.00,1000,10,USD" for i in range(14)]
    importer.import_file(conn, "ly.csv", "\n".join(lines).encode(), account="acme")
    cid = plan.create_campaign(conn, account="acme", name="TikTok March", channel="tiktok", budget=4000,
                               start_date="2024-03-04", end_date="2024-03-31", owner="A", status="active")
    c = plan.get_campaign(conn, cid)
    ly = pacing.campaign_pacing(conn, c, as_of=D(2024, 3, 17), method="last_year")
    # 980 / 1,000 = 98% -> on pace; the straight line expects 2,000 and calls it 49%, behind plan
    assert (ly["expected_to_date"], ly["pace_pct"], ly["flag"], ly["method_note"]) == (1000.0, 98.0, "on pace", None)
    sl = pacing.campaign_pacing(conn, c, as_of=D(2024, 3, 17))
    assert (sl["expected_to_date"], sl["pace_pct"], sl["flag"]) == (2000.0, 49.0, "behind plan")
    # the seasonal method uses last year's shape only in November and December: March is a straight line
    se = pacing.campaign_pacing(conn, c, as_of=D(2024, 3, 17), method="seasonal")
    assert (se["expected_to_date"], se["flag"], se["method_note"]) == (2000.0, "behind plan", None)
    # weekly budgets follow last year's shape and still add up: 500, 500, 1,500, 1,500
    weeks = {r["week"]: r["budget"] for r in pacing.weekly_spend_vs_budget(conn, "acme", method="last_year")
             if r["week"].startswith("2024")}
    assert weeks == {"2024-W10": 500.0, "2024-W11": 500.0, "2024-W12": 1500.0, "2024-W13": 1500.0}


# Black Friday is the day after the fourth Thursday of November: 25 Nov 2022, 24 Nov 2023,
# 29 Nov 2024 (calendar checked by hand). 2023 -> 2022 is 364 days, 2024 -> 2023 is 371.

def test_black_friday_dates():
    assert [spread.black_friday(y) for y in (2022, 2023, 2024)] == [D(2022, 11, 25), D(2023, 11, 24),
                                                                     D(2024, 11, 29)]


@pytest.mark.parametrize("start,end,days_back", [
    (D(2024, 3, 4), D(2024, 3, 31), 364),     # no Black Friday in the campaign: 52 weeks
    (D(2023, 11, 1), D(2023, 11, 30), 364),   # 24 Nov 2023 - 364 = 25 Nov 2022, already aligned
    (D(2024, 11, 1), D(2024, 11, 30), 371),   # 29 Nov 2024 - 364 = 1 Dec 2023, a week off: 53 weeks
    (D(2024, 11, 1), D(2024, 11, 28), 364),   # ends the day before Black Friday
])
def test_year_ago_shift_lines_up_black_friday(start, end, days_back):
    assert spread.year_ago_shift(start, end).days == days_back


def test_last_year_profile_reads_last_years_black_friday():
    """Synthetic: November 2024 campaign; 53 weeks earlier is 27 Oct to 25 Nov 2023, flat 100 a day
    except Black Friday 2023 at 1,000. Total 29 x 100 + 1,000 = 3,900."""
    first = D(2023, 10, 27)
    hist = {first + dt.timedelta(days=i): 100.0 for i in range(30)}
    hist[D(2023, 11, 24)] = 1000.0
    profile, reason = spread.last_year_profile(hist, D(2024, 11, 1), D(2024, 11, 30))
    assert reason is None and profile(D(2024, 11, 29)) == 1000.0
    # budget 3,900 up to Thursday 28 Nov 2024 (28 days at 100): 2,800 expected; Black Friday adds 1,000
    start, end = D(2024, 11, 1), D(2024, 11, 30)
    assert spread.expected(3900, profile, start, end, start, D(2024, 11, 28)) == 2800.0
    assert spread.expected(3900, profile, start, end, start, D(2024, 11, 29)) == 3800.0
    # with the plain 52-week shift the peak would have landed on Friday 22 Nov 2024 instead,
    # (29 Nov 2024 - 364 = 1 Dec 2023). A missing earlier day is reported with the 53-week shift:
    _, missing = spread.last_year_profile({d: s for d, s in hist.items() if d != D(2023, 10, 27)},
                                          D(2024, 11, 1), D(2024, 11, 30))
    assert "53 weeks earlier" in missing


def test_in_peak():
    assert spread.in_peak(D(2024, 11, 1), D(2024, 11, 30))
    assert spread.in_peak(D(2024, 10, 15), D(2024, 11, 1))      # one day in November is enough
    assert spread.in_peak(D(2024, 12, 20), D(2025, 1, 10))
    assert not spread.in_peak(D(2024, 1, 1), D(2024, 10, 31))


def test_seasonal_method_follows_last_year_in_november(conn):
    """The Black Friday history above in the database; a November 2024 campaign, budget 3,900, that
    has spent 2,800 by Thursday 28 November. Seasonal = last year's shape here: 2,800 expected, 100%.
    The straight line expects 3,900 x 28 / 30 = 3,640 and calls 2,800 = 76.9% behind plan."""
    first = D(2023, 10, 27)
    lines = ["date,channel,spend,impressions,clicks,currency"]
    lines += [f"{first + dt.timedelta(days=i)},tiktok,{1000 if first + dt.timedelta(days=i) == D(2023, 11, 24) else 100}.00,"
              "1000,10,USD" for i in range(30)]
    lines += [f"{D(2024, 11, 1) + dt.timedelta(days=i)},tiktok,100.00,1000,10,USD" for i in range(28)]
    importer.import_file(conn, "bf.csv", "\n".join(lines).encode(), account="acme")
    cid = plan.create_campaign(conn, account="acme", name="TikTok November", channel="tiktok", budget=3900,
                               start_date="2024-11-01", end_date="2024-11-30", owner="A", status="active")
    c = plan.get_campaign(conn, cid)
    se = pacing.campaign_pacing(conn, c, as_of=D(2024, 11, 28), method="seasonal")
    assert (se["expected_to_date"], se["pace_pct"], se["flag"], se["method_note"]) == (2800.0, 100.0, "on pace", None)
    sl = pacing.campaign_pacing(conn, c, as_of=D(2024, 11, 28))
    assert (sl["expected_to_date"], sl["pace_pct"], sl["flag"]) == (3640.0, 76.9, "behind plan")
