"""Aspect-based sentiment: evidence validation, persistence, legacy rows, analytics denominators, export."""

import csv
import io

from app.ai.aspects import evidence_in_text, normalize, validate_aspects
from app.ai.classify import keep_quoted_aspects
from app.ai.runtime import Outcome
from app.ai.schemas import Aspect, ReviewAnalysis
from app.models import ReviewAspect, ReviewResult
from tests.helpers import run_all, start, upload

MIXED = "Quick delivery this time, but the container leaked and the gravy spilled into the bag."
TANGLISH = "Delivery fast ah vandhuchu, aana packing mosam, gravy leak aachu."
TAMIL = "டெலிவரி விரைவாக வந்தது, ஆனால் பேக்கிங் மோசம், குழம்பு கசிவு ஏற்பட்டது."


def a(category, sentiment, evidence):
    return Aspect(category=category, sentiment=sentiment, evidence=evidence)


def test_evidence_must_be_quoted_unicode_aware():
    # Same text with the vowel sign ோ (U+0BCB) written as its canonical decomposition ே + ா (U+0BC7 U+0BBE).
    decomposed = "பேக்கிங் மோசம்".replace("\u0bcb", "\u0bc7\u0bbe")
    assert decomposed != "பேக்கிங் மோசம்"
    assert normalize(decomposed) == normalize("பேக்கிங் மோசம்")
    assert evidence_in_text(decomposed, TAMIL)
    assert evidence_in_text("QUICK   delivery", MIXED)  # case and whitespace differences are not invention
    assert evidence_in_text("the gravy spilled", MIXED.replace("gravy", "gra\u200bvy"))  # zero-width space
    assert not evidence_in_text("rider was rude", MIXED)
    assert not evidence_in_text("பேக்கிங் நன்றாக", TAMIL)
    assert not evidence_in_text("a", MIXED)


def test_validate_drops_invented_and_duplicate_categories():
    kept = validate_aspects([a("delivery", "positive", "Quick delivery"),
                             a("packaging", "negative", "the container leaked"),
                             a("delivery", "negative", "the gravy spilled"),  # second delivery aspect
                             a("staff", "negative", "the waiter was rude")], MIXED)  # not in the review
    assert [(x.category, x.sentiment) for x in kept] == [("delivery", "positive"), ("packaging", "negative")]


def test_classifier_keeps_only_quoted_aspects():
    value = ReviewAnalysis(sentiment="negative", category="packaging", urgency="medium", language="English",
                           summary="Customer reported leaking packaging.",
                           suggested_reply="We are sorry about the packaging. Please share your order details.",
                           aspects=[a("packaging", "negative", "container leaked"), a("price", "negative", "costly")])
    out = keep_quoted_aspects(Outcome(value, None, 1), MIXED)
    assert [x.category for x in out.value.aspects] == ["packaging"]


def analyse(client, rows: str) -> str:
    up = upload(client, data=("review_id,date,platform,rating,review_text\n" + rows).encode(),
                filename="aspects.csv").json()
    analysis_id = start(client, up["id"]).json()["id"]
    run_all()
    return analysis_id


def test_multi_aspect_reviews_are_stored_and_returned(client_a, db):
    analysis_id = analyse(client_a, f'M1,2026-12-14,Swiggy,3,"{MIXED}"\nM2,2026-12-15,Zomato,3,"{TANGLISH}"\n'
                                    f'M3,2026-12-16,Google,3,"{TAMIL}"\n')
    items = {i["review_id"]: i for i in client_a.get(f"/api/v1/analyses/{analysis_id}/reviews").json()["items"]}
    for rid, text in (("M1", MIXED), ("M2", TANGLISH), ("M3", TAMIL)):
        got = {(x["category"], x["sentiment"]) for x in items[rid]["aspects"]}
        assert ("delivery", "positive") in got and ("packaging", "negative") in got, (rid, got)
        assert all(evidence_in_text(x["evidence"], text) for x in items[rid]["aspects"])
        assert items[rid]["aspects_analysed"] is True
    one = client_a.get(f"/api/v1/reviews/{items['M1']['id']}").json()
    assert one["aspects"] == items["M1"]["aspects"]
    # Filter by aspect, independent of the primary category.
    by_aspect = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews",
                             params={"aspect": "delivery", "aspect_sentiment": "positive"}).json()
    assert by_aspect["total"] == 3


def test_legacy_rows_are_not_counted_as_having_no_aspects(client_a, db):
    analysis_id = analyse(client_a, f'M1,2026-12-14,Swiggy,3,"{MIXED}"\nM2,2026-12-15,Google,5,"Tasty food."\n')
    legacy = db.query(ReviewResult).filter_by(review_id="M2").one()
    db.query(ReviewAspect).filter_by(review_result_id=legacy.id).delete()
    legacy.aspect_version = None  # classified before aspects existed
    db.commit()
    body = client_a.get(f"/api/v1/analyses/{analysis_id}/aspects").json()
    assert (body["analysed"], body["covered"], body["not_covered"]) == (2, 1, 1)
    rows = {r["category"]: r for r in body["categories"]}
    assert rows["packaging"]["negative"] == 1 and rows["packaging"]["negative_pct"] == 100.0  # 1 of 1 covered
    assert body["multi_aspect_reviews"] == 1
    item = next(i for i in client_a.get(f"/api/v1/analyses/{analysis_id}/reviews").json()["items"]
                if i["review_id"] == "M2")
    assert item["aspects"] == [] and item["aspects_analysed"] is False


def test_enhanced_export_is_opt_in(client_a):
    analysis_id = analyse(client_a, f'M1,2026-12-14,Swiggy,3,"{MIXED}"\n')
    plain = client_a.get(f"/api/v1/analyses/{analysis_id}/export").content.decode("utf-8-sig")
    assert next(csv.reader(io.StringIO(plain)))[-1] == "status"  # default layout unchanged
    rich = client_a.get(f"/api/v1/analyses/{analysis_id}/export",
                        params={"aspects": "true"}).content.decode("utf-8-sig")
    header, row = list(csv.reader(io.StringIO(rich)))
    assert header[-2:] == ["aspects", "aspect_evidence"]
    assert "delivery:positive" in row[-2] and "packaging:negative" in row[-2]


def test_aspects_are_workspace_scoped_and_deleted_with_analysis(client_a, client_b, db):
    analysis_id = analyse(client_a, f'M1,2026-12-14,Swiggy,3,"{MIXED}"\n')
    assert client_b.get(f"/api/v1/analyses/{analysis_id}/aspects").status_code == 404
    assert db.query(ReviewAspect).count() >= 2
    assert client_a.delete(f"/api/v1/analyses/{analysis_id}").status_code == 204
    assert db.query(ReviewAspect).count() == 0
