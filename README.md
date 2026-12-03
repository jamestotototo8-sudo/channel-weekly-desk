# channel-weekly-desk

A marketing campaign tracker for the weekly reporting routine: plan campaigns by channel,
import spend exports from ad platforms (CSV, Google Sheets or Excel), check that the import
reconciles, and read spend vs budget, CTR, CPC, CPM, conversion rate, CPA and ROAS by channel
and ISO week on one dashboard page. It builds UTM links for the planned campaigns and exports
a weekly report to CSV and .xlsx.

It runs on real, public, anonymised data: three brands from the Conjura Multi-Region Marketing
Mix Modelling dataset on figshare (CC BY 4.0). See [docs/DATA.md](docs/DATA.md).

![Dashboard on the real sample: spend vs budget, weekly CTR and CPM by channel, funnel, blended ROAS and the channel table with CPA and ROAS marked not computable](docs/dashboard.png)

## Problem

An analyst gets the plan in one sheet and the results as exports from several ad platforms.
Each week they have to say what was planned, what was spent, what each channel delivered and
which numbers can be trusted. Hand-built sheets go wrong in a few predictable ways:

- **Averaging ratios.** Averaging daily CTRs or CPAs gives a quiet day as much weight as a busy one.
- **Double-counting.** Re-importing last week's export, or an export that overlaps the previous one, adds the spend twice.
- **Mixing currencies** from accounts billed in different currencies.
- **Showing channel CPA or ROAS when purchases were only recorded for the whole business.**
  The public dataset used here has exactly that shape: spend, clicks and impressions per channel,
  but purchases and revenue only per brand.

## Approach

- Every ratio is computed as **sum of numerator / sum of denominator** for the period.
- Every metric states the data it needs. If the data is not there, the metric is shown as
  **not computable, with the reason**, never as 0. With this dataset, channel conversion rate,
  CPA and ROAS are withheld and only **blended** figures (all paid spend against all purchases
  and revenue) are shown, labelled as such.
- Pacing needs an expected spend to date. Two methods: a straight line, and weekday weights
  learned from the channel's previous 8 weeks. A back-test on completed campaigns shows, per
  channel, whether the weekday method earns its extra complexity. The on-pace band is either a
  fixed +-10% or a tapered band that is wider early; the back-test weighs false alarms against
  real over- and underspends caught.
- The weekly report compares with the week before or with the trailing 4-week average.
- The importer previews a file before loading it, maps the file's columns, rejects bad rows with a reason, treats an identical
  re-imported row as a duplicate, refuses a row that would silently overwrite a loaded day with
  different values, and checks that **money in the file = loaded + rejected + duplicate**.
- Plan rules: one live campaign per account and channel at a time (spend is reported per channel,
  so overlapping campaigns would both claim it), lowercase unique UTM campaign values, fixed
  status transitions, and edits limited by status (a live campaign's budget cannot drop below
  its spend), each logged with who, when and why.
- Demo budgets are **illustrative**: each month's budget is the previous 28 days' average daily
  spend times the days in the month. They are labelled that way everywhere. They are not real plans.

