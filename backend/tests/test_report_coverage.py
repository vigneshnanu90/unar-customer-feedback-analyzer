"""Weekly report completeness (PR #8): every HIGH complaint is accounted for, by a complaint theme or by the
deterministic "additional critical complaints" section, and resolved complaints are never shown as current.

All offline: the coverage function directly, then the API with a controlled insights model, the cache, the
week boundary, and the PDF and email exports.
"""

import time

import pytest
from langchain_core.runnables import RunnableLambda

from app.ai.fixture import fixture_review_model
from app.ai.providers import Provider
from app.email.templates import report_email
from app.services import pdf_report, report_jobs
from app.services.digest import build_digest
from app.services.pdf_report import render_pdf
from app.services.reports import OPEN_IDS_SHOWN, coverage
from tests.helpers import new_analysis, ready_report, run_all, run_reports, upload

WEEK = "2026-12-14"


def row(rid, urgency="high", category="price", resolution="open", sentiment="negative"):
    return {"review_id": rid, "category": category, "sentiment": sentiment, "urgency": urgency,
            "resolution": resolution}


# ---- The coverage rules ----------------------------------------------------------------------------------------

def test_a_high_complaint_the_themes_omit_is_listed():
    cov = coverage([row("R1", category="price"), row("R2", category="delivery")], cited={"R2"})
    assert (cov["high_total"], cov["high_in_themes"], cov["high_uncited_open"]) == (2, 1, 1)
    assert cov["critical"] == [{"category": "price", "urgency": "high", "count": 1, "open": 1, "resolved": 0,
                                "open_review_ids": ["R1"]}]


def test_high_complaints_already_in_a_theme_are_not_repeated():
    cov = coverage([row("R1"), row("R2")], cited={"R1", "R2"})
    assert cov["critical"] == [] and cov["high_in_themes"] == 2 and cov["high_uncited_open"] == 0


def test_several_uncited_high_complaints_are_grouped_by_category_largest_first():
    rows = [row("A", category="price"), row("B", category="food_quality"), row("C", category="food_quality"),
            row("D", category="delivery")]
    cov = coverage(rows, cited=set())
    assert [(g["category"], g["open"], g["open_review_ids"]) for g in cov["critical"]] == [
        ("food_quality", 2, ["B", "C"]), ("delivery", 1, ["D"]), ("price", 1, ["A"])]
    assert sum(g["open"] for g in cov["critical"]) == cov["high_uncited_open"] == 4


def test_no_high_complaints_means_no_critical_section():
    cov = coverage([row("R1", urgency="medium"), row("R2", urgency="low", sentiment="positive")], cited=set())
    assert cov["high_total"] == 0 and cov["critical"] == []
    assert [(g["category"], g["open"]) for g in cov["other"]] == [("price", 1)]  # praise is not a complaint


def test_resolved_high_complaints_are_counted_but_never_shown_as_current():
    cov = coverage([row("R1", resolution="resolved"), row("R2", resolution="resolved")], cited=set())
    assert cov["critical"] == [] and cov["high_uncited_resolved"] == 2 and cov["high_uncited_open"] == 0


def test_mixed_open_and_resolved_lists_only_the_open_ones():
    cov = coverage([row("R1", resolution="resolved"), row("R2"), row("R3", category="staff",
                                                                     resolution="resolved")], cited=set())
    assert cov["critical"] == [{"category": "price", "urgency": "high", "count": 2, "open": 1, "resolved": 1,
                                "open_review_ids": ["R2"]}]
    assert (cov["high_uncited_open"], cov["high_uncited_resolved"]) == (1, 2)


def test_one_review_and_no_reviews():
    assert coverage([row("ONLY")], cited=set())["critical"][0]["open_review_ids"] == ["ONLY"]
    empty = coverage([], cited=set())
    assert empty == {"high_total": 0, "high_in_themes": 0, "high_uncited_open": 0, "high_uncited_resolved": 0,
                     "critical": [], "other": []}


