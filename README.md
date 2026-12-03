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
- Pacing needs an expected spend to date. Four methods: a straight line, weekday weights
  learned from the channel's previous 8 weeks, the shape of the channel's spend on the same
  days 52 weeks earlier (53 when that lines up Black Friday), and a seasonal rule that uses last
  year's shape only in November and December. A back-test on completed campaigns shows, per
  channel, whether any of the last three earns its extra complexity. The on-pace band is either a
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
    DB --> SP[desk/spread.py<br>straight line, weekday<br>weights or last year]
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
| `desk/spread.py` | how a budget is expected to be spent over its days: straight line, weekday-weighted or same days last year |
| `desk/pacing.py` | spend vs budget per campaign, channel and ISO week; partial weeks |
| `desk/backtest.py` | replays completed campaigns to compare the spread methods and band rules per channel |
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
| sample channel rows | 12217 | 12217 | 0 | 0 | 13,355,530.42 | 13,355,530.42 | 0.00 | 0.00 | yes |
| sample outcome rows | 2184 | 2184 | 0 | 0 | 48,159,303.45 | 48,159,303.45 | 0.00 | 0.00 | yes |
| messy Meta export | 30 | 10 | 5 | 15 | 279,347.99 | 47,333.17 | 154,380.56 | 77,634.26 | yes |
| same export again | 30 | 0 | 5 | 25 | 279,347.99 | 0.00 | 154,380.56 | 124,967.43 | yes |

The five rejected rows are one each of: bad date (the "Total" line), clicks above impressions,
currency mismatch, negative spend, and a non-numeric click count. Importing the same file a
second time loads nothing.

**Averaging daily ratios vs ratio of sums**, over each brand's 104 weeks (gap = shortcut vs correct):

| account | metric | mean absolute gap across channels | largest gap (channel) |
|---|---|---|---|
| brand-ac9965a4 | CTR | 19.32% | +49.34% (google_video) |
| brand-ac9965a4 | CPM | 26.89% | +83.51% (google_video) |
| brand-ac9965a4 | blended ROAS | 5.56% | +5.56% |
| brand-cea862c0 | CPC | 38.64% | +102.99% (meta_instagram) |
| brand-cea862c0 | blended ROAS | 49.02% | +49.02% |
| brand-3340d86d | blended CPA | 29.79% | +29.79% |
| brand-3340d86d | CPM | 162.69% | +1134.37% (meta_other) |

The largest gaps come from channels with many low-volume days (meta_other, google_video),
where a handful of impressions produces an extreme daily ratio that the average then counts as
much as a busy day.

**Withheld cells.** Channel conversion rate, CPA and ROAS are withheld in 100% of channel-week
cells for all three brands (721, 704 and 372 cells), with the reason "conversions are only
recorded for the whole business, not per channel". CTR, CPC and CPM are withheld only where a
channel had no impressions or no clicks that week (for example 47 of 721 CPC cells for brand-3340d86d).

**Budget spread: four methods.** Each completed illustrative monthly campaign is replayed with
its budget set to what it really spent, so a perfect spread would never flag it. From day 7 on, a
"false alarm" is a day whose pace falls outside +-10% of the expected spend to date. Campaigns in
each brand's first sample year have no data 52 weeks earlier, so the last-year method falls back
to the straight line for them (the page shows how many).

| account | method | campaign-days judged | mean error (pp) | false-alarm days |
|---|---|---|---|---|
| brand-3340d86d | straight line | 3331 | 7.61 | 1547 (46.4%) |
| brand-3340d86d | weekday-weighted | 3331 | 7.60 | 1559 (46.8%) |
| brand-3340d86d | same days last year | 3331 | 8.20 | 1609 (48.3%) |
| brand-3340d86d | seasonal | 3331 | 7.89 | 1549 (46.5%) |
| brand-ac9965a4 | straight line | 3482 | 7.70 | 1494 (42.9%) |
| brand-ac9965a4 | weekday-weighted | 3482 | 7.69 | 1499 (43.0%) |
| brand-ac9965a4 | same days last year | 3482 | 8.58 | 1710 (49.1%) |
| brand-ac9965a4 | seasonal | 3482 | 7.67 | 1489 (42.8%) |
| brand-cea862c0 | straight line | 1325 | 6.09 | 435 (32.8%) |
| brand-cea862c0 | weekday-weighted | 1325 | 6.13 | 444 (33.5%) |
| brand-cea862c0 | same days last year | 1325 | 6.15 | 430 (32.5%) |
| brand-cea862c0 | seasonal | 1325 | 5.99 | 423 (31.9%) |

The weekday and last-year methods never cut false alarms on a channel by the 5 points the tool
asks for before recommending a method; the seasonal rule did on one channel of brand-ac9965a4, and
the page recommends the straight line on the other 20. The weekday shape is small
(brand-3340d86d, the most uneven, spends 9.6% above an average day on Mondays and 9.9% below on
Thursdays). Last year's shape needs a closer look, so here it is judged like for like, only on the
campaigns where a year earlier is in the sample:

