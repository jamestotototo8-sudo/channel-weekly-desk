# Data

## Source

| | |
|---|---|
| Dataset | Multi-Region Marketing Mix Modelling (MMM) Dataset for Several eCommerce Brands |
| Author | Anthony Anderson (Conjura), published on figshare 2024-06-03 |
| Page | https://figshare.com/articles/dataset/25314841 |
| API record | https://api.figshare.com/v2/articles/25314841 |
| DOI | https://doi.org/10.6084/m9.figshare.25314841.v3 |
| Licence | CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), as listed in the API record at download |
| Retrieved | 2026-12-03 by `python scripts/fetch_data.py` |
| Files | `conjura_mmm_data.csv` (36,690,121 bytes, md5 84fc8f323644b2a5fc21d0cd1a4af985), `conjura_mmm_data_dictionary.xlsx` (19,099 bytes, md5 ecd7c98931b41fd87c0aa36f7c498f48) |

The script checks each file's md5 against the figshare API record and stores both
checksums, plus a sha256, in `data/sample/SOURCE.json`.

Attribution, as the licence requires: Anderson, Anthony (2024). *Multi-Region
Marketing Mix Modelling (MMM) Dataset for Several eCommerce Brands.* figshare.
Dataset. https://doi.org/10.6084/m9.figshare.25314841.v3. The sample in this repo
is a cut of that file (fewer rows, same columns); no values were changed.

## What is in it

One row per brand time series per day (132,759 rows, 143 time series, 93 brands).
Brands are anonymised by the publisher: only an id, a product vertical, a territory
and a currency are given. For each day there is:

- spend, clicks and impressions for up to nine paid channels: Google paid search,
  shopping, Performance Max, display and video; Meta Facebook, Instagram and other;
  TikTok;
- visits from non-paid sources (direct, branded search, organic search, email,
  referral, other);
- purchases, new-customer purchases, merchandise value and discount for the
  **whole brand**. Purchases are not split by channel.

That last point drives the main rule in this project: with this data, CPA and ROAS
can only be shown *blended* (all paid spend against all purchases), never per channel.

## The committed sample

`data/sample/conjura_sample.csv`: 2,184 rows (773 KB), the last 104 complete ISO
weeks (Monday to Sunday) of three time series:

| account in the app | vertical | currency | dates |
|---|---|---|---|
| brand-ac9965a4 | Food & Drink | USD | 2022-01-10 to 2024-01-07 |
| brand-3340d86d | Beauty & Fitness | USD | 2022-01-31 to 2024-01-28 |
| brand-cea862c0 | Apparel | GBP | 2022-05-02 to 2024-04-28 |

The first two cross a year end, which exercises ISO week numbering (2023-W52 is
followed by 2024-W01). The GBP brand is there so the importer's currency check has
something to reject when a GBP file is loaded into a USD account.

Two years rather than a few months so that each day of the second year has the same
day 52 weeks earlier in the sample: the "same days last year" budget spread needs it,
and the back-test can then judge that spread on a full year of campaigns.

## How the app reads it

`desk/conjura.py` turns each wide row into long rows, the shape an ad platform export has:

- channel rows: `date, account, channel, spend, clicks, impressions, currency`
  (blank cells mean the channel was not used that day and are read as 0; a channel
  with all three cells blank produces no row);
- outcome rows: `date, account, purchases, new_customer_purchases, revenue,
  nonpaid_visits, currency`, where `revenue = ALL_PURCHASES_ORIGINAL_PRICE -
  ALL_PURCHASES_GROSS_DISCOUNT`.

## What is not real

- **Campaign plans and budgets** in the demo are illustrative. They are built by
  `desk/plan.py` from the earlier weeks' actual spend in the sample and every
  demo campaign is labelled "illustrative". No brand published a plan.
- **Owners** in the demo plan are placeholders ("Analyst A", "Analyst B").
- **Small test fixtures** in `tests/` are hand-written so the arithmetic can be
  checked by hand; each test file says so where it uses one.
- **The messy upload** (`data/sample/messy_meta_export.csv`) is real sample rows
  re-typed into a platform-style layout with deliberate errors added; its header
  comment says which rows were altered.

Nothing in this repo is any employer's data, and nothing implies results for a named company.
