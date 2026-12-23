"""A4 dashboard and A5 reports: every number is checked against the stored table."""

from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select

from app.models import ReviewResult
from tests.helpers import failing_provider, new_analysis, run_all, run_batch


def rows(db, analysis_id):
    return db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == analysis_id)).all()


def dash(client, analysis_id, **params):
    return client.get(f"/api/v1/analyses/{analysis_id}/dashboard", params=params).json()


def test_dashboard_empty_batch_has_labelled_zero_denominators(client_a):
    analysis_id = new_analysis(client_a)
    d = dash(client_a, analysis_id)
    assert d["totals"] == {"uploaded": 20, "analysed": 0, "failed": 0, "pending": 20}
    assert all(b["count"] == 0 and b["pct"] is None for b in d["sentiment"])
    assert d["negative_share"]["pct"] is None
    assert d["denominators"]["sentiment"] == "0 analysed reviews"
    assert d["mean_rating"]["denominator"] == 20


def test_dashboard_partial_batch_shows_failed_rows_separately(client_a, db):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    run_batch()  # 20 analysed, 180 pending
    run_batch(failing_provider(lambda t: True, "MALFORMED"))  # 20 failed
    d = dash(client_a, analysis_id)
    assert d["totals"] == {"uploaded": 200, "analysed": 20, "failed": 20, "pending": 160}
    assert sum(b["count"] for b in d["sentiment"]) == 20
    assert "20 reviews need review" in d["denominators"]["failed"]


def test_dashboard_complete_batch_reconciles_with_rows(client_a, db):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    run_all()
    d = dash(client_a, analysis_id)
    table = rows(db, analysis_id)
    done = [r for r in table if r.state == "done"]
    assert d["totals"]["analysed"] == len(done) == 200
    assert d["mean_rating"]["value"] == round(sum(r.rating for r in table) / len(table), 2)
    sentiment = Counter(r.sentiment for r in done)
    for b in d["sentiment"]:
        assert b["count"] == sentiment[b["key"]]
        assert b["pct"] == round(sentiment[b["key"]] * 100 / len(done), 1)
    assert {b["key"]: b["count"] for b in d["category"]} == {
        k: Counter(r.category for r in done)[k] for k in ("food_quality", "delivery", "price", "staff", "packaging",
                                                           "app")}
    assert {b["key"]: b["count"] for b in d["platform"]} == dict(Counter(r.platform for r in table))
    assert d["urgent"]["high_total"] == sum(1 for r in done if r.urgency == "high") == d["urgent"]["high_open"]
    assert sum(p["total"] for p in d["daily"]) == 200
    assert sum(p["high"] for p in d["daily"]) == d["urgent"]["high_total"]


def test_dashboard_date_filter(client_a, db):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    run_all()
    d = dash(client_a, analysis_id, date_from="2026-12-14", date_to="2026-12-20")
    expected = [r for r in rows(db, analysis_id) if date(2026, 12, 14) <= r.review_date <= date(2026, 12, 20)]
    assert d["totals"]["uploaded"] == len(expected) and d["date_from"] == "2026-12-14"


