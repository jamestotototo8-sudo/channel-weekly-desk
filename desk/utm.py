"""UTM link builder and checker, tied to the campaign plan.

Naming rules (the usual reason UTM reports split one campaign into several rows):
* utm_source, utm_medium and utm_campaign are required;
* values are lowercase letters, digits, '_', '-' or '.', with no spaces;
* utm_medium is one of ALLOWED_MEDIUMS;
* utm_campaign must be the utm_campaign of a planned campaign for the account.

The builder keeps a link's existing query parameters and #fragment, replaces any
utm_* already present (with a warning) and percent-encodes values.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

DEFAULT_SOURCE_MEDIUM = {
    "google_paid_search": ("google", "cpc"),
    "google_shopping": ("google", "cpc"),
    "google_pmax": ("google", "cpc"),
    "google_display": ("google", "display"),
    "google_video": ("youtube", "video"),
    "meta_facebook": ("facebook", "paid_social"),
    "meta_instagram": ("instagram", "paid_social"),
    "meta_other": ("meta", "paid_social"),
    "tiktok": ("tiktok", "paid_social"),
}
ALLOWED_MEDIUMS = {"cpc", "display", "video", "paid_social", "email", "affiliate", "referral", "social"}
UTM_KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"]
VALUE = re.compile(r"^[a-z0-9._-]+$")


def _value_problems(key: str, value: str) -> list[str]:
    problems = []
    if value != value.strip() or " " in value:
        problems.append(f"{key} contains spaces ('{value}'); use '_' or '-'")
    if value.lower() != value:
        problems.append(f"{key} has capital letters ('{value}'); reports treat 'Spring' and 'spring' as two campaigns")
    if value and not problems and not VALUE.match(value):
        problems.append(f"{key} '{value}' has characters other than a-z, 0-9, '_', '-', '.'")
    return problems


def check_params(params: dict[str, str], known_campaigns: set[str] | None = None) -> list[str]:
    """Naming-rule violations for a set of utm_* values (empty list = all good)."""
    errors = []
    for key in ("utm_source", "utm_medium", "utm_campaign"):
        if not params.get(key):
            errors.append(f"{key} is missing")
    for key in UTM_KEYS:
        if params.get(key):
            errors += _value_problems(key, params[key])
    medium = params.get("utm_medium")
    if medium and medium not in ALLOWED_MEDIUMS:
        errors.append(f"utm_medium '{medium}' is not one of: {', '.join(sorted(ALLOWED_MEDIUMS))}")
    camp = params.get("utm_campaign")
    if camp and known_campaigns is not None and camp not in known_campaigns:
        errors.append(f"utm_campaign '{camp}' is not a planned campaign for this account")
    return errors


def _check_base(url: str) -> list[str]:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return [f"'{url}' is not a full http(s) address"]
    return []


def build_link(base_url: str, utm_campaign: str, channel: str | None = None, *, source: str | None = None,
               medium: str | None = None, content: str | None = None, term: str | None = None,
               known_campaigns: set[str] | None = None) -> dict:
    """Return {'url', 'errors', 'warnings', 'params'}. 'url' is None when there are errors."""
    errors = _check_base(base_url)
    warnings: list[str] = []
    default_source, default_medium = DEFAULT_SOURCE_MEDIUM.get(channel or "", (None, None))
    params = {"utm_source": source or default_source, "utm_medium": medium or default_medium,
              "utm_campaign": utm_campaign, "utm_content": content, "utm_term": term}
    params = {k: v for k, v in params.items() if v}
    errors += check_params(params, known_campaigns)
    if errors:
        return {"url": None, "errors": errors, "warnings": warnings, "params": params}

    parts = urlsplit(base_url.strip())
    existing = parse_qsl(parts.query, keep_blank_values=True)
    kept = []
    for k, v in existing:
        if k.lower() in UTM_KEYS:
            warnings.append(f"replaced existing {k}={v}")
        else:
            kept.append((k, v))
    query = urlencode(kept + [(k, params[k]) for k in UTM_KEYS if k in params], quote_via=quote)
    url = urlunsplit((parts.scheme, parts.netloc, parts.path or "/", query, parts.fragment))
    return {"url": url, "errors": [], "warnings": warnings, "params": params}


def check_link(url: str, known_campaigns: set[str] | None = None) -> dict:
    """Check a link someone already built. Returns {'params', 'errors'}."""
    errors = _check_base(url)
    parts = urlsplit(url.strip())
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    params: dict[str, str] = {}
    for k, v in pairs:
        if k.lower() in UTM_KEYS:
            if k != k.lower():
                errors.append(f"parameter name '{k}' should be lowercase '{k.lower()}'")
            if k.lower() in params:
                errors.append(f"{k.lower()} appears more than once")
            params[k.lower()] = v
    if "utm_" in parts.fragment:
        errors.append("utm parameters are inside the #fragment, where analytics tools do not read them")
    errors += check_params(params, known_campaigns)
    return {"params": params, "errors": errors}
