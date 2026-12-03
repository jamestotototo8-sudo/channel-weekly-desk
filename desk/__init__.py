"""channel-weekly-desk: a marketing campaign tracker for weekly channel reporting.

Modules, one responsibility each:
    conjura   reshape the public figshare MMM file into channel rows and outcome rows
    metrics   metric definitions (ratios of sums) with data-requirement checks
    db        SQLite schema and connection helper
    importer  CSV/.xlsx import with column mapping, validation and reconciliation
    plan      campaigns: channel, budget, dates, owner, status changes
    pacing    spend vs budget by campaign, channel and ISO week
    funnel    impressions -> clicks -> purchases at the level the data supports
    utm       UTM link builder and checker
    report    weekly report with week-on-week changes, CSV and .xlsx export
    api       FastAPI app serving the JSON endpoints and the dashboard page
"""

__version__ = "0.1.0"
