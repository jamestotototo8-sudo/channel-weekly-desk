# Measured results

Produced by `python bench/measure.py` on the committed sample (data/sample/conjura_sample.csv, 546 days across 3 brand time series).

## 1. Import reconciliation

The sample load holds back one Meta week, as the demo does; the messy export then brings it in, and is imported twice to show that a re-import adds nothing.

| file | kind | read | accepted | rejected | duplicates | money in file | loaded | rejected | duplicate | reconciles |
|---|---|---|---|---|---|---|---|---|---|---|
| conjura_sample.csv (channel rows) | channel | 3506 | 3506 | 0 | 0 | 6,383,228.25 | 6,383,228.25 | 0.00 | 0.00 | yes |
| conjura_sample.csv (outcome rows) | outcomes | 546 | 546 | 0 | 0 | 22,266,543.46 | 22,266,543.46 | 0.00 | 0.00 | yes |
| messy_meta_export.csv | channel | 30 | 10 | 5 | 15 | 279,347.99 | 47,333.17 | 154,380.56 | 77,634.26 | yes |
| messy_meta_export.csv (again) | channel | 30 | 0 | 5 | 25 | 279,347.99 | 0.00 | 154,380.56 | 124,967.43 | yes |

Rejected rows in the messy export, by reason: bad date: 1, clicks above impressions: 1, currency mismatch: 1, negative value: 1, not a number: 1.
Money is spend for channel files and revenue for outcome files, in each account's own currency (the sample mixes USD and GBP accounts, so the first two totals add different currencies and are only useful as a check that the columns balance).

## 2. Ratio of sums vs mean of daily ratios

gap = (mean of daily ratios - ratio of sums) / ratio of sums, over each account's 26 weeks. Positive means the shortcut overstates the metric.

| account | metric | channels | mean absolute gap | largest gap | channel with largest gap |
|---|---|---|---|---|---|
| brand-3340d86d | ctr | 8 | 118.45% | +871.72% | meta_other |
| brand-3340d86d | cpc | 8 | 14.76% | +60.69% | meta_other |
| brand-3340d86d | cpm | 8 | 149.78% | +1166.94% | meta_other |
| brand-3340d86d | blended_cpa | 1 | 5.23% | +5.23% | all paid (blended) |
| brand-3340d86d | blended_roas | 1 | 2.06% | -2.06% | all paid (blended) |
| brand-ac9965a4 | ctr | 8 | 9.39% | +43.64% | google_video |
| brand-ac9965a4 | cpc | 8 | 17.13% | +50.76% | google_video |
| brand-ac9965a4 | cpm | 8 | 18.21% | +116.30% | google_video |
| brand-ac9965a4 | blended_cpa | 1 | 2.31% | +2.31% | all paid (blended) |
| brand-ac9965a4 | blended_roas | 1 | 1.28% | -1.28% | all paid (blended) |
| brand-cea862c0 | ctr | 6 | 17.52% | +89.35% | meta_other |
| brand-cea862c0 | cpc | 6 | 32.93% | +109.22% | meta_instagram |
| brand-cea862c0 | cpm | 6 | 25.30% | +82.54% | meta_other |
| brand-cea862c0 | blended_cpa | 1 | 21.67% | +21.67% | all paid (blended) |
| brand-cea862c0 | blended_roas | 1 | 16.04% | +16.04% | all paid (blended) |

## 3. Withheld channel-week cells (full sample, nothing held back)

| account | metric | channel-week cells | withheld | share | reasons (cells) |
|---|---|---|---|---|---|
| brand-3340d86d | ctr | 200 | 0 | 0.0% | - |
| brand-3340d86d | cpc | 200 | 0 | 0.0% | - |
| brand-3340d86d | cpm | 200 | 0 | 0.0% | - |
| brand-3340d86d | conversion_rate | 200 | 200 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (200) |
| brand-3340d86d | cpa | 200 | 200 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (200) |
| brand-3340d86d | roas | 200 | 200 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (200) |
| brand-ac9965a4 | ctr | 187 | 2 | 1.1% | no impressions recorded (2) |
| brand-ac9965a4 | cpc | 187 | 6 | 3.2% | no clicks recorded (6) |
| brand-ac9965a4 | cpm | 187 | 2 | 1.1% | no impressions recorded (2) |
| brand-ac9965a4 | conversion_rate | 187 | 187 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (187) |
| brand-ac9965a4 | cpa | 187 | 187 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (187) |
| brand-ac9965a4 | roas | 187 | 187 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (187) |
| brand-cea862c0 | ctr | 124 | 0 | 0.0% | - |
| brand-cea862c0 | cpc | 124 | 9 | 7.3% | no clicks recorded (9) |
| brand-cea862c0 | cpm | 124 | 0 | 0.0% | - |
| brand-cea862c0 | conversion_rate | 124 | 124 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (124) |
| brand-cea862c0 | cpa | 124 | 124 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (124) |
| brand-cea862c0 | roas | 124 | 124 | 100.0% | conversions are only recorded for the whole business, not per channel; see the blended figures (124) |

## 4. Budget spread back-test

Completed illustrative monthly campaigns, budget set to what each really spent. From day 7 on, a false alarm is a day whose pace is outside +-10% of the expected spend to date although the month ended exactly on budget. Error = |expected - actual share of the total spent to date|. Weekday-weighted is recommended for a channel only if it cuts false-alarm days by at least 5 points.

Weekday weights of all paid spend over the whole sample (1.000 = an average day):

| account | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| brand-3340d86d | 1.126 | 0.980 | 0.896 | 0.863 | 0.931 | 1.090 | 1.115 |
| brand-ac9965a4 | 1.044 | 1.011 | 0.981 | 0.977 | 0.962 | 0.981 | 1.044 |
| brand-cea862c0 | 0.996 | 0.957 | 0.987 | 0.997 | 0.955 | 1.005 | 1.104 |

| account | method | channels | campaign-days judged | mean error (pp) | false-alarm days | channels where recommended |
|---|---|---|---|---|---|---|
| brand-3340d86d | straight_line | 8 | 735 | 7.33 | 370 (50.3%) | 8 of 8 |
| brand-3340d86d | weekday | 8 | 735 | 7.33 | 364 (49.5%) | 0 of 8 |
| brand-ac9965a4 | straight_line | 8 | 637 | 6.78 | 283 (44.4%) | 8 of 8 |
| brand-ac9965a4 | weekday | 8 | 637 | 6.75 | 288 (45.2%) | 0 of 8 |
| brand-cea862c0 | straight_line | 5 | 369 | 11.91 | 190 (51.5%) | 5 of 5 |
| brand-cea862c0 | weekday | 5 | 369 | 12.02 | 196 (53.1%) | 0 of 5 |

## 5. Timing

| what | runs | median | other |
|---|---|---|---|
| load sample through the importer (wide CSV -> long rows -> SQLite) | 10 | 47.9 ms | 84,645 rows/s (4052 rows) |
| GET /api/dashboard (all weeks) | 40 | 21.0 ms | p95 22.7 ms |
| GET /api/dashboard (one channel, one week) | 40 | 9.7 ms | p95 10.2 ms |
| GET /api/report.xlsx | 40 | 16.2 ms | p95 19.3 ms |
| GET /api/ratio-gap | 40 | 4.8 ms | p95 5.2 ms |

Measured with Python 3.12.14 on Darwin arm64; timings vary by machine.