def test_weekly_report_numbers_and_references_verified(client_a, db):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    run_all()
    weeks = client_a.get(f"/api/v1/analyses/{analysis_id}/weeks").json()
    assert [w["week_start"] for w in weeks] == ["2026-12-14", "2026-12-07"]
    report = client_a.get(f"/api/v1/analyses/{analysis_id}/report", params={"week_start": "2026-12-07"}).json()
    assert report["status"] == "ready" and report["timezone"] == "Asia/Kolkata" and report["mode"] == "demo"
    assert (report["week_start"], report["week_end"]) == ("2026-12-07", "2026-12-13")

    week = [r for r in rows(db, analysis_id) if date(2026, 12, 7) <= r.review_date <= date(2026, 12, 13)]
    done = [r for r in week if r.state == "done"]
    v = report["verified"]
    sent = Counter(r.sentiment for r in done)
    assert v["reviews"] == len(week) and v["analysed"] == len(done)
    assert (v["positive"], v["neutral"], v["negative"]) == (sent["positive"], sent["neutral"], sent["negative"])
    assert v["negative_pct"] == round(sent["negative"] * 100 / len(done), 1)
    assert v["mean_rating"] == round(sum(r.rating for r in week) / len(week), 2)
    assert v["high_urgency"] == sum(1 for r in done if r.urgency == "high")
    neg_by_cat = Counter(r.category for r in done if r.sentiment == "negative")
    assert {b["key"]: b["count"] for b in v["by_category_negative"]} == dict(neg_by_cat)

    by_id = {r.review_id: r for r in done}
    assert 1 <= len(report["complaints"]) <= 3 and len(report["actions"]) == 3
    for theme in report["complaints"]:
        assert theme["count"] == len(set(theme["review_ids"])) == len(theme["review_ids"])
        assert all(by_id[i].sentiment in ("negative", "neutral") for i in theme["review_ids"])
        assert theme["share_pct"] == round(theme["count"] * 100 / (sent["negative"] + sent["neutral"]), 1)
    counts = [t["count"] for t in report["complaints"]]
    assert counts == sorted(counts, reverse=True)
    for theme in report["praises"]:
        assert all(by_id[i].sentiment == "positive" for i in theme["review_ids"])
    for action in report["actions"]:
        assert set(action["review_ids"]) <= set(by_id)
    import re

    prose = " ".join([t["title"] + t["explanation"] for t in report["complaints"] + report["praises"]]
                     + [a["action"] + a["rationale"] for a in report["actions"]])
    assert not re.search(r"\d", prose)


def test_report_defaults_to_latest_week_and_rejects_non_monday(client_a):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    run_all()
    assert client_a.get(f"/api/v1/analyses/{analysis_id}/report").json()["week_start"] == "2026-12-14"
    bad = client_a.get(f"/api/v1/analyses/{analysis_id}/report", params={"week_start": "2026-12-09"})
    assert bad.status_code == 422 and bad.json()["error"]["details"][0]["code"] == "not_monday"


def test_report_insufficient_data_for_empty_week(client_a):
    analysis_id = new_analysis(client_a)
    run_all()
    report = client_a.get(f"/api/v1/analyses/{analysis_id}/report", params={"week_start": "2026-01-05"}).json()
    assert report["status"] == "insufficient_data" and report["verified"]["reviews"] == 0
    assert report["complaints"] == [] and report["actions"] == [] and report["verified"]["mean_rating"] is None


def test_report_prose_is_cached_across_triage_but_numbers_refresh(client_a):
    analysis_id = new_analysis(client_a)
    run_all()
    first = client_a.get(f"/api/v1/analyses/{analysis_id}/report").json()
    high = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews", params={"urgency": "high"}).json()["items"][0]
    client_a.patch(f"/api/v1/reviews/{high['id']}", json={"status": "resolved"})
    second = client_a.get(f"/api/v1/analyses/{analysis_id}/report").json()
    assert second["generated_at"] == first["generated_at"]  # no new chain 2 call
    if date.fromisoformat(high["date"]) - timedelta(days=date.fromisoformat(high["date"]).weekday()) == \
            date.fromisoformat(first["week_start"]):
        assert second["verified"]["high_open"] == first["verified"]["high_open"] - 1


def test_report_ai_failure_still_shows_verified_numbers(client_a, monkeypatch):
    from app.ai import providers
    from app.services import reports

    analysis_id = new_analysis(client_a)
    run_all()

    def broken(_analysis):
        from langchain_core.runnables import RunnableLambda

        bad = RunnableLambda(lambda _p: {"complaints": [{"title": "Invented", "explanation": "Made up ids.",
                                                         "review_ids": ["FAKE-1"]}], "praises": [], "actions": []})
        return providers.Provider("fixture", "demo", bad, bad)

    monkeypatch.setattr(reports, "provider_for", broken)
    monkeypatch.setattr("app.ai.insights.get_settings",
                        lambda: providers.Settings(UNAR_AI_BACKOFF_SECONDS=0, UNAR_AI_TIMEOUT_SECONDS=2))
    report = client_a.get(f"/api/v1/analyses/{analysis_id}/report").json()
    assert report["status"] == "ai_unavailable" and report["verified"]["reviews"] == 20
    assert report["complaints"] == []
