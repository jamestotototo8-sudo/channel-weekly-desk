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

`data/sample/conjura_sample.csv`: 2,597 rows (898 KB), every complete ISO week (Monday to
Sunday) from Monday 4 October 2021, or the brand's first complete week if later, to its last
complete week, for three time series:

| account in the app | vertical | currency | dates | days |
|---|---|---|---|---|
| brand-ac9965a4 | Food & Drink | USD | 2021-10-18 to 2024-01-07 | 812 |
| brand-3340d86d | Beauty & Fitness | USD | 2021-10-04 to 2024-01-28 | 847 |
| brand-cea862c0 | Apparel | GBP | 2021-10-04 to 2024-04-28 | 938 |

All three cross year ends, which exercises ISO week numbering (2023-W52 is followed by
2024-W01). The GBP brand is there so the importer's currency check has something to reject
when a GBP file is loaded into a USD account.

Why from October 2021: the "same days last year" budget spread needs the days a year earlier,
and the back-test needs November-December peaks that have them. Starting in October 2021 gives
two: 2022 (against 2021) and 2023 (against 2022). The seasonal spread rule was chosen on the
2023 peak; the sample was then extended back from 104 weeks to this start so the 2022 peak could
test the rule out of sample.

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
