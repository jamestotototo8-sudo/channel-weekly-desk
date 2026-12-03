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
| sample channel rows | 13855 | 13855 | 0 | 0 | 14,528,939.22 | 14,528,939.22 | 0.00 | 0.00 | yes |
| sample outcome rows | 2597 | 2597 | 0 | 0 | 52,006,683.16 | 52,006,683.16 | 0.00 | 0.00 | yes |
| messy Meta export | 30 | 10 | 5 | 15 | 279,347.99 | 47,333.17 | 154,380.56 | 77,634.26 | yes |
| same export again | 30 | 0 | 5 | 25 | 279,347.99 | 0.00 | 154,380.56 | 124,967.43 | yes |

The five rejected rows are one each of: bad date (the "Total" line), clicks above impressions,
currency mismatch, negative spend, and a non-numeric click count. Importing the same file a
second time loads nothing.

**Averaging daily ratios vs ratio of sums**, over each brand's whole sample (gap = shortcut vs correct):

| account | metric | mean absolute gap across channels | largest gap (channel) |
|---|---|---|---|
| brand-ac9965a4 | CTR | 20.35% | +46.77% (google_video) |
| brand-ac9965a4 | CPM | 18.72% | +54.34% (meta_instagram) |
| brand-ac9965a4 | blended ROAS | 6.00% | +6.00% |
| brand-cea862c0 | CPC | 40.23% | +102.99% (meta_instagram) |
| brand-cea862c0 | blended ROAS | 47.95% | +47.95% |
| brand-3340d86d | blended CPA | 35.75% | +35.75% |
| brand-3340d86d | CPM | 182.49% | +1091.35% (meta_other) |

The largest gaps come from channels with many low-volume days (meta_other, google_video, google_display),
where a handful of impressions produces an extreme daily ratio that the average then counts as
much as a busy day.

**Withheld cells.** Channel conversion rate, CPA and ROAS are withheld in 100% of channel-week
cells for all three brands (840, 762 and 452 cells), with the reason "conversions are only
recorded for the whole business, not per channel". CTR, CPC and CPM are withheld only where a
channel had no impressions or no clicks that week (for example 66 of 840 CPC cells for brand-3340d86d).

**Budget spread: four methods.** Each completed illustrative monthly campaign is replayed with
its budget set to what it really spent, so a perfect spread would never flag it. From day 7 on, a
"false alarm" is a day whose pace falls outside +-10% of the expected spend to date. Campaigns in
each brand's first sample year have no data a year earlier, so the last-year method falls back
to the straight line for them (the page shows how many).

| account | method | campaign-days judged | mean error (pp) | false-alarm days |
|---|---|---|---|---|
| brand-3340d86d | straight line | 3864 | 8.37 | 1883 (48.7%) |
| brand-3340d86d | weekday-weighted | 3864 | 8.35 | 1892 (49.0%) |
| brand-3340d86d | same days last year | 3864 | 8.96 | 1985 (51.4%) |
| brand-3340d86d | seasonal | 3864 | 8.56 | 1890 (48.9%) |
| brand-ac9965a4 | straight line | 3842 | 7.51 | 1624 (42.3%) |
| brand-ac9965a4 | weekday-weighted | 3842 | 7.50 | 1630 (42.4%) |
| brand-ac9965a4 | same days last year | 3842 | 8.41 | 1845 (48.0%) |
| brand-ac9965a4 | seasonal | 3842 | 7.49 | 1608 (41.9%) |
| brand-cea862c0 | straight line | 1495 | 5.63 | 453 (30.3%) |
| brand-cea862c0 | weekday-weighted | 1495 | 5.67 | 463 (31.0%) |
| brand-cea862c0 | same days last year | 1495 | 5.81 | 471 (31.5%) |
| brand-cea862c0 | seasonal | 1495 | 5.54 | 446 (29.8%) |

The weekday and last-year methods never cut false alarms on a channel by the 5 points the tool
asks for before recommending a method; the seasonal rule did on one channel (Google paid search,
brand-ac9965a4), and the page recommends the straight line on the other 20. The weekday shape is
small (brand-3340d86d, the most uneven, spends 9.5% above an average day on Mondays and 9.8% below
on Thursdays). Last year's shape needs a closer look, so here it is judged like for like, only on
the campaigns where a year earlier is in the sample, with the two November-December peaks apart:

