"""Week-over-week comparison: deterministic numbers, zero-denominator handling, deduplication, scoping, wording."""

import math
from datetime import UTC, date, datetime

import pandas as pd
import pytest

from app.ai.guards import GuardrailViolation
from app.ai.schemas import ComparisonNarrativeOutput
from app.services import comparison as cmp
from app.services.comparison_narrative import _validate, metric_table
from tests.conftest import SAMPLES
from tests.helpers import run_all, start, upload

HEADER = "review_id,date,platform,rating,review_text\n"


def csv_bytes(rows: list[tuple[str, str, str, int, str]]) -> bytes:
    return (HEADER + "".join(f'{a},{b},{c},{d},"{e}"\n' for a, b, c, d, e in rows)).encode()


def analyse(client, rows, name="weeks.csv") -> str:
    up = upload(client, data=csv_bytes(rows), filename=name).json()
    analysis_id = start(client, up["id"]).json()["id"]
    run_all()
    return analysis_id


def metric(payload: dict, mid: str) -> dict:
    return next(m for m in payload["metrics"] if m["id"] == mid)


def no_bad_floats(value) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, dict):
        return all(no_bad_floats(v) for v in value.values())
    if isinstance(value, list):
        return all(no_bad_floats(v) for v in value)
    return True


PREV = [  # week of Mon 7 Dec 2026: 4 reviews, 2 negative (delivery), 2 positive
    ("P1", "2026-12-07", "Swiggy", 1, "Delivery was very late and the food was cold."),
    ("P2", "2026-12-08", "Zomato", 2, "The rider took a long time, order arrived very late."),
    ("P3", "2026-12-09", "Google", 5, "The biryani was delicious and fresh."),
    ("P4", "2026-12-13", "Google", 5, "Great taste, loved the dosa."),
]
CUR = [  # week of Mon 14 Dec 2026: 5 reviews, 1 negative (packaging), 4 positive
    ("C1", "2026-12-14", "Swiggy", 1, "The container leaked and the gravy spilled all over the bag."),
    ("C2", "2026-12-15", "Zomato", 5, "Delivery was quick and the food arrived hot."),
    ("C3", "2026-12-16", "Google", 5, "The biryani was delicious and fresh."),
    ("C4", "2026-12-18", "Amazon", 4, "Tasty dosa and a generous portion."),
    ("C5", "2026-12-20", "Google", 5, "Great taste today, the parotta was superb."),
]


def test_latest_mode_compares_latest_week_with_calendar_week_before(client_a):
    analyse(client_a, PREV + CUR)
    r = client_a.get("/api/v1/compare")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["current"]["week_start"] == "2026-12-14" and body["current"]["week_end"] == "2026-12-20"
    assert body["previous"]["week_start"] == "2026-12-07"
    assert body["timezone"] == "Asia/Kolkata"
    assert body["current"]["uploaded"] == 5 and body["previous"]["uploaded"] == 4

    reviews = metric(body, "reviews")
    assert (reviews["current"], reviews["previous"], reviews["change"]) == (5, 4, 1)
    assert reviews["relative_change_pct"] == 25.0  # counts: relative change
    assert reviews["assessment"] == "changed"  # neutral polarity: more reviews is neither good nor bad

    neg = metric(body, "negative_rate")
    assert (neg["current_count"], neg["current_denominator"]) == (1, 5)
    assert (neg["previous_count"], neg["previous_denominator"]) == (2, 4)
    assert neg["current"] == 20.0 and neg["previous"] == 50.0
    assert neg["change"] == -30.0 and neg["unit"] == "pp"  # rates: percentage points, never a relative %
    assert neg["relative_change_pct"] is None
    assert neg["assessment"] == "improved" and neg["direction"] == "down"
    assert neg["low_sample"] is True and "low_sample" in body["warnings"]

    mean = metric(body, "mean_rating")
    assert mean["previous"] == 3.25 and mean["current"] == 4.0 and mean["change"] == 0.75
    assert mean["unit"] == "stars" and mean["assessment"] == "improved"
    assert no_bad_floats(body)


def test_categories_and_verdict_need_enough_data(client_a):
    analyse(client_a, PREV + CUR)
    body = client_a.get("/api/v1/compare").json()
    rows = {r["key"]: r for r in body["categories"]}
    assert rows["delivery"]["previous_count"] == 2 and rows["delivery"]["current_count"] == 0
    assert rows["packaging"]["previous_count"] == 0 and rows["packaging"]["current_count"] == 1
    # Fewer than MIN_SAMPLE analysed reviews: Unar does not name a "most improved" category.
    assert body["category_verdict"] == {"most_improved": None, "most_deteriorated": None,
                                        "reason": "insufficient_data", "basis": "complaint_share",
                                        "min_sample": cmp.MIN_SAMPLE}


