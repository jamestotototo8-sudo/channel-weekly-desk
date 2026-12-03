"""Import spend exports and outcome files from CSV or .xlsx (Google Sheets and Excel exports).

Steps, in order:
1. read     CSV (comma, semicolon or tab; UTF-8 or Latin-1) or the first sheet of an .xlsx
2. map      match the file's headers to our fields (aliases, or a mapping the user gives)
3. validate parse every row; a row that fails is rejected with a reason, never guessed
4. dedupe   a row whose key (account, date[, channel]) is already in this file or in the
            database is a duplicate if its values match, and rejected if they differ
5. load     accepted rows are inserted in one transaction
6. reconcile source money total = loaded + rejected + duplicate (for rows whose money
            cell could be read); the rejected rows are kept as a CSV with reasons
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
import sqlite3
from dataclasses import dataclass, field

from openpyxl import load_workbook

from .conjura import PAID_CHANNELS

# ---------------------------------------------------------------- field specs

KINDS = {
    "channel": {
        "required": ["date", "channel", "spend", "impressions", "clicks"],
        "optional": ["account", "currency", "conversions", "conversion_value"],
        "key": ("account", "date", "channel"),
        "money": "spend",
        "table": "channel_daily",
        "columns": ["account", "date", "channel", "spend", "impressions", "clicks",
                    "conversions", "conversion_value"],
    },
    "outcomes": {
        "required": ["date", "purchases", "revenue"],
        "optional": ["account", "currency", "new_customer_purchases", "nonpaid_visits"],
        "key": ("account", "date"),
        "money": "revenue",
        "table": "outcomes_daily",
        "columns": ["account", "date", "purchases", "new_customer_purchases", "revenue",
                    "nonpaid_visits"],
    },
}

# Header spellings seen in Google Ads, Meta Ads Manager, TikTok and hand-made sheets.
ALIASES = {
    "date": ["date", "day", "date day", "reporting starts", "stat time day", "date start"],
    "account": ["account", "account name", "brand", "client"],
    "channel": ["channel", "platform", "publisher platform", "network", "source"],
    "spend": ["spend", "cost", "amount spent", "amount spend", "spend usd", "cost usd"],
    "impressions": ["impressions", "impr", "impr."],
    "clicks": ["clicks", "link clicks", "clicks all"],
    "currency": ["currency", "currency code"],
    "conversions": ["conversions", "conv", "results", "purchases attributed"],
    "conversion_value": ["conversion value", "conv value", "purchase conversion value", "purchases value"],
    "purchases": ["purchases", "orders", "all purchases", "transactions"],
    "new_customer_purchases": ["new customer purchases", "first purchases", "new customers"],
    "revenue": ["revenue", "sales", "net revenue", "net sales"],
    "nonpaid_visits": ["nonpaid visits", "non paid visits", "organic visits"],
}

CHANNEL_ALIASES = {
    "facebook": "meta_facebook", "fb": "meta_facebook", "meta facebook": "meta_facebook",
    "instagram": "meta_instagram", "ig": "meta_instagram", "meta instagram": "meta_instagram",
    "audience network": "meta_other", "messenger": "meta_other", "meta other": "meta_other",
    "google search": "google_paid_search", "search": "google_paid_search",
    "google paid search": "google_paid_search", "shopping": "google_shopping",
    "google shopping": "google_shopping", "performance max": "google_pmax", "pmax": "google_pmax",
    "google pmax": "google_pmax", "display": "google_display", "google display": "google_display",
    "youtube": "google_video", "video": "google_video", "google video": "google_video",
    "tiktok": "tiktok", "tik tok": "tiktok",
}

INTEGER_FIELDS = {"impressions", "clicks", "purchases", "new_customer_purchases", "nonpaid_visits"}
MONEY_FIELDS = {"spend", "revenue", "conversion_value"}
DATE_FORMATS = {"auto": None, "DD/MM/YYYY": "%d/%m/%Y", "MM/DD/YYYY": "%m/%d/%Y"}


class ImportError_(ValueError):
    """The file as a whole cannot be imported (unreadable, or a required column is missing)."""


class RowError(ValueError):
    """One row cannot be loaded. `code` groups reasons for the reconciliation table."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


PREVIEW_ROWS = 10  # accepted rows shown by a dry run


def norm(text: str) -> str:
    """'Amount spent (USD)' -> 'amount spent usd'."""
    return re.sub(r"[^a-z0-9.]+", " ", str(text).lower()).replace(".", " ").strip()


