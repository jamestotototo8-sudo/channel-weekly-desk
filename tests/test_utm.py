"""UTM builder and checker tests (synthetic URLs)."""
from desk import utm

KNOWN = {"tiktok_2024_03", "spring_search"}


def test_build_uses_channel_defaults_and_order():
    r = utm.build_link("https://shop.example.com/sale", "tiktok_2024_03", "tiktok", known_campaigns=KNOWN)
    assert r["errors"] == []
    assert r["url"] == ("https://shop.example.com/sale?utm_source=tiktok&utm_medium=paid_social"
                        "&utm_campaign=tiktok_2024_03")


def test_existing_query_and_fragment_are_kept():
    r = utm.build_link("https://shop.example.com/p?id=42&color=red#reviews", "spring_search",
                       "google_paid_search", content="ad_1", known_campaigns=KNOWN)
    assert r["url"] == ("https://shop.example.com/p?id=42&color=red&utm_source=google&utm_medium=cpc"
                        "&utm_campaign=spring_search&utm_content=ad_1#reviews")


def test_existing_utm_is_replaced_with_warning():
    r = utm.build_link("https://shop.example.com/?utm_source=newsletter&x=1", "spring_search",
                       "google_paid_search", known_campaigns=KNOWN)
    assert r["warnings"] == ["replaced existing utm_source=newsletter"]
    assert r["url"].count("utm_source=") == 1 and "x=1" in r["url"]


def test_existing_params_stay_encoded_and_plus_is_refused():
    # the page's own parameters keep their meaning: a space stays %20, '&' inside a value stays %26
    r = utm.build_link("https://shop.example.com/search?q=red%20shoes&brand=a%26b", "spring_search",
                       "google_paid_search", known_campaigns=KNOWN)
    assert r["url"].startswith("https://shop.example.com/search?q=red%20shoes&brand=a%26b&utm_source=google")
    # '+' reads as a space in many query parsers, so it is not an allowed utm character
    bad = utm.build_link("https://shop.example.com", "spring_search", "google_paid_search",
                         term="shoes+socks", known_campaigns=KNOWN)
    assert bad["url"] is None and "characters other than" in bad["errors"][0]
    ok = utm.build_link("https://shop.example.com", "spring_search", "google_paid_search",
                        term="shoes.socks", known_campaigns=KNOWN)
    assert ok["url"] == ("https://shop.example.com/?utm_source=google&utm_medium=cpc"
                         "&utm_campaign=spring_search&utm_term=shoes.socks")


def test_naming_rule_violations():
    r = utm.build_link("https://shop.example.com", "Spring Sale", source="Facebook", medium="paid social",
                       known_campaigns=KNOWN)
    assert r["url"] is None
    text = " | ".join(r["errors"])
    for part in ("utm_source has capital letters", "utm_medium contains spaces",
                 "utm_campaign contains spaces", "utm_campaign has capital letters",
                 "utm_medium 'paid social' is not one of", "'Spring Sale' is not a planned campaign"):
        assert part in text


def test_unplanned_campaign_and_bad_base():
    r = utm.build_link("shop.example.com/x", "black_friday", "tiktok", known_campaigns=KNOWN)
    assert "'shop.example.com/x' is not a full http(s) address" in r["errors"]
    assert "utm_campaign 'black_friday' is not a planned campaign for this account" in r["errors"]


def test_check_link_finds_problems():
    r = utm.check_link("https://x.example/?UTM_Source=google&utm_source=google&utm_medium=cpc#utm_campaign=a")
    assert "parameter name 'UTM_Source' should be lowercase 'utm_source'" in r["errors"]
    assert "utm_source appears more than once" in r["errors"]
    assert "utm parameters are inside the #fragment, where analytics tools do not read them" in r["errors"]
    assert "utm_campaign is missing" in r["errors"]


def test_check_link_round_trip():
    built = utm.build_link("https://shop.example.com/a?b=1#c", "spring_search", "meta_facebook",
                           known_campaigns=KNOWN)
    assert utm.check_link(built["url"], KNOWN) == {
        "params": {"utm_source": "facebook", "utm_medium": "paid_social", "utm_campaign": "spring_search"},
        "errors": []}
