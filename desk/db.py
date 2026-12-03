"""SQLite schema and connection helper (standard library sqlite3 only)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    key       TEXT PRIMARY KEY,
    label     TEXT NOT NULL,
    currency  TEXT NOT NULL
);

-- One row per account, day and paid channel. conversions / conversion_value are
-- NULL when the source only records purchases for the whole business.
CREATE TABLE IF NOT EXISTS channel_daily (
    account          TEXT NOT NULL REFERENCES accounts(key),
    date             TEXT NOT NULL,
    channel          TEXT NOT NULL,
    spend            REAL NOT NULL,
    impressions      INTEGER NOT NULL,
    clicks           INTEGER NOT NULL,
    conversions      REAL,
    conversion_value REAL,
    import_id        INTEGER NOT NULL REFERENCES imports(id),
    PRIMARY KEY (account, date, channel)
);

-- Business-wide outcomes per account and day.
CREATE TABLE IF NOT EXISTS outcomes_daily (
    account                TEXT NOT NULL REFERENCES accounts(key),
    date                   TEXT NOT NULL,
    purchases              INTEGER NOT NULL,
    new_customer_purchases INTEGER NOT NULL,
    revenue                REAL NOT NULL,
    nonpaid_visits         INTEGER NOT NULL,
    import_id              INTEGER NOT NULL REFERENCES imports(id),
    PRIMARY KEY (account, date)
);

CREATE TABLE IF NOT EXISTS imports (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    filename       TEXT NOT NULL,
    kind           TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    rows_read      INTEGER NOT NULL,
    accepted       INTEGER NOT NULL,
    rejected       INTEGER NOT NULL,
    duplicates     INTEGER NOT NULL,
    source_money   REAL NOT NULL,
    loaded_money   REAL NOT NULL,
    rejected_money REAL NOT NULL,
    duplicate_money REAL NOT NULL,
    unparsed_money INTEGER NOT NULL,
    rejects_csv    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS campaigns (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    account       TEXT NOT NULL REFERENCES accounts(key),
    name          TEXT NOT NULL,
    channel       TEXT NOT NULL,
    budget        REAL NOT NULL,
    start_date    TEXT NOT NULL,
    end_date      TEXT NOT NULL,
    owner         TEXT NOT NULL,
    status        TEXT NOT NULL,
    utm_campaign  TEXT NOT NULL,
    note          TEXT NOT NULL DEFAULT '',
    UNIQUE (account, utm_campaign)
);

-- Who changed which field of a campaign, when, and why. Status changes are logged too.
CREATE TABLE IF NOT EXISTS campaign_changes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id  INTEGER NOT NULL REFERENCES campaigns(id),
    changed_at   TEXT NOT NULL,
    changed_by   TEXT NOT NULL,
    field        TEXT NOT NULL,
    old_value    TEXT NOT NULL,
    new_value    TEXT NOT NULL,
    reason       TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS channel_daily_by_import ON channel_daily(import_id);
CREATE INDEX IF NOT EXISTS outcomes_daily_by_import ON outcomes_daily(import_id);
"""


def connect(path: str | Path = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def ensure_account(conn: sqlite3.Connection, key: str, label: str, currency: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO accounts(key, label, currency) VALUES (?, ?, ?)",
        (key, label, currency.upper()),
    )
    conn.commit()


def accounts(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT key, label, currency FROM accounts ORDER BY key")]
