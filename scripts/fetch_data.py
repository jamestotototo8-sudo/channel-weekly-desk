"""Download the Conjura MMM dataset from figshare and cut the small sample committed to the repo.

Usage:
    python scripts/fetch_data.py            # download (if needed), verify, cut sample
    python scripts/fetch_data.py --offline  # re-cut the sample from data/raw only

Source: https://figshare.com/articles/dataset/25314841 (CC BY 4.0)
Citation: Anderson, Anthony (2024). Multi-Region Marketing Mix Modelling (MMM)
Dataset for Several eCommerce Brands. figshare. Dataset.
https://doi.org/10.6084/m9.figshare.25314841.v3

The full file (about 37 MB) stays in data/raw/, which git ignores. The sample keeps
the original columns for three brand time series and every complete ISO week from
Monday 4 October 2021 (or the brand's first complete week, if later) to its last
complete week, so the tests and the demo run offline. That covers two November-December
peaks with the year before them in the sample: 2023, on which the seasonal spread rule
was chosen, and 2022, which can then test it out of sample.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desk import conjura  # noqa: E402

API_URL = "https://api.figshare.com/v2/articles/25314841"
RAW_DIR = ROOT / "data" / "raw"
SAMPLE_DIR = ROOT / "data" / "sample"
DATA_FILE = "conjura_mmm_data.csv"

# Three time series picked for channel variety: two USD brands with 8 paid
# channels (one with TikTok) and one GBP brand, so the currency check has work to do.
SAMPLE_SERIES = [
    "ac9965a4cc73306fa9e4fcc0ac581eb5",
    "3340d86d751fe8213235565e69512aa2",
    "cea862c0fa5df8b9977ed673946a1cd7",
]
SAMPLE_FROM = dt.date(2021, 10, 4)  # a Monday, four weeks before the 2021 peak months


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "channel-weekly-desk-fetch"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def download() -> dict:
    record = json.loads(_get(API_URL))
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    files = {}
    for f in record["files"]:
        target = RAW_DIR / f["name"]
        if not target.exists() or hashlib.md5(target.read_bytes()).hexdigest() != f["computed_md5"]:
            print(f"downloading {f['name']} ({f['size']} bytes)")
            target.write_bytes(_get(f["download_url"]))
        data = target.read_bytes()
        md5 = hashlib.md5(data).hexdigest()
        if md5 != f["computed_md5"]:
            raise SystemExit(f"checksum mismatch for {f['name']}: {md5} != {f['computed_md5']}")
        files[f["name"]] = {
            "download_url": f["download_url"],
            "md5": md5,
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
        }
    return {
        "title": record["title"],
        "doi": record.get("doi"),
        "licence": record["license"]["name"],
        "licence_url": record["license"]["url"],
        "published": record.get("published_date"),
        "files": files,
    }


def complete_weeks(dates: list[str], not_before: dt.date) -> tuple[str, str]:
    """First Monday on or after both `not_before` and the first date, to the last Sunday in `dates`:
    whole ISO weeks only."""
    first, last = dt.date.fromisoformat(min(dates)), dt.date.fromisoformat(max(dates))
    first = max(first, not_before)
    start = first + dt.timedelta(days=(7 - first.weekday()) % 7)  # forward to Monday
    end = last - dt.timedelta(days=(last.isoweekday() % 7))       # back to Sunday
    return start.isoformat(), end.isoformat()


def cut_sample(raw_csv: Path) -> list[dict]:
    with open(raw_csv, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fieldnames = reader.fieldnames
        rows = [r for r in reader if r["MMM_TIMESERIES_ID"] in SAMPLE_SERIES]
    keep = []
    for series in SAMPLE_SERIES:
        mine = [r for r in rows if r["MMM_TIMESERIES_ID"] == series]
        start, end = complete_weeks([r["DATE_DAY"] for r in mine], SAMPLE_FROM)
        keep += sorted((r for r in mine if start <= r["DATE_DAY"] <= end), key=lambda r: r["DATE_DAY"])
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    with open(SAMPLE_DIR / "conjura_sample.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(keep)
    return keep


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", help="skip the download, use data/raw")
    args = parser.parse_args()
    source = SAMPLE_DIR / "SOURCE.json"
    if args.offline:  # keep the download record, refresh only the sample fields
        meta = json.loads(source.read_text())
    else:
        meta = download()
        meta["retrieved"] = dt.date.today().isoformat()
    rows = cut_sample(RAW_DIR / DATA_FILE)
    sample_bytes = (SAMPLE_DIR / "conjura_sample.csv").read_bytes()
    meta.update(
        {
            "source_page": "https://figshare.com/articles/dataset/25314841",
            "api_record": API_URL,
            "sample_series": SAMPLE_SERIES,
            "sample_from": SAMPLE_FROM.isoformat(),
            "sample_rows": len(rows),
            "sample_sha256": hashlib.sha256(sample_bytes).hexdigest(),
            "accounts": conjura.accounts(rows),
        }
    )
    source.write_text(json.dumps(meta, indent=2) + "\n")
    print(f"sample: {len(rows)} rows -> {SAMPLE_DIR / 'conjura_sample.csv'}")
    for key, acc in meta["accounts"].items():
        n = [r for r in rows if conjura.account_key(r) == key]
        print(f"  {acc['label']}: {n[0]['DATE_DAY']} .. {n[-1]['DATE_DAY']} ({len(n)} days)")


if __name__ == "__main__":
    main()
