"""Write data/sample/messy_meta_export.csv: real sample rows in a Meta Ads Manager-like
layout, with a few deliberate errors so the importer's checks can be seen working.

The rows are brand-ac9965a4's meta_facebook and meta_instagram days from
2023-12-25 to 2024-01-07 (real values). Alterations, all listed in the file header:
  * 2024-01-03 instagram: spend made negative
  * 2024-01-04 facebook: clicks replaced by 'n/a'
  * 2024-01-05 instagram: currency changed to GBP
  * 2024-01-06 facebook: link clicks set above impressions
  * 2024-01-02 facebook: the line appears twice (exact duplicate)
  * a 'Total' line at the end, as Ads Manager adds
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desk import conjura  # noqa: E402
from desk.sample import MESSY_CSV, SAMPLE_CSV  # noqa: E402

PLATFORM = {"meta_facebook": "facebook", "meta_instagram": "instagram"}


def main() -> None:
    rows = [r for r in conjura.to_channel_rows(conjura.read_wide(SAMPLE_CSV))
            if r["account"] == "brand-ac9965a4" and r["channel"] in PLATFORM
            and "2023-12-25" <= r["date"] <= "2024-01-07"]
    out = []
    for r in rows:
        line = {"Reporting starts": r["date"], "Platform": PLATFORM[r["channel"]],
                "Currency": r["currency"], "Amount spent (USD)": f"${r['spend']:,.2f}",
                "Impressions": f"{r['impressions']:,}", "Link clicks": str(r["clicks"])}
        key = (r["date"], PLATFORM[r["channel"]])
        if key == ("2024-01-03", "instagram"):
            line["Amount spent (USD)"] = f"-{r['spend']:.2f}"
        elif key == ("2024-01-04", "facebook"):
            line["Link clicks"] = "n/a"
        elif key == ("2024-01-05", "instagram"):
            line["Currency"] = "GBP"
        elif key == ("2024-01-06", "facebook"):
            line["Link clicks"] = str(r["impressions"] + 10)
        out.append(line)
        if key == ("2024-01-02", "facebook"):
            out.append(dict(line))
    total = sum(r["spend"] for r in rows)
    out.append({"Reporting starts": "Total", "Platform": "", "Currency": "USD",
                "Amount spent (USD)": f"${total:,.2f}", "Impressions": "", "Link clicks": ""})
    header = [l for l in __doc__.strip().splitlines()]
    with open(MESSY_CSV, "w", newline="", encoding="utf-8") as fh:
        for l in header:
            fh.write(f"# {l}\n")
        writer = csv.DictWriter(fh, fieldnames=list(out[0]))
        writer.writeheader()
        writer.writerows(out)
    print(f"{len(out)} lines -> {MESSY_CSV}")


if __name__ == "__main__":
    main()
