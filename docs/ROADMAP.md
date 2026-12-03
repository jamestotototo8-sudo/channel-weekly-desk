# Roadmap

## Fixed decisions (keep these in later sessions)

- **Stack stays as it is**: Python, FastAPI (API and the page), Uvicorn, SQLite from the
  standard library, openpyxl for .xlsx, a single plain-JavaScript page with no build step,
  Apache ECharts vendored in `desk/static/vendor/echarts/`, pytest with the FastAPI TestClient.
  Dependencies are pinned in `requirements.txt` and installed into a git-ignored `.venv`.
  This is the owner's own skill set; do not switch frameworks or add a JS build.
- **The app runs from the README in two commands** (create venv + install, then `python -m desk`).
- **The "How this was built" section in README.md must stay**: built by Kishore Balaji with
  AI-assisted coding tools; he reviewed, ran and can explain the code. It belongs in the README,
  not in commit messages.
- **Data honesty**: only the public figshare dataset (CC BY 4.0) is real; demo budgets and
  owners are illustrative and labelled; fixtures in tests are synthetic and say so. Nothing is
  presented as any employer's data. Every number in README comes from `bench/measure.py`.
- Channel CPA / ROAS stay withheld whenever conversions are not attributed per channel.

## Done in session 1 (2026-12-03)

Fetch script and committed sample; Conjura reshape; metrics with data requirements; importer
with mapping, validation, duplicate and overlap checks and reconciliation; campaign plan with
status rules; pacing by campaign, channel and ISO week; channel x week analytics, blended
figures, funnel; UTM builder and checker; weekly report with CSV/.xlsx export; FastAPI
endpoints and the dashboard page; measurement program; CI.

## Done in session 2 (2026-12-03)

- Second pacing method: weekday-weighted budget spread from 8 weeks of history, with a fallback
  to the straight line when history is thin; a back-test on completed campaigns compares the two
  per channel (it found no channel where the weekday method clearly helps on this data).
- Campaign editing with status-dependent field rules and a who/when/why change log.
- Import preview (dry run) and an import history panel with undo.
- Weekly report compared with the week before or the trailing 4-week average.

## Done in session 3 (2026-12-03)

- False pacing alarms split by how far into the campaign the check is made: about 70% of checks
  in days 7-13 are false alarms on the real sample, under 10% from day 28 on. This replaced an
  unmeasured README claim that "the weekly view is safer".
- Second pace band rule (tapered: +-10% x sqrt(campaign days / days elapsed)) next to the fixed
  +-10%, selectable on the page and in the report. The back-test now also replays each campaign
  as if it had ended 20% over or under budget, so a band is judged on misses caught as well as on
  false alarms. Result: tapered cuts early false alarms by about 15 points and catches 10-20
  points fewer real misses, so fixed stays the default.
- Every chart has a "Numbers behind the chart" table with the same values.
- Printable HTML weekly report (`/report/print`), linked next to the CSV and .xlsx downloads.

## Done in session 4 (2026-12-03)

- The committed sample is now 104 weeks per brand (2,184 days, 773 KB) instead of 26, all three
  brands, so every day of the second year has its day 52 weeks earlier.
- Third budget spread, *same days last year* (364 days back, weekday-aligned), with hand-checked
  tests and a worked example. Back-tested like for like on the second year: it cut false alarms in
  November-December for two brands (Apparel 33% -> 8%) but raised them in other months
  (brand-ac9965a4 33% -> 53%), so it is offered, explained, and not recommended by default.
- The channel spend-vs-budget chart now covers live campaigns only and flags with the selected
  pace band. With two years of completed months it had been showing every channel near 100%.
- Chart filters work from the keyboard (row buttons in the tables under the charts), with focus outlines.

## Corrected

- *Within-month profile from the same month last year*: first judged impossible on the 26-week
  sample, then done by cutting a longer sample (session 4). "Same month" became "same days 52
  weeks earlier" so weekdays line up; a calendar-month match would compare a Monday with a Tuesday.
- Earlier README figures (26 weeks) were replaced by the 104-week measurements; the early
  false-alarm share in days 7-13 is 54-67%, not "about 70%".

## Next sessions

1. **Per-channel conversions path on real data**: find a public export with platform-reported
   conversions (and its licence) to exercise channel CPA/ROAS beyond the synthetic tests.
2. **Seasonal spread only in season**: the back-test suggests last year's shape for November and
   December and the straight line elsewhere. Try that as a rule, judged in the same back-test,
   and align moving dates (Black Friday) instead of a fixed 364-day shift.
3. **Accessibility, the rest**: dark mode validated against a dark surface; a screen-reader pass
   on the campaign and import tables.
4. **Weekly chart axis**: 104 weeks of labels are crowded; label every fourth week or by month.
5. **Silence the Starlette TestClient deprecation** (httpx -> httpx2) once the pinned versions allow it.
