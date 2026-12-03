# Measured results

Produced by `python bench/measure.py` on the committed sample (data/sample/conjura_sample.csv, 2184 days across 3 brand time series).

## 1. Import reconciliation

The sample load holds back one Meta week, as the demo does; the messy export then brings it in, and is imported twice to show that a re-import adds nothing.

| file | kind | read | accepted | rejected | duplicates | money in file | loaded | rejected | duplicate | reconciles |
|---|---|---|---|---|---|---|---|---|---|---|
| conjura_sample.csv (channel rows) | channel | 12217 | 12217 | 0 | 0 | 13,355,530.42 | 13,355,530.42 | 0.00 | 0.00 | yes |
| conjura_sample.csv (outcome rows) | outcomes | 2184 | 2184 | 0 | 0 | 48,159,303.45 | 48,159,303.45 | 0.00 | 0.00 | yes |
| messy_meta_export.csv | channel | 30 | 10 | 5 | 15 | 279,347.99 | 47,333.17 | 154,380.56 | 77,634.26 | yes |
| messy_meta_export.csv (again) | channel | 30 | 0 | 5 | 25 | 279,347.99 | 0.00 | 154,380.56 | 124,967.43 | yes |

Rejected rows in the messy export, by reason: bad date: 1, clicks above impressions: 1, currency mismatch: 1, negative value: 1, not a number: 1.
Money is spend for channel files and revenue for outcome files, in each account's own currency (the sample mixes USD and GBP accounts, so the first two totals add different currencies and are only useful as a check that the columns balance).

## 2. Ratio of sums vs mean of daily ratios

gap = (mean of daily ratios - ratio of sums) / ratio of sums, over each account's 104 weeks. Positive means the shortcut overstates the metric.

| account | metric | channels | mean absolute gap | largest gap | channel with largest gap |
|---|---|---|---|---|---|
| brand-3340d86d | ctr | 8 | 87.43% | +547.43% | meta_other |
| brand-3340d86d | cpc | 8 | 25.52% | +93.84% | google_video |
| brand-3340d86d | cpm | 8 | 162.69% | +1134.37% | meta_other |
| brand-3340d86d | blended_cpa | 1 | 29.79% | +29.79% | all paid (blended) |
| brand-3340d86d | blended_roas | 1 | 1.57% | -1.57% | all paid (blended) |
| brand-ac9965a4 | ctr | 9 | 19.32% | +49.34% | google_video |
| brand-ac9965a4 | cpc | 9 | 19.92% | +46.65% | meta_instagram |
| brand-ac9965a4 | cpm | 9 | 26.89% | +83.51% | google_video |
| brand-ac9965a4 | blended_cpa | 1 | 1.47% | +1.47% | all paid (blended) |
| brand-ac9965a4 | blended_roas | 1 | 5.56% | +5.56% | all paid (blended) |
| brand-cea862c0 | ctr | 6 | 45.61% | +184.07% | google_display |
| brand-cea862c0 | cpc | 6 | 38.64% | +102.99% | meta_instagram |
| brand-cea862c0 | cpm | 6 | 40.60% | -93.00% | google_display |
| brand-cea862c0 | blended_cpa | 1 | 13.52% | +13.52% | all paid (blended) |
| brand-cea862c0 | blended_roas | 1 | 49.02% | +49.02% | all paid (blended) |

## 3. Withheld channel-week cells (full sample, nothing held back)

| account | metric | channel-week cells | withheld | share | reasons (cells) |
|---|---|---|---|---|---|
| brand-3340d86d | ctr | 721 | 1 | 0.1% | no impressions recorded (1) |
| brand-3340d86d | cpc | 721 | 47 | 6.5% | no clicks recorded (47) |
| brand-3340d86d | cpm | 721 | 1 | 0.1% | no impressions recorded (1) |
| brand-3340d86d | conversion_rate | 721 | 721 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (721) |
| brand-3340d86d | cpa | 721 | 721 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (721) |
| brand-3340d86d | roas | 721 | 721 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (721) |
| brand-ac9965a4 | ctr | 704 | 2 | 0.3% | no impressions recorded (2) |
| brand-ac9965a4 | cpc | 704 | 16 | 2.3% | no clicks recorded (16) |
| brand-ac9965a4 | cpm | 704 | 2 | 0.3% | no impressions recorded (2) |
| brand-ac9965a4 | conversion_rate | 704 | 704 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (704) |
| brand-ac9965a4 | cpa | 704 | 704 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (704) |
| brand-ac9965a4 | roas | 704 | 704 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (704) |
| brand-cea862c0 | ctr | 372 | 0 | 0.0% | - |
| brand-cea862c0 | cpc | 372 | 62 | 16.7% | no clicks recorded (62) |
| brand-cea862c0 | cpm | 372 | 0 | 0.0% | - |
| brand-cea862c0 | conversion_rate | 372 | 372 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (372) |
| brand-cea862c0 | cpa | 372 | 372 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (372) |
| brand-cea862c0 | roas | 372 | 372 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (372) |