@pytest.mark.parametrize("n", [200, 500])
def test_large_weeks_are_grouped_with_bounded_ids_and_exact_counts(n):
    cats = ["food_quality", "delivery", "price", "staff", "packaging", "app"]
    rows = [row(f"R{i:04d}", urgency=("high" if i % 3 == 0 else "medium"), category=cats[i % len(cats)],
                resolution=("resolved" if i % 7 == 0 else "open")) for i in range(n)]
    cited = {r["review_id"] for r in rows[: n // 4]}
    started = time.perf_counter()
    cov = coverage(rows, cited)
    assert time.perf_counter() - started < 0.5
    high = [r for r in rows if r["urgency"] == "high"]
    uncited = [r for r in high if r["review_id"] not in cited]
    assert cov["high_total"] == len(high) and cov["high_in_themes"] == len(high) - len(uncited)
    assert sum(g["open"] + g["resolved"] for g in cov["critical"]) == len(uncited)
    assert all(len(g["open_review_ids"]) <= OPEN_IDS_SHOWN for g in cov["critical"] + cov["other"])
    shown = {i for g in cov["critical"] for i in g["open_review_ids"]}
    assert not shown & cited and all(r["resolution"] == "open" for r in rows if r["review_id"] in shown)


# ---- Through the API, with a controlled insights model ------------------------------------------------------

CSV = """review_id,date,platform,rating,review_text
COV-01,2026-12-14,Google,1,Refund innum varala one week aachu please refund my money
COV-02,2026-12-15,Zomato,1,Found a hair in the biryani
COV-03,2026-12-16,Swiggy,2,Delivery took two hours and the food was cold
COV-04,2026-12-17,Google,5,Lovely biryani and quick service
COV-05,2026-12-20,Google,1,The rider shouted at me and was abusive
COV-06,2026-12-21,Google,1,Order never arrived but the app shows delivered
COV-07,2026-12-13,Google,1,Found a cockroach in the curry
"""


class Themes:
    """Insights model whose only complaint theme cites the hair review, leaving the other HIGH complaints out
    (the PR #7 live failure mode). `extra_ids` adds citations the insights guardrail must reject."""

    def __init__(self):
        self.calls = 0
        self.extra_ids: list[str] = []

    def __call__(self, prompt):
        self.calls += 1
        return {"complaints": [{"title": "Hygiene", "explanation": "A hair was found in the biryani.",
                                "review_ids": ["COV-02", *self.extra_ids]}],
                "praises": [{"title": "Taste", "explanation": "The biryani was liked.", "review_ids": ["COV-04"]}],
                "actions": [{"action": f"Check kitchen hygiene ({step}).", "rationale": "A hair was reported.",
                             "review_ids": ["COV-02"]} for step in ("today", "this week", "next week")]}


@pytest.fixture()
def themes(monkeypatch):
    model = Themes()
    monkeypatch.setattr(report_jobs, "provider_for",
                        lambda _a: Provider("fixture", "demo", fixture_review_model(), RunnableLambda(model)))
    return model


def coverage_analysis(client) -> str:
    up = upload(client, data=CSV.encode(), filename="coverage.csv")
    assert up.status_code == 201, up.text
    res = client.post("/api/v1/analyses", json={"upload_id": up.json()["id"]})
    assert res.status_code == 202, res.text
    run_all()
    return res.json()["id"]


def reviews(client, analysis_id):
    return {r["review_id"]: r for r in client.get(f"/api/v1/analyses/{analysis_id}/reviews",
                                                  params={"page_size": 100}).json()["items"]}


def week_high(client, analysis_id) -> set[str]:
    week = reviews(client, analysis_id)
    # COV-07 is Sunday 13 Dec (previous week) and COV-06 Monday 21 Dec (next week).
    return {rid for rid, v in week.items() if v["urgency"] == "high" and rid not in ("COV-06", "COV-07")}


def test_report_accounts_for_every_high_complaint_the_themes_omit(client_a, themes):
    analysis_id = coverage_analysis(client_a)
    r = ready_report(client_a, analysis_id, WEEK)
    assert r["status"] == "ready"
    high = week_high(client_a, analysis_id)
    assert "COV-02" in high and len(high) >= 3, high
    assert r["complaints"][0]["review_ids"] == ["COV-02"] and r["complaints"][0]["count"] == 1
    cov = r["coverage"]
    assert cov["high_total"] == r["verified"]["high_urgency"] == len(high)
    listed = {i for g in cov["critical"] for i in g["open_review_ids"]}
    assert listed == high - {"COV-02"} and cov["high_in_themes"] == 1
    assert not listed & {"COV-06", "COV-07"}  # neighbouring weeks


@pytest.mark.parametrize("bad_id", ["NOT-A-REAL-ID", "COV-07"])
def test_invalid_or_out_of_week_citations_are_rejected_and_coverage_still_lists_every_high(client_a, themes,
                                                                                          bad_id):
    themes.extra_ids = [bad_id]
    analysis_id = coverage_analysis(client_a)
    r = ready_report(client_a, analysis_id, WEEK)
    assert r["status"] == "ai_unavailable" and r["complaints"] == []
    listed = {i for g in r["coverage"]["critical"] for i in g["open_review_ids"]}
    assert listed == week_high(client_a, analysis_id) and r["coverage"]["high_in_themes"] == 0


def test_a_stored_payload_with_foreign_ids_is_filtered_at_read_time(client_a, themes, db):
    from sqlalchemy import select

    from app.models import Report

    analysis_id = coverage_analysis(client_a)
    ready_report(client_a, analysis_id, WEEK)
    job = db.scalars(select(Report).where(Report.analysis_id == analysis_id)).one()
    payload = dict(job.payload)
    payload["complaints"] = [{**payload["complaints"][0],
                              "review_ids": ["COV-02", "NOT-A-REAL-ID", "COV-07", "COV-02"]},
                             {"title": "Ghost", "explanation": "Only foreign IDs.", "review_ids": ["COV-07"]}]
    job.payload = payload
    db.commit()
    r = client_a.get(f"/api/v1/analyses/{analysis_id}/report", params={"week_start": WEEK}).json()
    assert [t["review_ids"] for t in r["complaints"]] == [["COV-02"]] and r["complaints"][0]["count"] == 1
    assert "COV-07" not in {i for g in r["coverage"]["critical"] for i in g["open_review_ids"]}


def test_cached_report_follows_resolve_and_reopen_without_a_new_model_call(client_a, themes):
    analysis_id = coverage_analysis(client_a)
    first = ready_report(client_a, analysis_id, WEEK)
    calls = themes.calls
    target = first["coverage"]["critical"][0]["open_review_ids"][0]
    internal = reviews(client_a, analysis_id)[target]["id"]

    assert client_a.patch(f"/api/v1/reviews/{internal}", json={"status": "resolved"}).status_code == 200
    after = client_a.get(f"/api/v1/analyses/{analysis_id}/report", params={"week_start": WEEK}).json()
    assert after["status"] == "ready" and themes.calls == calls  # same cached prose, no model call
    assert target not in {i for g in after["coverage"]["critical"] for i in g["open_review_ids"]}
    assert after["coverage"]["high_uncited_resolved"] == first["coverage"]["high_uncited_resolved"] + 1

    assert client_a.patch(f"/api/v1/reviews/{internal}", json={"status": "open"}).status_code == 200
    reopened = client_a.get(f"/api/v1/analyses/{analysis_id}/report", params={"week_start": WEEK}).json()
    assert reopened["coverage"] == first["coverage"]
    run_reports()
    assert themes.calls == calls


def test_coverage_is_present_before_insights_exist(client_a, themes):
    analysis_id = coverage_analysis(client_a)
    r = client_a.get(f"/api/v1/analyses/{analysis_id}/report", params={"week_start": WEEK}).json()
    assert r["status"] == "not_started" and r["complaints"] == []
    assert r["coverage"]["high_uncited_open"] == r["verified"]["high_open"] and themes.calls == 0


def test_drill_down_filters_match_each_group(client_a, themes):
    analysis_id = coverage_analysis(client_a)
    r = ready_report(client_a, analysis_id, WEEK)
    for g in r["coverage"]["critical"]:
        page = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews", params={
            "urgency": "high", "category": g["category"], "status": "open", "date_from": r["week_start"],
            "date_to": r["week_end"]}).json()
        # The drill-down also shows HIGH reviews a theme cites; every uncited one is in it.
        assert set(g["open_review_ids"]) <= {i["review_id"] for i in page["items"]}
        assert page["total"] >= g["open"]


