# Design: channel-weekly-desk

## Problem
A marketing-ops analyst keeps the campaign plan in one sheet and gets spend and results as exports from several ad platforms. Each week they must say what was planned, what was spent, what each channel delivered and which numbers can be trusted. Hand-built sheets often average ratios, double-count re-imported rows, mix currencies, or show a channel CPA or ROAS when conversions were only recorded for the whole business.

The tool is a marketing campaign tracker with these parts:
- Plan campaigns by channel, budget, dates, owner and status.
- Import CSV, Google Sheets or Excel exports through a column-mapping step that reports rejected and duplicate rows.
- Show spend against budget, CTR, conversion rate, CPA and ROAS by channel and week, plus a funnel.
- Build UTM links tied to the planned campaigns.
- Export a weekly report to CSV and .xlsx.

The distinguishing rule is that every metric states the data it needs. Where a source has only business-wide purchases and revenue, channel CPA and ROAS are left blank with the reason, and only blended figures are shown. The demo plan budgets are illustrative, built from earlier weeks' actual spend, and labelled that way. They are not real plans, and nothing is presented as any employer's data.

Target roles: Marketing operations, growth, business analyst, marketing analytics, BI/reporting and revenue operations internships or early-career roles within the configured title filters.

## Data (real, public)
- Multi-Region Marketing Mix Modeling (MMM) Dataset for Several eCommerce Brands (figshare): anonymised daily spend, clicks and impressions by channel, with brand-level purchases and revenue. Confirm the files, columns and licence on download before building.: https://figshare.com/articles/dataset/Multi-Region_Marketing_Mix_Modeling_MMM_Dataset_for_Several_eCommerce_Brands/25314841 (CC BY 4.0 as listed on figshare (verify at download and attribute))
- figshare public API record for the same dataset (file list and download links, no key): https://api.figshare.com/v2/articles/25314841 (Metadata for the CC BY 4.0 dataset above)

## Architecture
interactive-dashboard; UI: single-page-visualization; stack: Python, FastAPI, Uvicorn, SQLite (standard library), openpyxl, Plain JavaScript single page with no build step, Apache ECharts vendored into the repo, pytest with FastAPI TestClient

## Modules
- fetch: download the figshare file, record its checksum, and cut a small attributed sample of a few brands into the repo
- plan: campaigns with channel, budget, dates, owner, status and allowed status changes
- importer: CSV and .xlsx reading, column mapping, validation, duplicate and overlap detection, currency check, rejected-row file with reasons
- metrics: written definitions for CTR, CPC, CPM, conversion rate, CPA, ROAS and blended ROAS, computed as ratios of sums, with a data-requirement check that returns a reason when a metric cannot be computed
- pacing: spend vs budget by campaign, channel and ISO week, with partial weeks marked
- funnel: impressions to clicks to purchases, at the level the data supports
- utm: link builder and checker for naming rules, tied to planned campaigns
- report: weekly summary with week-on-week changes and a plain explanation of each, exported to CSV and .xlsx
- api and page: FastAPI endpoints and one dashboard page with linked channel and week filters
- docs: README with How this was built, HOW_IT_WORKS.md with metric definitions and worked examples, ROADMAP.md recording the fixed stack and that the disclosure must stay

## Results to measure
- Spend vs budget (amount and percent) per campaign, channel and week
- CTR, CPC and CPM by channel and week
- Conversion rate, CPA and ROAS by channel only where conversions are attributed per channel; otherwise blended figures
- Import reconciliation: rows read, accepted, rejected by reason and duplicated, with source spend total equal to loaded spend total
- Gap between the correct ratio of sums and a naive average of daily ratios on the real sample, reported per metric
- Share of channel-week cells where a metric is withheld, with the reason

## Tests
- Hand-calculated CTR, conversion rate, CPA, ROAS and pacing on a tiny fixture, with the working written in comments
- Zero or missing denominators return a reason, not zero or infinity
- Brand-level conversions never produce a channel CPA or ROAS
- Re-importing the same file adds no spend
- Loaded spend plus rejected spend equals the source file total
- ISO week boundaries across a year end and partial campaign weeks
- UTM encoding, existing query strings and fragments, and naming-rule violations
- The .xlsx and CSV exports reopen with the same values as the API, and text cells starting with = are neutralised
- FastAPI TestClient checks for the page, endpoints, bad uploads and error messages

## Demo
Run the two README commands and open one dashboard page with the real sample loaded. The screenshot shows spend-vs-budget bars (budgets labelled illustrative), weekly CTR and CPM lines by channel, and a blended funnel. The channel table has CPA and ROAS marked 'not computable' with the reason. Then upload a messy export, see the reconciliation of accepted, rejected and duplicate rows, build a UTM link for a campaign and download the weekly .xlsx report.