## 4. Budget spread back-test

Completed illustrative monthly campaigns, budget set to what each really spent. From day 7 on, a false alarm is a day whose pace is outside +-10% of the expected spend to date although the month ended exactly on budget. Error = |expected - actual share of the total spent to date|. A method other than the straight line is recommended for a channel only if it cuts false-alarm days by at least 5 points.

Weekday weights of all paid spend over the whole sample (1.000 = an average day):

| account | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| brand-3340d86d | 1.096 | 0.984 | 0.923 | 0.901 | 0.941 | 1.059 | 1.097 |
| brand-ac9965a4 | 1.020 | 0.996 | 0.980 | 0.988 | 0.981 | 0.994 | 1.040 |
| brand-cea862c0 | 1.003 | 0.972 | 0.976 | 0.993 | 0.977 | 1.003 | 1.077 |

| account | method | channels | campaign-days judged | mean error (pp) | false-alarm days | channels where recommended |
|---|---|---|---|---|---|---|
| brand-3340d86d | straight_line | 8 | 3331 | 7.61 | 1547 (46.4%) | 8 of 8 |
| brand-3340d86d | weekday | 8 | 3331 | 7.60 | 1559 (46.8%) | 0 of 8 |
| brand-3340d86d | last_year | 8 | 3331 | 8.20 | 1609 (48.3%) | 0 of 8 |
| brand-3340d86d | seasonal | 8 | 3331 | 7.89 | 1549 (46.5%) | 0 of 8 |
| brand-ac9965a4 | straight_line | 8 | 3482 | 7.70 | 1494 (42.9%) | 7 of 8 |
| brand-ac9965a4 | weekday | 8 | 3482 | 7.69 | 1499 (43.0%) | 0 of 8 |
| brand-ac9965a4 | last_year | 8 | 3482 | 8.58 | 1710 (49.1%) | 0 of 8 |
| brand-ac9965a4 | seasonal | 8 | 3482 | 7.67 | 1489 (42.8%) | 1 of 8 |
| brand-cea862c0 | straight_line | 5 | 1325 | 6.09 | 435 (32.8%) | 5 of 5 |
| brand-cea862c0 | weekday | 5 | 1325 | 6.13 | 444 (33.5%) | 0 of 5 |
| brand-cea862c0 | last_year | 5 | 1325 | 6.15 | 430 (32.5%) | 0 of 5 |
| brand-cea862c0 | seasonal | 5 | 1325 | 5.99 | 423 (31.9%) | 0 of 5 |

Like for like: only campaigns whose days a year earlier are all in the sample (so the last-year method did not fall back), split by campaign month. Fixed +-10% band.

| account | method | campaigns | days judged | false alarms, all months | November and December | other months |
|---|---|---|---|---|---|---|
| brand-3340d86d | straight_line | 58 | 1369 | 44.8% | 56.0% | 41.0% |
| brand-3340d86d | weekday | 58 | 1369 | 45.5% | 53.9% | 42.7% |
| brand-3340d86d | last_year | 58 | 1369 | 49.3% | 56.6% | 46.9% |
| brand-3340d86d | seasonal | 58 | 1369 | 44.9% | 56.6% | 41.0% |
| brand-ac9965a4 | straight_line | 56 | 1369 | 36.4% | 52.2% | 32.6% |
| brand-ac9965a4 | weekday | 56 | 1369 | 36.8% | 53.0% | 32.8% |
| brand-ac9965a4 | last_year | 56 | 1369 | 52.2% | 50.4% | 52.7% |
| brand-ac9965a4 | seasonal | 56 | 1369 | 36.1% | 50.4% | 32.6% |
| brand-cea862c0 | straight_line | 12 | 295 | 17.6% | 32.7% | 14.6% |
| brand-cea862c0 | weekday | 12 | 295 | 17.3% | 32.7% | 14.2% |
| brand-cea862c0 | last_year | 12 | 295 | 15.9% | 8.2% | 17.5% |
| brand-cea862c0 | seasonal | 12 | 295 | 13.6% | 8.2% | 14.6% |