| account | campaigns (Nov-Dec) | all months: straight line | last year | seasonal | Nov-Dec 2022 (held out): straight line | last year | Nov-Dec 2023: straight line | last year |
|---|---|---|---|---|---|---|---|---|
| brand-3340d86d | 71 (23) | 46.1% | 52.2% | 46.5% | 59.1% | 61.4% | 56.0% | 56.6% |
| brand-ac9965a4 | 67 (19) | 39.3% | 53.0% | 38.3% | 68.4% | 62.0% | 52.2% | 50.4% |
| brand-cea862c0 | 18 (4) | 21.1% | 25.2% | 19.5% | 28.6% | 38.8% | 32.7% | 8.2% |

Outside the peak, last year's shape raises false alarms for every brand (brand-ac9965a4: 32% to
52% in the other months): last year's daily ups and downs were mostly noise that this year does not
repeat. The seasonal rule (last year in November and December, straight line otherwise) was
written after seeing the 2023 peak, where last year's shape helped two brands (Apparel 33% to 8%).
The 2022 peak was then added to the sample to test it on months that played no part in choosing
it, and the gain did not repeat: last year's shape helped brand-ac9965a4 (68% to 62%) and hurt the
other two (Apparel 29% to 39%). So the evidence is one brand out of three, and the Apparel brand
has only 2 peak campaigns a year. The seasonal method stays on the page as an option, explained,
and the straight line stays the default.

The other finding is that a third to a half of the days judged look off-pace even though every
month landed exactly on budget. Splitting them by how far into the month the check is made shows
where (straight line):

| days into the campaign | brand-3340d86d | brand-ac9965a4 | brand-cea862c0 |
|---|---|---|---|
| 7-13 | 68.7% | 65.2% | 49.6% |
| 14-20 | 61.6% | 53.4% | 36.8% |
| 21-27 | 38.0% | 28.0% | 18.5% |
| 28 on | 4.0% | 2.2% | 2.3% |

With a fixed +-10% band, a "behind" or "ahead" flag in the second week of a month is wrong more
often than right on this data; it starts to mean something in the last week.

**Pace band: fixed vs tapered.** The page can instead use a band that is wider early and narrows
to +-10% on the last day (+-10% x sqrt(campaign days / days elapsed), so +-20% a quarter of the way
in). The back-test also replays each campaign as if it had ended 20% over, or 20% under, budget
with the same daily shape, and counts the days the flag would have caught it. Days 7-13, straight
line:

| account | false alarms fixed -> tapered | 20% overspend caught | 20% underspend caught |
|---|---|---|---|
| brand-3340d86d | 68.7% -> 52.4% | 56.5% -> 44.8% | 75.2% -> 62.9% |
| brand-ac9965a4 | 65.2% -> 48.5% | 58.1% -> 46.9% | 76.6% -> 62.3% |
| brand-cea862c0 | 49.6% -> 28.3% | 79.9% -> 60.4% | 72.4% -> 53.2% |

The tapered band removes 16 to 21 points of false alarms and gives up 11 to 20 points of real
misses caught; from day 28 on the two are almost identical. It is a trade, not a fix: most early
false alarms come from spend ramping up inside the month, which no band width separates from real
under-spending. The default stays fixed; the tapered band suits a reader who would rather hear
about a problem a week later than chase false ones.

![Back-test table on the page: false alarms and caught over- and underspends by spread method, band rule and days into the campaign](docs/pace-bands.png)

![Back-test table on the page for brand-ac9965a4: the four budget spread methods per channel, with the seasonal rule recommended for Google paid search only](docs/spread-backtest.png)

**Timing** (median of repeated runs, Python 3.12 on an Apple Silicon Mac; varies by machine):

| what | median |
|---|---|
| load the sample through the importer | 191.1 ms (86,092 rows/s, 16,452 rows) |
| `GET /api/dashboard`, all weeks (116) | 76.9 ms |
| `GET /api/dashboard`, one channel and week | 31.3 ms |
| `GET /api/report.xlsx` | 58.6 ms |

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
as a printable page (print or save as PDF from the browser). The address bar keeps the filters, so
a view can be bookmarked or sent as a link, for example
`http://127.0.0.1:8000/?account=brand-cea862c0&channel=meta_facebook&week=2023-W47&method=seasonal&band=tapered`;
a setting the page does not recognise is ignored and named above the charts.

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
  (Easter, Prime Day, a sale moved by a week) are not aligned. A smoothed or forecast profile is not built. The committed sample runs from
  October 2021 (116 to 134 weeks per brand), so only campaigns from late 2022 on can be judged
  with last year's shape, and there are only two November-December peaks to judge it on.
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
