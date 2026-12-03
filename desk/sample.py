"""Load the committed real sample into a database through the normal importer.

The demo holds back the last week (2024-01-01 to 2024-01-07) of the two Meta
channels for brand-ac9965a4. That week arrives later as the "messy" Meta-style
export in data/sample/messy_meta_export.csv, the way a weekly platform export
arrives in practice, so the upload screen has real work to show.
"""
from __future__ import annotations

import csv
import io
import sqlite3
from pathlib import Path

from . import conjura, db, importer

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CSV = ROOT / "data" / "sample" / "conjura_sample.csv"
MESSY_CSV = ROOT / "data" / "sample" / "messy_meta_export.csv"

HELD_BACK_ACCOUNT = "brand-ac9965a4"
HELD_BACK_CHANNELS = ("meta_facebook", "meta_instagram")
HELD_BACK_FROM = "2024-01-01"


def held_back(row: dict) -> bool:
    return (row["account"] == HELD_BACK_ACCOUNT and row["channel"] in HELD_BACK_CHANNELS
            and row["date"] >= HELD_BACK_FROM)


def _csv_bytes(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def load_sample(conn: sqlite3.Connection, hold_back: bool = True, path: Path = SAMPLE_CSV):
    """Create the sample accounts and import channel and outcome rows. Returns both ImportResults."""
    wide = conjura.read_wide(path)
    for key, acc in conjura.accounts(wide).items():
        db.ensure_account(conn, key, acc["label"], acc["currency"])
    channel_rows = [r for r in conjura.to_channel_rows(wide) if not (hold_back and held_back(r))]
    ch = importer.import_file(conn, "conjura_sample.csv (channel rows)", _csv_bytes(channel_rows), "channel")
    out = importer.import_file(conn, "conjura_sample.csv (outcome rows)",
                               _csv_bytes(conjura.to_outcome_rows(wide)), "outcomes")
    return ch, out


def load_demo(conn: sqlite3.Connection) -> dict:
    """Sample data plus an illustrative monthly plan for each account (see plan.build_demo_plan)."""
    from . import plan

    ch, out = load_sample(conn)
    campaigns = sum(len(plan.build_demo_plan(conn, a["key"])) for a in db.accounts(conn))
    return {"channel_import": ch, "outcome_import": out, "campaigns": campaigns}
