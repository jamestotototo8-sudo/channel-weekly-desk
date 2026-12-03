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

## Next sessions

1. **Within-month pacing profile**: the back-test shows most false alarms come from spend that
   ramps up or down inside the month (November especially), not from weekdays. Try a profile
   from the same month last year where the data has one, and compare it in the same back-test.
2. **Pace flags by week instead of by day**: measure how many false alarms a weekly check with
   the same +-10% band raises, against the daily check.
3. **Per-channel conversions path on real data**: find a public export with platform-reported
   conversions (and its licence) to exercise channel CPA/ROAS beyond the synthetic tests.
4. **Printable HTML view of the weekly report.**
5. **Accessibility**: table view toggle for every chart, keyboard filters, dark mode validated
   against the dark surface.
6. **Silence the Starlette TestClient deprecation** (httpx -> httpx2) once the pinned versions allow it.