def test_week_boundary_sunday_and_monday_stay_in_their_own_weeks(client_a, themes):
    analysis_id = coverage_analysis(client_a)
    previous = ready_report(client_a, analysis_id, "2026-12-07")
    assert previous["verified"]["reviews"] == 1
    assert {i for g in previous["coverage"]["critical"] for i in g["open_review_ids"]} == {"COV-07"}
    this = ready_report(client_a, analysis_id, WEEK)
    listed = {i for g in this["coverage"]["critical"] for i in g["open_review_ids"]}
    assert "COV-01" in listed and not listed & {"COV-06", "COV-07"}
    following = ready_report(client_a, analysis_id, "2026-12-21")
    assert following["verified"]["reviews"] == 1
    assert {i for g in following["coverage"]["critical"] for i in g["open_review_ids"]} == {"COV-06"}


def test_pdf_and_email_show_the_same_critical_complaints(client_a, themes, db, monkeypatch):
    analysis_id = coverage_analysis(client_a)
    r = ready_report(client_a, analysis_id, WEEK)
    from datetime import date

    from app.models import Analysis

    analysis = db.get(Analysis, analysis_id)
    digest = build_digest(db, analysis.workspace_id, date(2026, 12, 14), analysis_id=analysis_id)
    assert digest["insights"]["coverage"] == r["coverage"]
    _subject, text, html = report_email(digest, "http://localhost:8080")
    for body in (text, html):
        assert "Additional critical complaints requiring attention" in body
        for g in r["coverage"]["critical"]:
            for rid in g["open_review_ids"]:
                assert rid in body

    written: list[str] = []
    original = pdf_report.ReportPDF.para

    def record(self, text, *args, **kwargs):
        written.append(str(text))
        return original(self, text, *args, **kwargs)

    monkeypatch.setattr(pdf_report.ReportPDF, "para", record)
    assert render_pdf(digest).startswith(b"%PDF")
    flat = " ".join(" ".join(written).split())
    assert "Additional critical complaints requiring attention" in flat
    for g in r["coverage"]["critical"]:
        for rid in g["open_review_ids"]:
            assert rid in flat


def test_older_clients_still_validate_a_report_without_coverage():
    from app.schemas import ReportOut

    fields = ReportOut.model_fields
    assert fields["coverage"].is_required() is False


def test_a_new_analysis_report_without_high_complaints_has_an_empty_section(client_a, themes):
    analysis_id = new_analysis(client_a)
    run_all()
    r = client_a.get(f"/api/v1/analyses/{analysis_id}/report").json()
    cov = r["coverage"]
    assert cov["high_total"] == r["verified"]["high_urgency"]
    assert cov["high_uncited_open"] + cov["high_uncited_resolved"] + cov["high_in_themes"] == cov["high_total"]
