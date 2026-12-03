# Measured results

Produced by `python bench/measure.py` on the committed sample (data/sample/conjura_sample.csv, 2597 days across 3 brand time series).

## 1. Import reconciliation

The sample load holds back one Meta week, as the demo does; the messy export then brings it in, and is imported twice to show that a re-import adds nothing.

| file | kind | read | accepted | rejected | duplicates | money in file | loaded | rejected | duplicate | reconciles |
|---|---|---|---|---|---|---|---|---|---|---|
| conjura_sample.csv (channel rows) | channel | 13855 | 13855 | 0 | 0 | 14,528,939.22 | 14,528,939.22 | 0.00 | 0.00 | yes |
| conjura_sample.csv (outcome rows) | outcomes | 2597 | 2597 | 0 | 0 | 52,006,683.16 | 52,006,683.16 | 0.00 | 0.00 | yes |
| messy_meta_export.csv | channel | 30 | 10 | 5 | 15 | 279,347.99 | 47,333.17 | 154,380.56 | 77,634.26 | yes |
| messy_meta_export.csv (again) | channel | 30 | 0 | 5 | 25 | 279,347.99 | 0.00 | 154,380.56 | 124,967.43 | yes |

Rejected rows in the messy export, by reason: bad date: 1, clicks above impressions: 1, currency mismatch: 1, negative value: 1, not a number: 1.
Money is spend for channel files and revenue for outcome files, in each account's own currency (the sample mixes USD and GBP accounts, so the first two totals add different currencies and are only useful as a check that the columns balance).

## 2. Ratio of sums vs mean of daily ratios

gap = (mean of daily ratios - ratio of sums) / ratio of sums, over each account's whole sample. Positive means the shortcut overstates the metric.

| account | metric | channels | mean absolute gap | largest gap | channel with largest gap |
|---|---|---|---|---|---|
| brand-3340d86d | ctr | 8 | 84.11% | +485.51% | meta_other |
| brand-3340d86d | cpc | 8 | 26.64% | +101.60% | google_video |
| brand-3340d86d | cpm | 8 | 182.49% | +1091.35% | meta_other |
| brand-3340d86d | blended_cpa | 1 | 35.75% | +35.75% | all paid (blended) |
| brand-3340d86d | blended_roas | 1 | 1.65% | +1.65% | all paid (blended) |
| brand-ac9965a4 | ctr | 9 | 20.35% | +46.77% | google_video |
| brand-ac9965a4 | cpc | 9 | 14.38% | +46.65% | meta_instagram |
| brand-ac9965a4 | cpm | 9 | 18.72% | +54.34% | meta_instagram |
| brand-ac9965a4 | blended_cpa | 1 | 1.87% | +1.87% | all paid (blended) |
| brand-ac9965a4 | blended_roas | 1 | 6.00% | +6.00% | all paid (blended) |
| brand-cea862c0 | ctr | 6 | 30.52% | +105.67% | google_display |
| brand-cea862c0 | cpc | 6 | 40.23% | +102.99% | meta_instagram |
| brand-cea862c0 | cpm | 6 | 39.28% | -96.28% | google_display |
| brand-cea862c0 | blended_cpa | 1 | 9.82% | +9.82% | all paid (blended) |
| brand-cea862c0 | blended_roas | 1 | 47.95% | +47.95% | all paid (blended) |

## 3. Withheld channel-week cells (full sample, nothing held back)

| account | metric | channel-week cells | withheld | share | reasons (cells) |
|---|---|---|---|---|---|
| brand-3340d86d | ctr | 840 | 3 | 0.4% | no impressions recorded (3) |
| brand-3340d86d | cpc | 840 | 66 | 7.9% | no clicks recorded (66) |
| brand-3340d86d | cpm | 840 | 3 | 0.4% | no impressions recorded (3) |
| brand-3340d86d | conversion_rate | 840 | 840 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (840) |
| brand-3340d86d | cpa | 840 | 840 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (840) |
| brand-3340d86d | roas | 840 | 840 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (840) |
| brand-ac9965a4 | ctr | 762 | 2 | 0.3% | no impressions recorded (2) |
| brand-ac9965a4 | cpc | 762 | 16 | 2.1% | no clicks recorded (16) |
| brand-ac9965a4 | cpm | 762 | 2 | 0.3% | no impressions recorded (2) |
| brand-ac9965a4 | conversion_rate | 762 | 762 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (762) |
| brand-ac9965a4 | cpa | 762 | 762 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (762) |
| brand-ac9965a4 | roas | 762 | 762 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (762) |
| brand-cea862c0 | ctr | 452 | 0 | 0.0% | - |
| brand-cea862c0 | cpc | 452 | 105 | 23.2% | no clicks recorded (105) |
| brand-cea862c0 | cpm | 452 | 0 | 0.0% | - |
| brand-cea862c0 | conversion_rate | 452 | 452 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (452) |
| brand-cea862c0 | cpa | 452 | 452 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (452) |
| brand-cea862c0 | roas | 452 | 452 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (452) |