Definitions and worked examples are in [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Architecture

```mermaid
flowchart LR
    F[scripts/fetch_data.py<br>figshare API + md5 check] --> S[(data/sample/<br>conjura_sample.csv)]
    S --> C[desk/conjura.py<br>wide -> long rows]
    U[Upload: CSV / .xlsx<br>platform export] --> I
    C --> I[desk/importer.py<br>map, validate, dedupe,<br>reconcile]
    I --> DB[(SQLite<br>desk/db.py)]
    P[desk/plan.py<br>campaigns, status rules] --> DB
    DB --> M[desk/metrics.py<br>ratio of sums +<br>data requirements]
    M --> A[desk/analytics.py<br>channel x week tables]
    DB --> SP[desk/spread.py<br>straight line or<br>weekday weights]
    SP --> PA[desk/pacing.py<br>spend vs budget, ISO weeks]
    SP --> BT[desk/backtest.py<br>compare spread methods]
    A --> FU[desk/funnel.py]
    A --> R[desk/report.py<br>weekly report, CSV, .xlsx,<br>printable page]
    PA --> R
    DB --> UT[desk/utm.py<br>link builder + checker]
    A & PA & BT & FU & R & UT --> API[desk/api.py<br>FastAPI]
    API --> PG[desk/static<br>one page, plain JS,<br>vendored ECharts]
```

| Module | One job |
|---|---|
| `scripts/fetch_data.py` | download the figshare files, verify md5, cut the committed sample |
| `desk/conjura.py` | turn the dataset's wide rows into channel rows and business outcome rows |
| `desk/importer.py` | read CSV/.xlsx, map columns, validate, detect duplicates and overlaps, reconcile, preview, undo |
| `desk/metrics.py` | metric definitions, ratio-of-sums arithmetic, reasons for withheld metrics |
| `desk/plan.py` | campaigns, validation, status transitions, edits with a change log, the illustrative demo plan |
| `desk/spread.py` | how a budget is expected to be spent over its days: straight line or weekday-weighted |
| `desk/pacing.py` | spend vs budget per campaign, channel and ISO week; partial weeks |
| `desk/backtest.py` | replays completed campaigns to compare the two spread methods per channel |
| `desk/analytics.py` | channel x week metric tables, blended figures, withheld share, ratio gap |
| `desk/funnel.py` | impressions -> clicks -> visits -> purchases at the level the data supports |
| `desk/utm.py` | UTM builder and checker tied to planned campaigns |
| `desk/report.py` | weekly report against the week before or a 4-week average, plain-English explanations, CSV and .xlsx export |
| `desk/report_html.py` | the same report as one printable HTML page |
| `desk/api.py`, `desk/static/` | FastAPI endpoints and the dashboard page |
| `bench/measure.py` | the measurement program behind every number below |

## Results

All numbers below were produced by `python bench/measure.py` on the committed sample; the full
output is in [bench/results.md](bench/results.md).

**Import reconciliation.** The demo holds back one Meta week for brand-ac9965a4; it then arrives
as `data/sample/messy_meta_export.csv` (real rows in an Ads Manager-like layout with listed errors added).

| file | read | accepted | rejected | duplicates | money in file | loaded | rejected | duplicate | reconciles |
|---|---|---|---|---|---|---|---|---|---|
| sample channel rows | 3506 | 3506 | 0 | 0 | 6,383,228.25 | 6,383,228.25 | 0.00 | 0.00 | yes |
| sample outcome rows | 546 | 546 | 0 | 0 | 22,266,543.46 | 22,266,543.46 | 0.00 | 0.00 | yes |
| messy Meta export | 30 | 10 | 5 | 15 | 279,347.99 | 47,333.17 | 154,380.56 | 77,634.26 | yes |
| same export again | 30 | 0 | 5 | 25 | 279,347.99 | 0.00 | 154,380.56 | 124,967.43 | yes |

The five rejected rows are one each of: bad date (the "Total" line), clicks above impressions,
currency mismatch, negative spend, and a non-numeric click count. Importing the same file a
second time loads nothing.

**Averaging daily ratios vs ratio of sums**, over each brand's 26 weeks (gap = shortcut vs correct):

| account | metric | mean absolute gap across channels | largest gap (channel) |
|---|---|---|---|
| brand-ac9965a4 | CTR | 9.39% | +43.64% (google_video) |
| brand-ac9965a4 | CPM | 18.21% | +116.30% (google_video) |
| brand-ac9965a4 | blended CPA | 2.31% | +2.31% |
| brand-cea862c0 | CPC | 32.93% | +109.22% (meta_instagram) |
| brand-cea862c0 | blended CPA | 21.67% | +21.67% |
| brand-cea862c0 | blended ROAS | 16.04% | +16.04% |
| brand-3340d86d | CPM | 149.78% | +1166.94% (meta_other) |

The largest gaps come from channels with many low-volume days (meta_other, google_video),
where a handful of impressions produces an extreme daily ratio that the average then counts as
much as a busy day.

**Withheld cells.** Channel conversion rate, CPA and ROAS are withheld in 100% of channel-week
cells for all three brands (200, 187 and 124 cells), with the reason "conversions are only
recorded for the whole business, not per channel". CTR, CPC and CPM are withheld only where a
channel had no impressions or no clicks that week (for example 6 of 187 CPC cells for brand-ac9965a4).

**Budget spread: straight line vs weekday-weighted.** Each completed illustrative monthly
campaign is replayed with its budget set to what it really spent, so a perfect spread would
never flag it. From day 7 on, a "false alarm" is a day whose pace falls outside +-10% of the
expected spend to date.

| account | method | campaign-days judged | mean error (pp) | false-alarm days |
|---|---|---|---|---|
| brand-3340d86d | straight line | 735 | 7.33 | 370 (50.3%) |
| brand-3340d86d | weekday-weighted | 735 | 7.33 | 364 (49.5%) |
| brand-ac9965a4 | straight line | 637 | 6.78 | 283 (44.4%) |
| brand-ac9965a4 | weekday-weighted | 637 | 6.75 | 288 (45.2%) |
| brand-cea862c0 | straight line | 369 | 11.91 | 190 (51.5%) |
| brand-cea862c0 | weekday-weighted | 369 | 12.02 | 196 (53.1%) |

Weighting by weekday did not help on this data: the weekday shape is small (brand-3340d86d,
the most uneven, spends 12.6% above an average day on Mondays and 13.7% below on Thursdays) next to swings
within the month, such as the November ramp-up. On no channel did it cut false alarms by the
5 points the tool asks for before recommending it, so the page recommends the straight line
everywhere.

The other finding is that about half of the days judged look off-pace even though every month
landed exactly on budget. Splitting them by how far into the month the check is made shows where
(straight line; weekday-weighted is within 5 points in every row):

| days into the campaign | brand-3340d86d | brand-ac9965a4 | brand-cea862c0 |
|---|---|---|---|
| 7-13 | 69.5% | 69.8% | 70.5% |
| 14-20 | 64.3% | 57.1% | 60.0% |
| 21-27 | 39.5% | 28.0% | 45.7% |
| 28 on | 5.7% | 1.1% | 9.3% |

With a fixed +-10% band, a "behind" or "ahead" flag in the second week of a month is wrong more
often than right on this data; it starts to mean something in the last week.

**Pace band: fixed vs tapered.** The page can instead use a band that is wider early and narrows
to +-10% on the last day (+-10% x sqrt(campaign days / days elapsed), so +-20% a quarter of the way
in). The back-test also replays each campaign as if it had ended 20% over, or 20% under, budget
with the same daily shape, and counts the days the flag would have caught it. Days 7-13, straight
line:

| account | false alarms fixed -> tapered | 20% overspend caught | 20% underspend caught |
|---|---|---|---|
| brand-3340d86d | 69.5% -> 55.2% | 48.6% -> 36.2% | 84.8% -> 71.0% |
| brand-ac9965a4 | 69.8% -> 53.3% | 50.0% -> 40.7% | 81.3% -> 68.1% |
| brand-cea862c0 | 70.5% -> 55.2% | 80.0% -> 66.7% | 55.2% -> 35.2% |

The tapered band removes about 15 points of false alarms and gives up 10 to 20 points of real
misses caught; from day 28 on the two are identical. It is a trade, not a fix: most early false
alarms come from spend ramping up inside the month, which no band width separates from real
under-spending. The default stays fixed; the tapered band suits a reader who would rather hear
about a problem a week later than chase false ones.

![Back-test table on the page: false alarms and caught over- and underspends by spread method, band rule and days into the campaign](docs/pace-bands.png)

![Campaign edit form with its change log, and the back-test table comparing the two budget spread methods per channel](docs/plan-and-pacing.png)

**Timing** (median of repeated runs, Python 3.12 on an Apple Silicon Mac; varies by machine):

| what | median |
|---|---|
| load the sample through the importer | 46.1 ms (87,978 rows/s, 4,052 rows) |
| `GET /api/dashboard`, all weeks | 20.8 ms |
| `GET /api/dashboard`, one channel and week | 10.2 ms |
| `GET /api/report.xlsx` | 18.6 ms |

Tests: `python -m pytest` runs 114 tests, including hand-calculated metric, pacing and report
values with the working written in comments.

## How to run

Needs Python 3.10 or newer (CI uses 3.12).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m desk
```

Then open http://127.0.0.1:8000/. The first start creates `desk.sqlite3` and loads the sample
and the illustrative plan (`--reset` starts again, `--port` changes the port).

On the page: pick an account, channel, week, budget spread method and pace band (clicking a channel bar or
a week also filters); open "Numbers behind the chart" under any chart to read its values as a table; compare the two spread methods in the back-test table; edit a campaign
(the allowed fields depend on its status) and read its change log; preview and then import
`data/sample/messy_meta_export.csv` to see the reconciliation, download the rejected rows, and
undo the import from the history table; build a UTM link for a planned campaign; download the
weekly report, compared with the week before or the 4-week average, as CSV or .xlsx, or open it
as a printable page (print or save as PDF from the browser).

Other commands:

```bash
.venv/bin/python -m pytest            # tests
.venv/bin/python bench/measure.py     # measurements, writes bench/results.md
.venv/bin/python scripts/fetch_data.py   # re-download from figshare and re-cut the sample
```

## Limitations

- **No channel attribution.** The dataset records purchases per brand, so the dashboard cannot
  say which channel drove sales. Blended CPA and ROAS include purchases no ad caused. The importer
  does accept per-channel conversions (`conversions`, `conversion_value` columns) and then shows
  channel CPA and ROAS, but that path is only tested on small synthetic files.
- **Budgets are illustrative**, derived from past spend; pacing results on the demo therefore
  describe how spend moved against its own recent average, not against a real plan.
- **Campaign = channel line.** Spend is attributed to a campaign by account, channel and dates,
  because the data has no campaign ids. Overlapping campaigns on one channel are refused for
  that reason.
- **No currency conversion.** A row in a different currency from its account is rejected,
  not converted.
- **Two spread shapes only.** Budgets are spread evenly or by weekday weights from the 8 weeks
  before a campaign. There is no seasonal or within-month profile (paydays, Black Friday), which
  is where most of the pacing error in the back-test comes from. The committed sample covers 26
  weeks, so a profile from the same month last year cannot be learned or tested on it.
- Dates must be ISO (YYYY-MM-DD), real spreadsheet dates, or a day-first/month-first format
  chosen on upload; ambiguous dates are rejected rather than guessed.
- Single-user local tool: one SQLite file, no login, uploads capped at 5 MB. The change log's
  "changed by" is whatever name is typed; nothing verifies it.

## How this was built

Built by Kishore Balaji with AI-assisted coding tools. He reviewed, ran and can explain the code.

## Data licence and credits

Data: Anderson, Anthony (2024). *Multi-Region Marketing Mix Modelling (MMM) Dataset for Several
eCommerce Brands.* figshare. https://doi.org/10.6084/m9.figshare.25314841.v3, CC BY 4.0. The
brands are anonymised by the publisher; nothing here is any employer's data.
Charts: Apache ECharts 5.5.1, vendored in `desk/static/vendor/echarts/` under the Apache License 2.0.