| account | campaigns | false alarms, straight line | same days last year | seasonal | of which Nov-Dec: straight line | last year |
|---|---|---|---|---|---|---|
| brand-3340d86d | 58 | 44.8% | 49.3% | 44.9% | 56.0% | 56.6% |
| brand-ac9965a4 | 56 | 36.4% | 52.2% | 36.1% | 52.2% | 50.4% |
| brand-cea862c0 | 12 | 17.6% | 15.9% | 13.6% | 32.7% | 8.2% |

Last year's shape helps in the November and December peak for two brands (the Apparel brand
drops from 33% to 8% false alarms) and hurts in the other months, where last year's daily ups and
downs were mostly noise that this year does not repeat (brand-ac9965a4: 33% to 53%). It is a
method for a seasonal flight, not a default. The seasonal rule (last year in November and
December, straight line otherwise) keeps only the part that helped: never worse than the straight
line by more than 0.1 points, and 4 points better for the Apparel brand. Two cautions: the rule was
chosen after looking at these same months, so this is not an out-of-sample test, and the Apparel
figure rests on 12 campaigns, of which only 2 (both Meta Facebook) fall in November-December.

The other finding is that a third to a half of the days judged look off-pace even though every
month landed exactly on budget. Splitting them by how far into the month the check is made shows
where (straight line):

| days into the campaign | brand-3340d86d | brand-ac9965a4 | brand-cea862c0 |
|---|---|---|---|
| 7-13 | 66.1% | 66.7% | 53.7% |
| 14-20 | 59.3% | 53.8% | 40.7% |
| 21-27 | 35.3% | 28.6% | 19.3% |
| 28 on | 3.6% | 2.4% | 2.6% |

With a fixed +-10% band, a "behind" or "ahead" flag in the second week of a month is wrong more
often than right on this data; it starts to mean something in the last week.

**Pace band: fixed vs tapered.** The page can instead use a band that is wider early and narrows
to +-10% on the last day (+-10% x sqrt(campaign days / days elapsed), so +-20% a quarter of the way
in). The back-test also replays each campaign as if it had ended 20% over, or 20% under, budget
with the same daily shape, and counts the days the flag would have caught it. Days 7-13, straight
line:

| account | false alarms fixed -> tapered | 20% overspend caught | 20% underspend caught |
|---|---|---|---|
| brand-3340d86d | 66.1% -> 49.5% | 58.0% -> 44.4% | 76.3% -> 63.1% |
| brand-ac9965a4 | 66.7% -> 49.6% | 56.7% -> 45.9% | 76.7% -> 62.4% |
| brand-cea862c0 | 53.7% -> 32.0% | 77.8% -> 58.7% | 69.8% -> 52.9% |

The tapered band removes 17 to 22 points of false alarms and gives up 11 to 19 points of real
misses caught; from day 28 on the two are almost identical. It is a trade, not a fix: most early
false alarms come from spend ramping up inside the month, which no band width separates from real
under-spending. The default stays fixed; the tapered band suits a reader who would rather hear
about a problem a week later than chase false ones.

![Back-test table on the page: false alarms and caught over- and underspends by spread method, band rule and days into the campaign](docs/pace-bands.png)

![Campaign edit form with its change log, and the back-test table comparing the budget spread methods per channel](docs/plan-and-pacing.png)

**Timing** (median of repeated runs, Python 3.12 on an Apple Silicon Mac; varies by machine):

| what | median |
|---|---|
| load the sample through the importer | 170.8 ms (84,308 rows/s, 14,401 rows) |
| `GET /api/dashboard`, all weeks (104) | 69.1 ms |
| `GET /api/dashboard`, one channel and week | 30.3 ms |
| `GET /api/report.xlsx` | 54.0 ms |

Tests: `python -m pytest` runs 126 tests, including hand-calculated metric, pacing and report
values with the working written in comments.

## How to run

Needs Python 3.10 or newer (CI uses 3.12).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m desk
```

Then open http://127.0.0.1:8000/. The first start creates `desk.sqlite3` and loads the sample
and the illustrative plan (`--reset` starts again, `--port` changes the port).

On the page: pick an account, channel, week, budget spread method (straight line, weekday-weighted, same days last year or seasonal) and pace band (clicking a channel bar or a week, or its row in the table under the chart,
also filters, from the keyboard too); open "Numbers behind the chart" under any chart to read its values as a table; compare the spread methods in the back-test table; edit a campaign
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
- **Spread shapes are copied, not modelled.** Budgets are spread evenly, by weekday weights from
  the 8 weeks before a campaign, or by last year's daily spend 52 weeks earlier (53 when that is what
  lines up Black Friday). The last-year shape copies one-off days too, and other moving dates
  (Easter, Prime Day, a sale moved by a week) are not aligned. A smoothed or forecast profile is not built. The committed sample has two years
  per brand, so only the second year can be judged with last year's shape.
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