def test_empty_previous_week_never_yields_infinity_or_nan(client_a):
    analyse(client_a, CUR)
    body = client_a.get("/api/v1/compare").json()
    assert body["previous"]["uploaded"] == 0
    assert "no_previous_data" in body["warnings"]
    for m in body["metrics"]:
        assert m["assessment"] == "no_previous_data"
        assert m["change"] is None and m["relative_change_pct"] is None
    for row in body["sentiment"] + body["platform"]:
        assert row["previous_pct"] is None and row["change_pp"] is None
    assert no_bad_floats(body)


def test_count_from_zero_is_new_not_infinite():
    zero_prev = cmp._assess("count", "lower_better", 3.0, 0.0, 5, 4, False, False)
    assert zero_prev == {"change": 3, "relative_change_pct": None, "direction": "up", "assessment": "new"}
    both_zero = cmp._assess("count", "lower_better", 0.0, 0.0, 5, 4, False, False)
    assert both_zero["assessment"] == "unchanged" and both_zero["relative_change_pct"] is None
    rate_no_denominator = cmp._assess("rate", "lower_better", 10.0, None, 5, 0, False, False)
    assert rate_no_denominator["assessment"] == "no_previous_data" and rate_no_denominator["change"] is None
    tiny = cmp._assess("rate", "lower_better", 20.02, 20.0, 5, 4, False, False)
    assert tiny["assessment"] == "unchanged" and tiny["direction"] == "flat"


def test_this_week_mode_uses_india_time(client_a, monkeypatch):
    analyse(client_a, PREV + CUR)
    # Sunday 20 Dec 2026, 19:00 UTC is already Monday 21 Dec 00:30 in India: "this week" starts 21 Dec.
    frame = pd.DataFrame({"review_date": pd.Series([], dtype="object")})
    now = datetime(2026, 12, 20, 19, 0, tzinfo=UTC)
    assert cmp.resolve_weeks("this_week", frame, None, None, now) == (date(2026, 12, 21), date(2026, 12, 14))
    earlier = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)  # 23:30 Sunday in India
    assert cmp.resolve_weeks("this_week", frame, None, None, earlier) == (date(2026, 12, 14), date(2026, 12, 7))


def test_custom_weeks_are_validated(client_a):
    analyse(client_a, PREV + CUR)
    ok = client_a.get("/api/v1/compare", params={"mode": "custom", "week": "2026-12-07", "against": "2026-12-14"})
    assert ok.status_code == 200 and ok.json()["current"]["week_start"] == "2026-12-07"
    for params, field in (({"mode": "custom", "week": "2026-12-08", "against": "2026-12-14"}, "week"),
                          ({"mode": "custom", "week": "2026-12-14", "against": "2026-12-14"}, "against"),
                          ({"mode": "custom", "week": "2026-12-14"}, "against")):
        r = client_a.get("/api/v1/compare", params=params)
        assert r.status_code == 422, params
        assert r.json()["error"]["details"][0]["field"] == field


def test_overlapping_uploads_are_counted_once(client_a):
    analyse(client_a, PREV + CUR, "both.csv")
    extra = ("C9", "2026-12-19", "Google", 2, "Too expensive for the portion size.")
    analyse(client_a, [*CUR[:3], extra], "re.csv")
    body = client_a.get("/api/v1/compare").json()
    assert body["scope"]["kind"] == "workspace" and body["scope"]["analyses"] == 2
    assert body["scope"]["duplicates_removed"] == 3
    assert body["scope"]["dedupe_policy"] == "latest_analysed_copy"
    assert body["current"]["uploaded"] == 6  # C1–C5 once each, plus C9
    drill = client_a.get("/api/v1/feedback/reviews", params={"week_start": "2026-12-14", "page_size": 100}).json()
    assert drill["total"] == 6 and len({i["review_id"] for i in drill["items"]}) == 6


