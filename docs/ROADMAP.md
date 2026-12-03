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

## Next sessions

1. **Campaign editing**: edit budget and dates of draft/planned campaigns (same validation),
   with a change log of who changed what.
2. **Import history panel**: list imports on the page, preview the first rows and the column
   mapping before committing, and undo an import from the UI (the API already has DELETE).
3. **Per-channel conversions path on real data**: find a public export with platform-reported
   conversions (and its licence) to exercise channel CPA/ROAS beyond the synthetic tests.
4. **Report choices**: pick the comparison week, add a 4-week trend column, and a printable HTML view.
5. **Pacing profile**: optional weekday weights for budget spreading, compared against straight-line.
6. **Accessibility**: table view toggle for every chart, keyboard filters, dark mode validated
   against the dark surface.
7. **Silence the Starlette TestClient deprecation** (httpx -> httpx2) once the pinned versions allow it.
