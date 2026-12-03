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
    rows = plan.list_campaigns(demo)
    assert rows and all("illustrative" in c["note"] for c in rows)
    assert {c["status"] for c in rows} == {"completed", "active"}


def test_draft_can_change_anything_and_every_change_is_logged(conn):
    cid = plan.create_campaign(conn, **BASE)
    c = plan.update_campaign(conn, cid, {"budget": 3500, "start_date": "2024-03-04", "utm_campaign": "spring_search_v2"},
                             changed_by="Analyst A", reason="finance approved more")
    assert (c["budget"], c["start_date"], c["utm_campaign"]) == (3500.0, "2024-03-04", "spring_search_v2")
    log = plan.change_log(conn, cid)
    assert [(r["field"], r["old_value"], r["new_value"]) for r in log] == [
        ("budget", "3000.0", "3500.0"), ("start_date", "2024-03-01", "2024-03-04"),
        ("utm_campaign", "spring_search", "spring_search_v2")]
    assert {r["changed_by"] for r in log} == {"Analyst A"} and log[0]["reason"] == "finance approved more"


def test_unchanged_values_are_not_logged(conn):
    cid = plan.create_campaign(conn, **BASE)
    plan.update_campaign(conn, cid, {"budget": 3000, "owner": "Analyst A"}, changed_by="B")
    assert plan.change_log(conn, cid) == []


def test_edits_run_the_same_validation_as_create(conn):
    cid = plan.create_campaign(conn, **BASE)
    plan.create_campaign(conn, **dict(BASE, name="April Search", start_date="2024-04-01", end_date="2024-04-30"))
    with pytest.raises(plan.PlanError, match="overlaps 'April Search'"):
        plan.update_campaign(conn, cid, {"end_date": "2024-04-10"}, changed_by="A")
    with pytest.raises(plan.PlanError, match="budget must be more than 0"):
        plan.update_campaign(conn, cid, {"budget": 0}, changed_by="A")
    with pytest.raises(plan.PlanError, match="changed_by is required"):
        plan.update_campaign(conn, cid, {"budget": 10}, changed_by=" ")
    assert plan.get_campaign(conn, cid)["budget"] == 3000.0  # nothing half-applied


@pytest.fixture
def live(conn):
    """Active campaign 1-31 March; synthetic spend 100 a day on 1-5 March = 500 so far."""
    rows = "\n".join(f"2024-03-0{d},google_paid_search,100,1000,10,USD" for d in range(1, 6))
    importer.import_file(conn, "s.csv", f"date,channel,spend,impressions,clicks,currency\n{rows}".encode(),
                         account="acme")
    cid = plan.create_campaign(conn, **dict(BASE, status="active"))
    return conn, cid


def test_live_campaign_limits(live):
    conn, cid = live
    with pytest.raises(plan.PlanError, match="cannot change start_date, utm_campaign"):
        plan.update_campaign(conn, cid, {"start_date": "2024-03-02", "utm_campaign": "x"}, changed_by="A")
    with pytest.raises(plan.PlanError, match="below the 500.00 already spent"):
        plan.update_campaign(conn, cid, {"budget": 499.99}, changed_by="A")
    with pytest.raises(plan.PlanError, match="before 2024-03-05, the last day with spend"):
        plan.update_campaign(conn, cid, {"end_date": "2024-03-04"}, changed_by="A")
    # cutting to exactly what was spent and ending on the last spend day is allowed
    c = plan.update_campaign(conn, cid, {"budget": 500, "end_date": "2024-03-05"}, changed_by="A", reason="stop early")
    assert (c["budget"], c["end_date"]) == (500.0, "2024-03-05")


def test_final_campaigns_cannot_be_edited_and_status_changes_are_logged(live):
    conn, cid = live
    plan.change_status(conn, cid, "completed", changed_by="Analyst B", reason="month closed")
    with pytest.raises(plan.PlanError, match="it can change: nothing"):
        plan.update_campaign(conn, cid, {"note": "late note"}, changed_by="A")
    (log,) = plan.change_log(conn, cid)
    assert (log["field"], log["old_value"], log["new_value"], log["changed_by"]) == \
        ("status", "active", "completed", "Analyst B")