## 4. Budget spread back-test

Completed illustrative monthly campaigns, budget set to what each really spent. From day 7 on, a false alarm is a day whose pace is outside +-10% of the expected spend to date although the month ended exactly on budget. Error = |expected - actual share of the total spent to date|. A method other than the straight line is recommended for a channel only if it cuts false-alarm days by at least 5 points.

Weekday weights of all paid spend over the whole sample (1.000 = an average day):

| account | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| brand-3340d86d | 1.095 | 0.983 | 0.923 | 0.902 | 0.942 | 1.057 | 1.096 |
| brand-ac9965a4 | 1.017 | 0.991 | 0.977 | 0.988 | 0.984 | 1.000 | 1.043 |
| brand-cea862c0 | 0.997 | 0.964 | 0.969 | 0.974 | 0.983 | 1.020 | 1.092 |

| account | method | channels | campaign-days judged | mean error (pp) | false-alarm days | channels where recommended |
|---|---|---|---|---|---|---|
| brand-3340d86d | straight_line | 8 | 3864 | 8.37 | 1883 (48.7%) | 8 of 8 |
| brand-3340d86d | weekday | 8 | 3864 | 8.35 | 1892 (49.0%) | 0 of 8 |
| brand-3340d86d | last_year | 8 | 3864 | 8.96 | 1985 (51.4%) | 0 of 8 |
| brand-3340d86d | seasonal | 8 | 3864 | 8.56 | 1890 (48.9%) | 0 of 8 |
| brand-ac9965a4 | straight_line | 8 | 3842 | 7.51 | 1624 (42.3%) | 7 of 8 |
| brand-ac9965a4 | weekday | 8 | 3842 | 7.50 | 1630 (42.4%) | 0 of 8 |
| brand-ac9965a4 | last_year | 8 | 3842 | 8.41 | 1845 (48.0%) | 0 of 8 |
| brand-ac9965a4 | seasonal | 8 | 3842 | 7.49 | 1608 (41.9%) | 1 of 8 |
| brand-cea862c0 | straight_line | 5 | 1495 | 5.63 | 453 (30.3%) | 5 of 5 |
| brand-cea862c0 | weekday | 5 | 1495 | 5.67 | 463 (31.0%) | 0 of 5 |
| brand-cea862c0 | last_year | 5 | 1495 | 5.81 | 471 (31.5%) | 0 of 5 |
| brand-cea862c0 | seasonal | 5 | 1495 | 5.54 | 446 (29.8%) | 0 of 5 |

Like for like: only campaigns whose days a year earlier are all in the sample (so the last-year method did not fall back), split by campaign month. Fixed +-10% band. The seasonal rule was chosen after seeing the 2023 peak; the 2022 peak (judged against 2021) was added to the sample afterwards and played no part in choosing it.

| account | method | campaigns | of which Nov-Dec | days judged | false alarms, all months | Nov-Dec 2022 (held out) | Nov-Dec 2023 (rule chosen here) | other months |
|---|---|---|---|---|---|---|---|---|
| brand-3340d86d | straight_line | 71 | 23 | 1689 | 46.1% | 59.1% | 56.0% | 40.6% |
| brand-3340d86d | weekday | 71 | 23 | 1689 | 46.7% | 58.6% | 53.9% | 42.1% |
| brand-3340d86d | last_year | 71 | 23 | 1689 | 52.2% | 61.4% | 56.6% | 49.0% |
| brand-3340d86d | seasonal | 71 | 23 | 1689 | 46.5% | 61.4% | 56.6% | 40.6% |
| brand-ac9965a4 | straight_line | 67 | 19 | 1615 | 39.3% | 68.4% | 52.2% | 32.1% |
| brand-ac9965a4 | weekday | 67 | 19 | 1615 | 39.6% | 67.8% | 53.0% | 32.4% |
| brand-ac9965a4 | last_year | 67 | 19 | 1615 | 53.0% | 62.0% | 50.4% | 52.3% |
| brand-ac9965a4 | seasonal | 67 | 19 | 1615 | 38.3% | 62.0% | 50.4% | 32.1% |
| brand-cea862c0 | straight_line | 18 | 4 | 440 | 21.1% | 28.6% | 32.7% | 18.4% |
| brand-cea862c0 | weekday | 18 | 4 | 440 | 20.9% | 28.6% | 32.7% | 18.1% |
| brand-cea862c0 | last_year | 18 | 4 | 440 | 25.2% | 38.8% | 8.2% | 25.7% |
| brand-cea862c0 | seasonal | 18 | 4 | 440 | 19.5% | 38.8% | 8.2% | 18.4% |

