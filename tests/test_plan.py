"""Plan tests. Campaigns here are synthetic except the demo-plan test, which uses the real sample."""
import pytest

from desk import importer, plan

BASE = dict(account="acme", name="Spring Search", channel="google_paid_search", budget=3000,
            start_date="2024-03-01", end_date="2024-03-31", owner="Analyst A")


def test_create_and_list(conn):
    cid = plan.create_campaign(conn, **BASE)
    (c,) = plan.list_campaigns(conn, "acme")
    assert c["id"] == cid and c["status"] == "draft" and c["utm_campaign"] == "spring_search"


def test_validation_collects_every_problem(conn):
    with pytest.raises(plan.PlanError) as e:
        plan.create_campaign(conn, **dict(BASE, name="", channel="radio", budget=-1,
                                          end_date="2024-02-01", owner=""))
    msg = str(e.value)
    for part in ("name is required", "channel must be", "budget must be more than 0",
                 "end_date is before start_date", "owner is required"):
        assert part in msg


def test_overlapping_campaigns_on_one_channel_are_refused(conn):
    plan.create_campaign(conn, **BASE)
    with pytest.raises(plan.PlanError, match="overlaps 'Spring Search'"):
        plan.create_campaign(conn, **dict(BASE, name="Late March push", start_date="2024-03-31",
                                          end_date="2024-04-15"))
    # touching but not overlapping is fine, and other channels are independent
    plan.create_campaign(conn, **dict(BASE, name="April Search", start_date="2024-04-01", end_date="2024-04-30"))
    plan.create_campaign(conn, **dict(BASE, name="Spring Meta", channel="meta_facebook"))


def test_cancelled_campaign_frees_its_dates(conn):
    cid = plan.create_campaign(conn, **BASE)
    plan.change_status(conn, cid, "cancelled")
    plan.create_campaign(conn, **dict(BASE, name="Spring Search v2"))


def test_utm_campaign_must_be_unique_and_a_slug(conn):
    plan.create_campaign(conn, **BASE)
    with pytest.raises(plan.PlanError, match="already used"):
        plan.create_campaign(conn, **dict(BASE, channel="tiktok"))
    with pytest.raises(plan.PlanError, match="lowercase"):
        plan.create_campaign(conn, **dict(BASE, channel="tiktok", utm_campaign="Spring Sale"))


def test_status_transitions(conn):
    cid = plan.create_campaign(conn, **BASE)
    for s in ("planned", "active", "paused", "active", "completed"):
        assert plan.change_status(conn, cid, s)["status"] == s
    with pytest.raises(plan.PlanError, match="final status"):
        plan.change_status(conn, cid, "active")


def test_draft_cannot_jump_to_active(conn):
    cid = plan.create_campaign(conn, **BASE)
    with pytest.raises(plan.PlanError, match="allowed: cancelled, planned"):
        plan.change_status(conn, cid, "active")


def test_demo_budget_is_trailing_average_times_days(conn):
    # synthetic: 28 days at 50.00/day before 2024-03-01, then March data
    import datetime as dt
    lines = ["date,channel,spend,impressions,clicks,currency"]
    d = dt.date(2024, 2, 2)
    while d <= dt.date(2024, 3, 10):
        lines.append(f"{d},tiktok,50.00,1000,10,USD")
        d += dt.timedelta(days=1)
    importer.import_file(conn, "t.csv", "\n".join(lines).encode(), account="acme")
    (cid,) = plan.build_demo_plan(conn, "acme")
    c = plan.get_campaign(conn, cid)
    # 28 x 50 / 28 = 50/day; x 31 days = 1,550 -> rounded to nearest 100 = 1,600
    assert (c["start_date"], c["end_date"], c["budget"]) == ("2024-03-01", "2024-03-31", 1600)
    assert c["status"] == "active"  # data ends 2024-03-10, inside the month
    assert "illustrative" in c["note"]


def test_demo_plan_on_real_sample(demo):
    if not plan.list_campaigns(demo):
        for acc in ("brand-ac9965a4", "brand-3340d86d", "brand-cea862c0"):
            plan.build_demo_plan(demo, acc)
    rows = plan.list_campaigns(demo)
    assert rows and all("illustrative" in c["note"] for c in rows)
    assert {c["status"] for c in rows} == {"completed", "active"}