def channel_key(text: str) -> str | None:
    n = norm(text)
    if n.replace(" ", "_") in PAID_CHANNELS:
        return n.replace(" ", "_")
    return CHANNEL_ALIASES.get(n)


# ---------------------------------------------------------------- 1. read

def read_table(filename: str, data: bytes) -> tuple[list[str], list[list[str]]]:
    """Return (headers, rows of strings). Lines starting with '#' before the header are skipped."""
    if filename.lower().endswith((".xlsx", ".xlsm")):
        return _read_xlsx(data)
    if filename.lower().endswith(".xls"):
        raise ImportError_("old .xls files are not supported; save as .xlsx or CSV")
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    lines = text.splitlines()
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith("#")):
        lines.pop(0)
    if not lines:
        raise ImportError_("the file is empty")
    try:
        dialect = csv.Sniffer().sniff(lines[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(lines, dialect))
    return [h.strip() for h in rows[0]], rows[1:]


def _cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    return str(v)


def _read_xlsx(data: bytes) -> tuple[list[str], list[list[str]]]:
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several types for a bad file
        raise ImportError_(f"could not open the workbook: {exc.__class__.__name__}") from exc
    ws = wb.worksheets[0]
    rows = [[_cell_text(v) for v in r] for r in ws.iter_rows(values_only=True)]
    wb.close()
    while rows and not any(c.strip() for c in rows[0]):
        rows.pop(0)
    if not rows:
        raise ImportError_("the first sheet is empty")
    return [h.strip() for h in rows[0]], rows[1:]


# ---------------------------------------------------------------- 2. map

def map_columns(headers: list[str], kind: str, mapping: dict[str, str] | None = None) -> dict[str, int]:
    """field -> column index. A user mapping wins over the aliases."""
    spec = KINDS[kind]
    normed = [norm(h) for h in headers]
    out: dict[str, int] = {}
    for fld, header in (mapping or {}).items():
        if fld not in spec["required"] + spec["optional"]:
            raise ImportError_(f"'{fld}' is not a field of a {kind} file")
        if norm(header) not in normed:
            raise ImportError_(f"mapped column '{header}' is not in the file")
        out[fld] = normed.index(norm(header))
    for fld in spec["required"] + spec["optional"]:
        if fld in out:
            continue
        for alias in ALIASES[fld]:
            hits = [i for i, h in enumerate(normed) if h == norm(alias) or
                    (fld in MONEY_FIELDS and h.startswith(norm(alias) + " ") and _header_currency(headers[i]))]
            if hits:
                out[fld] = hits[0]
                break
    return out


def _header_currency(header: str) -> str | None:
    """'Amount spent (USD)' -> 'USD'."""
    m = re.search(r"\(([A-Za-z]{3})\)\s*$", header.strip())
    return m.group(1).upper() if m else None


# ---------------------------------------------------------------- 3. validate

def parse_date(text: str, date_format: str = "auto") -> str:
    text = text.strip()
    if not text:
        raise RowError("missing date", "missing date")
    fmt = DATE_FORMATS.get(date_format)
    try:
        if fmt:
            return dt.datetime.strptime(text, fmt).date().isoformat()
        return dt.date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        hint = "" if fmt else "; dates must be YYYY-MM-DD, or choose a date format on upload"
        raise RowError("bad date", f"unrecognised date '{text}'{hint}") from None


def parse_number(text: str, fld: str) -> float | None:
    """'$1,234.50' -> 1234.5. Blank or '--' -> None."""
    t = text.strip().replace(" ", "")
    if t in ("", "-", "--"):
        return None
    t = re.sub(r"^[A-Z]{3}\s*|[$£€]", "", t).replace(",", "").strip()
    try:
        value = float(t)
    except ValueError:
        raise RowError("not a number", f"{fld} '{text.strip()}' is not a number") from None
    if value < 0:
        raise RowError("negative value", f"{fld} is negative ({value:g})")
    if fld in INTEGER_FIELDS and value != int(value):
        raise RowError("not a whole number", f"{fld} '{text.strip()}' is not a whole number")
    return value


@dataclass
class ImportResult:
    import_id: int | None
    filename: str
    kind: str
    rows_read: int = 0
    accepted: int = 0
    rejected: int = 0
    duplicates: int = 0
    source_money: float = 0.0
    loaded_money: float = 0.0
    rejected_money: float = 0.0
    duplicate_money: float = 0.0
    unparsed_money: int = 0
    reasons: dict[str, int] = field(default_factory=dict)
    rejects: list[dict] = field(default_factory=list)
    columns: dict[str, str] = field(default_factory=dict)
    preview: list[dict] = field(default_factory=list)  # first accepted rows, as they would be loaded

    @property
    def reconciles(self) -> bool:
        return abs(self.source_money - (self.loaded_money + self.rejected_money + self.duplicate_money)) < 0.005

    def as_dict(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if k != "rejects"}
        d["reconciles"] = self.reconciles
        d["rejects_preview"] = self.rejects[:20]
        return d


def _validate_row(cells: list[str], cols: dict[str, int], kind: str, defaults: dict,
                  known_accounts: dict[str, str], date_format: str) -> dict:
    spec = KINDS[kind]

    def cell(fld):
        i = cols.get(fld)
        return cells[i] if i is not None and i < len(cells) else ""

    rec: dict = {"date": parse_date(cell("date"), date_format)}
    account = cell("account").strip() or defaults.get("account") or ""
    if not account:
        raise RowError("missing account", "missing account; choose one on upload")
    if account not in known_accounts:
        raise RowError("unknown account", f"unknown account '{account}'")
    rec["account"] = account
    currency = (cell("currency").strip() or defaults.get("currency") or "").upper()
    if not currency:
        raise RowError("missing currency", "currency not stated in the file; choose it on upload")
    if currency != known_accounts[account]:
        raise RowError("currency mismatch", f"currency {currency} does not match the account currency "
                         f"{known_accounts[account]}; convert before importing")
    if kind == "channel":
        raw = cell("channel").strip() or defaults.get("channel") or ""
        if not raw:
            raise RowError("missing channel", "missing channel")
        ch = channel_key(raw)
        if ch is None:
            raise RowError("unknown channel", f"unknown channel '{raw}'")
        rec["channel"] = ch
    for fld in spec["required"] + spec["optional"]:
        if fld in ("date", "account", "currency", "channel"):
            continue
        value = parse_number(cell(fld), fld)
        if value is None and fld in spec["required"]:
            raise RowError("missing value", f"missing {fld}")
        rec[fld] = value
    if kind == "channel":
        rec["spend"] = round(rec["spend"], 2)
        rec["impressions"], rec["clicks"] = int(rec["impressions"]), int(rec["clicks"])
        if rec["clicks"] > rec["impressions"]:
            raise RowError("clicks above impressions", f"more clicks ({rec['clicks']}) than impressions ({rec['impressions']})")
        if (rec["conversions"] is None) != (rec["conversion_value"] is None):
            raise RowError("half-filled conversions", "conversions and conversion_value must both be given or both be blank")
    else:
        rec["revenue"] = round(rec["revenue"], 2)
        for f in ("purchases", "new_customer_purchases", "nonpaid_visits"):
            rec[f] = int(rec[f] or 0)
    return rec


def _money_cell(cells: list[str], cols: dict[str, int], money: str) -> float | None:
    i = cols.get(money)
    if i is None or i >= len(cells):
        return None
    try:
        return parse_number(cells[i], money)
    except RowError as exc:
        # a negative amount is still an amount that left the source file
        m = re.search(r"negative \((-?[\d.e+-]+)\)", str(exc))
        return float(m.group(1)) if m else None


# ---------------------------------------------------------------- 4-6. dedupe, load, reconcile

def import_file(conn: sqlite3.Connection, filename: str, data: bytes, kind: str = "channel", *,
                account: str | None = None, channel: str | None = None, currency: str | None = None,
                mapping: dict[str, str] | None = None, date_format: str = "auto",
                dry_run: bool = False) -> ImportResult:
    """Validate, deduplicate and load a file. With dry_run=True nothing is written: the result
    shows what an import would do (counts, reconciliation, the first rows as mapped)."""
    if kind not in KINDS:
        raise ImportError_(f"unknown import kind '{kind}'")
    if date_format not in DATE_FORMATS:
        raise ImportError_(f"unknown date format '{date_format}'")
    spec = KINDS[kind]
    headers, rows = read_table(filename, data)
    cols = map_columns(headers, kind, mapping)
    defaults = {"account": account, "channel": channel, "currency": currency}
    if "currency" not in cols and not currency:
        money_header = headers[cols[spec["money"]]] if spec["money"] in cols else ""
        defaults["currency"] = _header_currency(money_header)
    missing = [f for f in spec["required"] if f not in cols and not (f == "channel" and channel)]
    if missing:
        raise ImportError_(
            f"required column(s) not found: {', '.join(missing)}. Columns in the file: {', '.join(headers)}"
        )

    known = {r["key"]: r["currency"] for r in conn.execute("SELECT key, currency FROM accounts")}
    res = ImportResult(None, filename, kind, columns={f: headers[i] for f, i in cols.items()})
    key_fields = spec["key"]
    value_fields = [c for c in spec["columns"] if c not in key_fields]
    seen: dict[tuple, dict] = {}
    accepted: list[dict] = []
    money = spec["money"]

    def reject(line_no, cells, code, reason, amount):
        res.rejected += 1
        res.reasons[code] = res.reasons.get(code, 0) + 1
        res.rejected_money += amount or 0.0
        res.rejects.append({"line": line_no, "reason": reason,
                            **{h or f"column {i + 1}": (cells[i] if i < len(cells) else "")
                               for i, h in enumerate(headers)}})

    for n, cells in enumerate(rows):
        line_no = n + 2  # header is line 1 of the table
        if not any(c.strip() for c in cells):
            continue
        res.rows_read += 1
        amount = _money_cell(cells, cols, money)
        if amount is None:
            res.unparsed_money += 1
        res.source_money += amount or 0.0
        try:
            rec = _validate_row(cells, cols, kind, defaults, known, date_format)
        except RowError as exc:
            reject(line_no, cells, exc.code, str(exc), amount)
            continue
        key = tuple(rec[k] for k in key_fields)
        if key in seen:
            if all(seen[key][f] == rec[f] for f in value_fields):
                res.duplicates += 1
                res.duplicate_money += rec[money]
            else:
                reject(line_no, cells, "conflicts within file", "differs from an earlier row in this file for the same key", amount)
            continue
        seen[key] = rec
        where = " AND ".join(f"{k} = ?" for k in key_fields)
        existing = conn.execute(f"SELECT * FROM {spec['table']} WHERE {where}", key).fetchone()
        if existing is not None:
            if all(_same(existing[f], rec[f]) for f in value_fields):
                res.duplicates += 1
                res.duplicate_money += rec[money]
            else:
                reject(line_no, cells, "conflicts with loaded row", f"differs from a row already loaded by import #{existing['import_id']}; "
                                       "delete that import first to replace it", amount)
            continue
        accepted.append(rec)

    res.accepted = len(accepted)
    res.loaded_money = sum(r[money] for r in accepted)
    for attr in ("source_money", "loaded_money", "rejected_money", "duplicate_money"):
        setattr(res, attr, round(getattr(res, attr), 2))
    res.preview = [{c: r.get(c) for c in spec["columns"]} for r in accepted[:PREVIEW_ROWS]]
    if dry_run:
        return res

    with conn:
        cur = conn.execute(
            "INSERT INTO imports(filename, kind, created_at, rows_read, accepted, rejected, duplicates, "
            "source_money, loaded_money, rejected_money, duplicate_money, unparsed_money, rejects_csv) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (filename, kind, dt.datetime.now().isoformat(timespec="seconds"), res.rows_read, res.accepted,
             res.rejected, res.duplicates, res.source_money, res.loaded_money, res.rejected_money,
             res.duplicate_money, res.unparsed_money, rejects_to_csv(res.rejects, headers)),
        )
        res.import_id = cur.lastrowid
        columns = spec["columns"] + ["import_id"]
        conn.executemany(
            f"INSERT INTO {spec['table']}({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
            [tuple(r.get(c) for c in spec["columns"]) + (res.import_id,) for r in accepted],
        )
    return res


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) < 1e-9


def rejects_to_csv(rejects: list[dict], headers: list[str]) -> str:
    buf = io.StringIO()
    cols = ["line", "reason"] + [h or f"column {i + 1}" for i, h in enumerate(headers)]
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rejects)
    return buf.getvalue()


def list_imports(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, filename, kind, created_at, rows_read, accepted, rejected, duplicates, source_money, "
        "loaded_money, rejected_money, duplicate_money, unparsed_money FROM imports ORDER BY id")]


def rejected_csv(conn: sqlite3.Connection, import_id: int) -> str | None:
    row = conn.execute("SELECT rejects_csv FROM imports WHERE id = ?", (import_id,)).fetchone()
    return row["rejects_csv"] if row else None


def delete_import(conn: sqlite3.Connection, import_id: int) -> int:
    """Undo an import: remove the rows it loaded. Returns the number of rows removed."""
    with conn:
        n = conn.execute("DELETE FROM channel_daily WHERE import_id = ?", (import_id,)).rowcount
        n += conn.execute("DELETE FROM outcomes_daily WHERE import_id = ?", (import_id,)).rowcount
        conn.execute("DELETE FROM imports WHERE id = ?", (import_id,))
    return n