Flag rates by band rule and how far into the campaign the check is made (all channels). Caught = days flagged ahead (behind) in a replay where the campaign ended 20% over (under) budget with the same daily shape. Tapered band = +-10% x sqrt(campaign days / days elapsed).

| account | spread | band | days into the campaign | days judged | false alarms | overspend caught | underspend caught |
|---|---|---|---|---|---|---|---|
| brand-3340d86d | straight_line | fixed | 7-13 | 952 | 66.1% | 58.0% | 76.3% |
| brand-3340d86d | straight_line | fixed | 14-20 | 952 | 59.3% | 62.0% | 79.3% |
| brand-3340d86d | straight_line | fixed | 21-27 | 952 | 35.3% | 71.8% | 91.8% |
| brand-3340d86d | straight_line | fixed | 28 on | 475 | 3.6% | 95.6% | 100.0% |
| brand-3340d86d | straight_line | tapered | 7-13 | 952 | 49.5% | 44.4% | 63.1% |
| brand-3340d86d | straight_line | tapered | 14-20 | 952 | 49.6% | 56.7% | 73.5% |
| brand-3340d86d | straight_line | tapered | 21-27 | 952 | 30.9% | 69.3% | 89.6% |
| brand-3340d86d | straight_line | tapered | 28 on | 475 | 3.4% | 94.9% | 100.0% |
| brand-3340d86d | weekday | fixed | 7-13 | 952 | 66.3% | 58.4% | 75.9% |
| brand-3340d86d | weekday | fixed | 14-20 | 952 | 60.4% | 61.4% | 79.2% |
| brand-3340d86d | weekday | fixed | 21-27 | 952 | 35.3% | 71.5% | 91.9% |
| brand-3340d86d | weekday | fixed | 28 on | 475 | 3.6% | 95.6% | 100.0% |
| brand-3340d86d | weekday | tapered | 7-13 | 952 | 49.2% | 44.9% | 63.1% |
| brand-3340d86d | weekday | tapered | 14-20 | 952 | 50.0% | 57.6% | 73.6% |
| brand-3340d86d | weekday | tapered | 21-27 | 952 | 30.0% | 69.4% | 89.7% |
| brand-3340d86d | weekday | tapered | 28 on | 475 | 3.4% | 95.6% | 100.0% |
| brand-3340d86d | last_year | fixed | 7-13 | 952 | 69.2% | 58.7% | 72.2% |
| brand-3340d86d | last_year | fixed | 14-20 | 952 | 60.6% | 65.7% | 75.2% |
| brand-3340d86d | last_year | fixed | 21-27 | 952 | 37.3% | 76.5% | 86.9% |
| brand-3340d86d | last_year | fixed | 28 on | 475 | 3.8% | 95.2% | 100.0% |
| brand-3340d86d | last_year | tapered | 7-13 | 952 | 50.3% | 47.3% | 59.8% |
| brand-3340d86d | last_year | tapered | 14-20 | 952 | 50.4% | 59.3% | 68.4% |
| brand-3340d86d | last_year | tapered | 21-27 | 952 | 33.2% | 73.7% | 84.5% |
| brand-3340d86d | last_year | tapered | 28 on | 475 | 3.6% | 94.7% | 100.0% |
| brand-3340d86d | seasonal | fixed | 7-13 | 952 | 66.4% | 59.0% | 74.4% |
| brand-3340d86d | seasonal | fixed | 14-20 | 952 | 58.6% | 64.6% | 77.1% |
| brand-3340d86d | seasonal | fixed | 21-27 | 952 | 35.9% | 74.7% | 89.5% |
| brand-3340d86d | seasonal | fixed | 28 on | 475 | 3.6% | 95.4% | 100.0% |
| brand-3340d86d | seasonal | tapered | 7-13 | 952 | 48.2% | 45.6% | 61.6% |
| brand-3340d86d | seasonal | tapered | 14-20 | 952 | 49.2% | 59.1% | 71.7% |
| brand-3340d86d | seasonal | tapered | 21-27 | 952 | 31.6% | 72.3% | 87.0% |
| brand-3340d86d | seasonal | tapered | 28 on | 475 | 3.4% | 94.7% | 100.0% |
| brand-ac9965a4 | straight_line | fixed | 7-13 | 994 | 66.7% | 56.7% | 76.7% |
| brand-ac9965a4 | straight_line | fixed | 14-20 | 994 | 53.8% | 66.4% | 81.3% |
| brand-ac9965a4 | straight_line | fixed | 21-27 | 994 | 28.6% | 79.6% | 90.9% |
| brand-ac9965a4 | straight_line | fixed | 28 on | 500 | 2.4% | 97.6% | 100.0% |
| brand-ac9965a4 | straight_line | tapered | 7-13 | 994 | 49.6% | 45.9% | 62.4% |
| brand-ac9965a4 | straight_line | tapered | 14-20 | 994 | 44.0% | 60.9% | 74.4% |
| brand-ac9965a4 | straight_line | tapered | 21-27 | 994 | 23.7% | 77.4% | 89.0% |
| brand-ac9965a4 | straight_line | tapered | 28 on | 500 | 2.2% | 97.6% | 100.0% |
| brand-ac9965a4 | weekday | fixed | 7-13 | 994 | 67.3% | 56.3% | 76.8% |
| brand-ac9965a4 | weekday | fixed | 14-20 | 994 | 53.4% | 66.0% | 81.1% |
| brand-ac9965a4 | weekday | fixed | 21-27 | 994 | 28.9% | 79.7% | 91.0% |
| brand-ac9965a4 | weekday | fixed | 28 on | 500 | 2.4% | 97.6% | 100.0% |
| brand-ac9965a4 | weekday | tapered | 7-13 | 994 | 48.8% | 46.2% | 62.9% |
| brand-ac9965a4 | weekday | tapered | 14-20 | 994 | 43.8% | 60.8% | 74.4% |
| brand-ac9965a4 | weekday | tapered | 21-27 | 994 | 24.4% | 77.5% | 88.9% |
| brand-ac9965a4 | weekday | tapered | 28 on | 500 | 2.0% | 97.6% | 100.0% |
| brand-ac9965a4 | last_year | fixed | 7-13 | 994 | 74.2% | 55.6% | 69.6% |
| brand-ac9965a4 | last_year | fixed | 14-20 | 994 | 61.7% | 64.4% | 74.8% |
| brand-ac9965a4 | last_year | fixed | 21-27 | 994 | 34.8% | 78.4% | 86.7% |
| brand-ac9965a4 | last_year | fixed | 28 on | 500 | 2.6% | 97.4% | 99.6% |
| brand-ac9965a4 | last_year | tapered | 7-13 | 994 | 56.9% | 47.1% | 58.9% |
| brand-ac9965a4 | last_year | tapered | 14-20 | 994 | 52.5% | 59.3% | 68.5% |
| brand-ac9965a4 | last_year | tapered | 21-27 | 994 | 29.7% | 75.7% | 84.3% |
| brand-ac9965a4 | last_year | tapered | 28 on | 500 | 2.4% | 97.4% | 99.6% |
| brand-ac9965a4 | seasonal | fixed | 7-13 | 994 | 67.4% | 55.2% | 77.0% |
| brand-ac9965a4 | seasonal | fixed | 14-20 | 994 | 52.9% | 66.5% | 81.7% |
| brand-ac9965a4 | seasonal | fixed | 21-27 | 994 | 28.4% | 80.0% | 90.7% |
| brand-ac9965a4 | seasonal | fixed | 28 on | 500 | 2.2% | 97.6% | 100.0% |
| brand-ac9965a4 | seasonal | tapered | 7-13 | 994 | 49.9% | 43.8% | 64.1% |
| brand-ac9965a4 | seasonal | tapered | 14-20 | 994 | 43.5% | 60.1% | 75.4% |
| brand-ac9965a4 | seasonal | tapered | 21-27 | 994 | 23.8% | 77.6% | 89.1% |
| brand-ac9965a4 | seasonal | tapered | 28 on | 500 | 2.0% | 97.6% | 100.0% |
| brand-cea862c0 | straight_line | fixed | 7-13 | 378 | 53.7% | 77.8% | 69.8% |
| brand-cea862c0 | straight_line | fixed | 14-20 | 378 | 40.7% | 85.2% | 78.8% |
| brand-cea862c0 | straight_line | fixed | 21-27 | 378 | 19.3% | 90.7% | 92.6% |
| brand-cea862c0 | straight_line | fixed | 28 on | 191 | 2.6% | 98.4% | 100.0% |
| brand-cea862c0 | straight_line | tapered | 7-13 | 378 | 32.0% | 58.7% | 52.9% |
| brand-cea862c0 | straight_line | tapered | 14-20 | 378 | 28.8% | 78.8% | 70.1% |
| brand-cea862c0 | straight_line | tapered | 21-27 | 378 | 15.3% | 89.2% | 89.9% |
| brand-cea862c0 | straight_line | tapered | 28 on | 191 | 2.6% | 98.4% | 100.0% |
| brand-cea862c0 | weekday | fixed | 7-13 | 378 | 56.6% | 76.7% | 68.3% |
| brand-cea862c0 | weekday | fixed | 14-20 | 378 | 39.7% | 84.9% | 79.4% |
| brand-cea862c0 | weekday | fixed | 21-27 | 378 | 20.1% | 90.7% | 92.1% |
| brand-cea862c0 | weekday | fixed | 28 on | 191 | 2.1% | 98.4% | 100.0% |
| brand-cea862c0 | weekday | tapered | 7-13 | 378 | 32.8% | 59.8% | 52.4% |
| brand-cea862c0 | weekday | tapered | 14-20 | 378 | 29.1% | 79.1% | 69.6% |
| brand-cea862c0 | weekday | tapered | 21-27 | 378 | 15.9% | 89.2% | 89.4% |
| brand-cea862c0 | weekday | tapered | 28 on | 191 | 2.1% | 98.4% | 100.0% |
| brand-cea862c0 | last_year | fixed | 7-13 | 378 | 51.6% | 76.7% | 71.7% |
| brand-cea862c0 | last_year | fixed | 14-20 | 378 | 40.5% | 83.6% | 80.4% |
| brand-cea862c0 | last_year | fixed | 21-27 | 378 | 20.4% | 89.9% | 92.6% |
| brand-cea862c0 | last_year | fixed | 28 on | 191 | 2.6% | 97.9% | 100.0% |
| brand-cea862c0 | last_year | tapered | 7-13 | 378 | 33.6% | 61.9% | 50.5% |
| brand-cea862c0 | last_year | tapered | 14-20 | 378 | 30.4% | 78.6% | 71.7% |
| brand-cea862c0 | last_year | tapered | 21-27 | 378 | 16.1% | 88.9% | 89.7% |
| brand-cea862c0 | last_year | tapered | 28 on | 191 | 2.6% | 97.9% | 100.0% |
| brand-cea862c0 | seasonal | fixed | 7-13 | 378 | 52.1% | 77.8% | 71.7% |
| brand-cea862c0 | seasonal | fixed | 14-20 | 378 | 38.9% | 85.2% | 80.7% |
| brand-cea862c0 | seasonal | fixed | 21-27 | 378 | 19.6% | 90.7% | 92.6% |
| brand-cea862c0 | seasonal | fixed | 28 on | 191 | 2.6% | 98.4% | 100.0% |
| brand-cea862c0 | seasonal | tapered | 7-13 | 378 | 30.2% | 59.0% | 52.9% |
| brand-cea862c0 | seasonal | tapered | 14-20 | 378 | 27.0% | 78.3% | 72.0% |
| brand-cea862c0 | seasonal | tapered | 21-27 | 378 | 15.6% | 89.2% | 89.7% |
| brand-cea862c0 | seasonal | tapered | 28 on | 191 | 2.6% | 98.4% | 100.0% |

## 5. Timing

| what | runs | median | other |
|---|---|---|---|
| load sample through the importer (wide CSV -> long rows -> SQLite) | 10 | 170.8 ms | 84,308 rows/s (14401 rows) |
| GET /api/dashboard (all weeks) | 40 | 69.1 ms | p95 76.4 ms |
| GET /api/dashboard (one channel, one week) | 40 | 30.3 ms | p95 32.1 ms |
| GET /api/report.xlsx | 40 | 54.0 ms | p95 60.9 ms |
| GET /api/ratio-gap | 40 | 15.0 ms | p95 21.8 ms |

Measured with Python 3.12.14 on Darwin arm64; timings vary by machine.