Flag rates by band rule and how far into the campaign the check is made (all channels). Caught = days flagged ahead (behind) in a replay where the campaign ended 20% over (under) budget with the same daily shape. Tapered band = +-10% x sqrt(campaign days / days elapsed).

| account | spread | band | days into the campaign | days judged | false alarms | overspend caught | underspend caught |
|---|---|---|---|---|---|---|---|
| brand-3340d86d | straight_line | fixed | 7-13 | 1106 | 68.7% | 56.5% | 75.2% |
| brand-3340d86d | straight_line | fixed | 14-20 | 1106 | 61.6% | 60.4% | 78.5% |
| brand-3340d86d | straight_line | fixed | 21-27 | 1106 | 38.0% | 70.9% | 90.1% |
| brand-3340d86d | straight_line | fixed | 28 on | 546 | 4.0% | 95.8% | 100.0% |
| brand-3340d86d | straight_line | tapered | 7-13 | 1106 | 52.4% | 44.8% | 62.9% |
| brand-3340d86d | straight_line | tapered | 14-20 | 1106 | 51.7% | 55.3% | 72.9% |
| brand-3340d86d | straight_line | tapered | 21-27 | 1106 | 33.5% | 68.3% | 88.2% |
| brand-3340d86d | straight_line | tapered | 28 on | 546 | 3.8% | 95.2% | 100.0% |
| brand-3340d86d | weekday | fixed | 7-13 | 1106 | 68.9% | 57.1% | 74.9% |
| brand-3340d86d | weekday | fixed | 14-20 | 1106 | 62.6% | 60.3% | 78.2% |
| brand-3340d86d | weekday | fixed | 21-27 | 1106 | 37.6% | 70.7% | 90.2% |
| brand-3340d86d | weekday | fixed | 28 on | 546 | 4.0% | 95.8% | 100.0% |
| brand-3340d86d | weekday | tapered | 7-13 | 1106 | 52.1% | 45.1% | 62.5% |
| brand-3340d86d | weekday | tapered | 14-20 | 1106 | 52.3% | 56.1% | 72.9% |
| brand-3340d86d | weekday | tapered | 21-27 | 1106 | 32.5% | 68.4% | 88.2% |
| brand-3340d86d | weekday | tapered | 28 on | 546 | 3.5% | 95.8% | 100.0% |
| brand-3340d86d | last_year | fixed | 7-13 | 1106 | 72.8% | 57.7% | 69.8% |
| brand-3340d86d | last_year | fixed | 14-20 | 1106 | 63.8% | 64.2% | 73.0% |
| brand-3340d86d | last_year | fixed | 21-27 | 1106 | 40.7% | 75.6% | 84.3% |
| brand-3340d86d | last_year | fixed | 28 on | 546 | 4.4% | 95.8% | 99.6% |
| brand-3340d86d | last_year | tapered | 7-13 | 1106 | 54.8% | 48.8% | 58.0% |
| brand-3340d86d | last_year | tapered | 14-20 | 1106 | 53.8% | 58.5% | 66.6% |
| brand-3340d86d | last_year | tapered | 21-27 | 1106 | 36.4% | 72.6% | 82.2% |
| brand-3340d86d | last_year | tapered | 28 on | 546 | 4.4% | 95.4% | 99.6% |
| brand-3340d86d | seasonal | fixed | 7-13 | 1106 | 69.2% | 57.8% | 72.9% |
| brand-3340d86d | seasonal | fixed | 14-20 | 1106 | 60.8% | 63.3% | 76.0% |
| brand-3340d86d | seasonal | fixed | 21-27 | 1106 | 38.9% | 74.1% | 87.1% |
| brand-3340d86d | seasonal | fixed | 28 on | 546 | 4.2% | 96.0% | 99.6% |
| brand-3340d86d | seasonal | tapered | 7-13 | 1106 | 51.9% | 46.6% | 60.8% |
| brand-3340d86d | seasonal | tapered | 14-20 | 1106 | 51.4% | 58.2% | 71.0% |
| brand-3340d86d | seasonal | tapered | 21-27 | 1106 | 34.4% | 71.3% | 85.0% |
| brand-3340d86d | seasonal | tapered | 28 on | 546 | 4.2% | 95.4% | 99.6% |
| brand-ac9965a4 | straight_line | fixed | 7-13 | 1099 | 65.2% | 58.1% | 76.6% |
| brand-ac9965a4 | straight_line | fixed | 14-20 | 1099 | 53.4% | 66.6% | 81.0% |
| brand-ac9965a4 | straight_line | fixed | 21-27 | 1099 | 28.0% | 80.7% | 90.6% |
| brand-ac9965a4 | straight_line | fixed | 28 on | 545 | 2.2% | 97.8% | 100.0% |
| brand-ac9965a4 | straight_line | tapered | 7-13 | 1099 | 48.5% | 46.9% | 62.3% |
| brand-ac9965a4 | straight_line | tapered | 14-20 | 1099 | 43.9% | 61.1% | 74.7% |
| brand-ac9965a4 | straight_line | tapered | 21-27 | 1099 | 22.9% | 78.4% | 88.4% |
| brand-ac9965a4 | straight_line | tapered | 28 on | 545 | 2.0% | 97.8% | 100.0% |
| brand-ac9965a4 | weekday | fixed | 7-13 | 1099 | 65.9% | 57.8% | 76.7% |
| brand-ac9965a4 | weekday | fixed | 14-20 | 1099 | 53.0% | 66.2% | 80.8% |
| brand-ac9965a4 | weekday | fixed | 21-27 | 1099 | 28.3% | 80.8% | 90.5% |
| brand-ac9965a4 | weekday | fixed | 28 on | 545 | 2.2% | 97.8% | 100.0% |
| brand-ac9965a4 | weekday | tapered | 7-13 | 1099 | 47.8% | 47.0% | 62.8% |
| brand-ac9965a4 | weekday | tapered | 14-20 | 1099 | 43.7% | 60.8% | 74.7% |
| brand-ac9965a4 | weekday | tapered | 21-27 | 1099 | 23.5% | 78.6% | 88.4% |
| brand-ac9965a4 | weekday | tapered | 28 on | 545 | 1.8% | 97.8% | 100.0% |
| brand-ac9965a4 | last_year | fixed | 7-13 | 1099 | 72.2% | 57.2% | 70.2% |
| brand-ac9965a4 | last_year | fixed | 14-20 | 1099 | 60.6% | 64.9% | 74.9% |
| brand-ac9965a4 | last_year | fixed | 21-27 | 1099 | 33.8% | 79.7% | 86.0% |
| brand-ac9965a4 | last_year | fixed | 28 on | 545 | 2.6% | 97.6% | 99.6% |
| brand-ac9965a4 | last_year | tapered | 7-13 | 1099 | 55.4% | 48.5% | 58.6% |
| brand-ac9965a4 | last_year | tapered | 14-20 | 1099 | 52.0% | 60.1% | 69.2% |
| brand-ac9965a4 | last_year | tapered | 21-27 | 1099 | 28.8% | 76.9% | 83.7% |
| brand-ac9965a4 | last_year | tapered | 28 on | 545 | 2.4% | 97.6% | 99.6% |
| brand-ac9965a4 | seasonal | fixed | 7-13 | 1099 | 65.3% | 57.5% | 76.8% |
| brand-ac9965a4 | seasonal | fixed | 14-20 | 1099 | 52.0% | 67.4% | 81.1% |
| brand-ac9965a4 | seasonal | fixed | 21-27 | 1099 | 27.8% | 81.7% | 89.4% |
| brand-ac9965a4 | seasonal | fixed | 28 on | 545 | 2.2% | 97.8% | 100.0% |
| brand-ac9965a4 | seasonal | tapered | 7-13 | 1099 | 48.4% | 45.6% | 63.2% |
| brand-ac9965a4 | seasonal | tapered | 14-20 | 1099 | 43.1% | 61.1% | 75.3% |
| brand-ac9965a4 | seasonal | tapered | 21-27 | 1099 | 23.2% | 79.3% | 87.8% |
| brand-ac9965a4 | seasonal | tapered | 28 on | 545 | 2.0% | 97.8% | 100.0% |
| brand-cea862c0 | straight_line | fixed | 7-13 | 427 | 49.6% | 79.9% | 72.4% |
| brand-cea862c0 | straight_line | fixed | 14-20 | 427 | 36.8% | 86.9% | 80.8% |
| brand-cea862c0 | straight_line | fixed | 21-27 | 427 | 18.5% | 91.8% | 92.3% |
| brand-cea862c0 | straight_line | fixed | 28 on | 214 | 2.3% | 98.6% | 100.0% |
| brand-cea862c0 | straight_line | tapered | 7-13 | 427 | 28.3% | 60.4% | 53.2% |
| brand-cea862c0 | straight_line | tapered | 14-20 | 427 | 26.0% | 81.3% | 71.9% |
| brand-cea862c0 | straight_line | tapered | 21-27 | 427 | 15.0% | 90.4% | 89.7% |
| brand-cea862c0 | straight_line | tapered | 28 on | 214 | 2.3% | 98.6% | 100.0% |
| brand-cea862c0 | weekday | fixed | 7-13 | 427 | 52.5% | 78.9% | 71.2% |
| brand-cea862c0 | weekday | fixed | 14-20 | 427 | 35.8% | 86.7% | 81.3% |
| brand-cea862c0 | weekday | fixed | 21-27 | 427 | 19.2% | 91.8% | 91.8% |
| brand-cea862c0 | weekday | fixed | 28 on | 214 | 1.9% | 98.6% | 100.0% |
| brand-cea862c0 | weekday | tapered | 7-13 | 427 | 29.0% | 61.4% | 53.2% |
| brand-cea862c0 | weekday | tapered | 14-20 | 427 | 26.2% | 81.5% | 71.4% |
| brand-cea862c0 | weekday | tapered | 21-27 | 427 | 15.5% | 90.4% | 89.2% |
| brand-cea862c0 | weekday | tapered | 28 on | 214 | 1.9% | 98.6% | 100.0% |
| brand-cea862c0 | last_year | fixed | 7-13 | 427 | 49.2% | 78.7% | 73.3% |
| brand-cea862c0 | last_year | fixed | 14-20 | 427 | 38.6% | 84.1% | 82.4% |
| brand-cea862c0 | last_year | fixed | 21-27 | 427 | 21.3% | 89.5% | 92.3% |
| brand-cea862c0 | last_year | fixed | 28 on | 214 | 2.3% | 98.1% | 100.0% |
| brand-cea862c0 | last_year | tapered | 7-13 | 427 | 30.2% | 62.5% | 50.8% |
| brand-cea862c0 | last_year | tapered | 14-20 | 427 | 29.0% | 78.5% | 72.8% |
| brand-cea862c0 | last_year | tapered | 21-27 | 427 | 17.1% | 88.3% | 89.5% |
| brand-cea862c0 | last_year | tapered | 28 on | 214 | 2.3% | 98.1% | 100.0% |
| brand-cea862c0 | seasonal | fixed | 7-13 | 427 | 48.7% | 79.2% | 74.0% |
| brand-cea862c0 | seasonal | fixed | 14-20 | 427 | 35.4% | 86.7% | 82.4% |
| brand-cea862c0 | seasonal | fixed | 21-27 | 427 | 19.2% | 91.8% | 92.3% |
| brand-cea862c0 | seasonal | fixed | 28 on | 214 | 2.3% | 98.6% | 100.0% |
| brand-cea862c0 | seasonal | tapered | 7-13 | 427 | 26.7% | 60.9% | 52.9% |
| brand-cea862c0 | seasonal | tapered | 14-20 | 427 | 24.4% | 80.3% | 73.5% |
| brand-cea862c0 | seasonal | tapered | 21-27 | 427 | 15.5% | 90.4% | 89.2% |
| brand-cea862c0 | seasonal | tapered | 28 on | 214 | 2.3% | 98.6% | 100.0% |

## 5. Timing

| what | runs | median | other |
|---|---|---|---|
| load sample through the importer (wide CSV -> long rows -> SQLite) | 10 | 191.1 ms | 86,092 rows/s (16452 rows) |
| GET /api/dashboard (all weeks) | 40 | 76.9 ms | p95 86.0 ms |
| GET /api/dashboard (one channel, one week) | 40 | 31.3 ms | p95 32.6 ms |
| GET /api/report.xlsx | 40 | 58.6 ms | p95 65.8 ms |
| GET /api/ratio-gap | 40 | 17.3 ms | p95 18.4 ms |

Measured with Python 3.12.14 on Darwin arm64; timings vary by machine.