def test_analysis_scope_and_workspace_isolation(client_a, client_b):
    a_id = analyse(client_a, PREV + CUR)
    analyse(client_b, CUR[:2])
    body_b = client_b.get("/api/v1/compare").json()
    assert body_b["current"]["uploaded"] == 2  # never sees workspace A's reviews
    assert client_b.get("/api/v1/compare", params={"analysis_id": a_id}).status_code == 404
    assert client_b.get("/api/v1/feedback/reviews", params={"analysis_id": a_id}).status_code == 404
    assert client_b.post("/api/v1/compare/narrative", params={"analysis_id": a_id}).status_code == 404
    scoped = client_a.get("/api/v1/compare", params={"analysis_id": a_id}).json()
    assert scoped["scope"] == {"kind": "analysis", "analysis_id": a_id, "analyses": 1,
                               "dedupe_policy": "latest_analysed_copy", "duplicates_removed": 0}


def test_drill_down_matches_the_comparison_numbers(client_a):
    analyse(client_a, PREV + CUR)
    body = client_a.get("/api/v1/compare").json()
    neg = metric(body, "negative_rate")
    for week, expected in (("2026-12-14", neg["current_count"]), ("2026-12-07", neg["previous_count"])):
        r = client_a.get("/api/v1/feedback/reviews", params={"week_start": week, "sentiment": "negative"})
        assert r.status_code == 200 and r.json()["total"] == expected
    assert client_a.get("/api/v1/feedback/reviews", params={"week_start": "2026-12-15"}).status_code == 422
    found = client_a.get("/api/v1/feedback/reviews", params={"q": "GRAVY"}).json()
    assert [i["review_id"] for i in found["items"]] == ["C1"]


def test_weeks_endpoint_lists_pool_weeks(client_a):
    analyse(client_a, PREV + CUR)
    weeks = client_a.get("/api/v1/compare/weeks").json()
    assert [(w["week_start"], w["reviews"]) for w in weeks] == [("2026-12-14", 5), ("2026-12-07", 4)]


def test_narrative_cites_known_metrics_and_is_cached(client_a):
    analyse(client_a, PREV + CUR)
    first = client_a.post("/api/v1/compare/narrative")
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "ready" and body["mode"] == "demo" and body["provider"] == "fixture"
    known = {r["id"] for r in metric_table(client_a.get("/api/v1/compare").json())}
    assert body["points"] and all(set(p["metric_ids"]) <= known for p in body["points"])
    assert not any(ch.isdigit() for ch in body["headline"] + "".join(p["text"] for p in body["points"]))
    again = client_a.post("/api/v1/compare/narrative").json()
    assert again["generated_at"] == body["generated_at"]  # served from the cache, no new model call


def test_narrative_insufficient_without_previous_week(client_a):
    analyse(client_a, CUR)
    assert client_a.post("/api/v1/compare/narrative").json()["status"] == "insufficient_data"


def test_narrative_guard_rejects_numbers_and_unknown_ids():
    known = {"negative_rate"}
    with pytest.raises(GuardrailViolation):
        _validate(ComparisonNarrativeOutput.model_validate(
            {"headline": "Negative reviews fell by 30 points.",
             "points": [{"text": "Negative reviews fell sharply.", "metric_ids": ["negative_rate"]}]}), known)
    with pytest.raises(GuardrailViolation):
        _validate(ComparisonNarrativeOutput.model_validate(
            {"headline": "Negative reviews fell sharply.",
             "points": [{"text": "Refunds improved a lot this week.", "metric_ids": ["refund_rate"]}]}), known)


def test_scenario_story_delivery_improves_packaging_worsens(client_a):
    up = upload(client_a, "unar-scenario-two-weeks.csv").json()
    start(client_a, up["id"])
    run_all()
    body = client_a.get("/api/v1/compare").json()
    assert body["current"]["week_start"] == "2026-12-14" and body["previous"]["week_start"] == "2026-12-07"
    assert body["category_verdict"]["most_improved"] == "delivery"
    assert body["category_verdict"]["most_deteriorated"] == "packaging"
    aspects = {r["key"]: r for r in body["aspects"]["negative_mentions"]}
    assert aspects["packaging"]["current_count"] > aspects["packaging"]["previous_count"]
    assert aspects["delivery"]["current_count"] < aspects["delivery"]["previous_count"]
    assert body["aspects"]["current_covered"] == body["current"]["analysed"]
    assert (SAMPLES / "unar-scenario-two-weeks.csv").is_file()


def test_demo_endpoint_loads_named_scenario_only(client_a):
    r = client_a.post("/api/v1/demo", params={"dataset": "quick"})
    assert r.status_code == 202, r.text
    assert r.json()["total"] == 24
    assert client_a.post("/api/v1/demo", params={"dataset": "../../etc/passwd"}).status_code == 422
