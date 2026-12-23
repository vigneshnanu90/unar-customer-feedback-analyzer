"""Branded PDF report: authorised download, safe filename, embedded fonts, statistics-only fallback."""

from datetime import date

from app.services.digest import build_digest, report_filename
from app.services.pdf_report import REPLACEMENT, render_pdf, safe
from tests.helpers import ready_report, run_all


def demo(client, dataset="two_weeks") -> str:
    analysis_id = client.post("/api/v1/demo", params={"dataset": dataset}).json()["id"]
    run_all()
    return analysis_id


def test_pdf_download_is_authorised_and_named_safely(client_a, client_b):
    analysis_id = demo(client_a)
    r = client_a.get(f"/api/v1/analyses/{analysis_id}/report/pdf", params={"week_start": "2026-12-16"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    # A mid-week date is normalised to its Monday; only the date appears in the filename.
    assert r.headers["content-disposition"] == 'attachment; filename="Unar-Weekly-Report-2026-12-14.pdf"'
    assert r.headers["cache-control"] == "private, no-store"
    assert r.content.startswith(b"%PDF-") and b"/FontFile2" in r.content  # fonts embedded
    assert b"NotoSansTamil" in r.content and b"NotoSans" in r.content
    assert client_b.get(f"/api/v1/analyses/{analysis_id}/report/pdf").status_code == 404
    other = client_b.get("/api/v1/reports/pdf")  # workspace B has no reviews: still a valid, empty report
    assert other.status_code == 200 and other.content.startswith(b"%PDF-")


def test_filename_contains_only_the_date():
    assert report_filename(date(2026, 12, 14)) == "Unar-Weekly-Report-2026-12-14.pdf"


def test_statistics_only_until_insights_are_ready(client_a, db):
    from app.models import Workspace

    analysis_id = demo(client_a)
    workspace_id = db.query(Workspace).one().id
    before = build_digest(db, workspace_id, date(2026, 12, 14), analysis_id=analysis_id)
    assert before["statistics_only"] and before["insights_status"] == "not_started"
    assert before["comparison"]["category_verdict"]["most_deteriorated"] == "packaging"
    ready_report(client_a, analysis_id, "2026-12-14")
    after = build_digest(db, workspace_id, date(2026, 12, 14), analysis_id=analysis_id)
    assert not after["statistics_only"] and after["insights"]["complaints"]
    assert render_pdf(before).startswith(b"%PDF-") and render_pdf(after).startswith(b"%PDF-")
    assert len(render_pdf(after)) > len(render_pdf(before))


def test_unsupported_characters_are_replaced_not_dropped():
    assert safe("Tasty 😋 food") == f"Tasty {REPLACEMENT} food"
    assert safe("சாப்பாடு அருமை") == "சாப்பாடு அருமை"
    assert safe("Masala dosa – ₹120 · “great”") == "Masala dosa – ₹120 · “great”"
