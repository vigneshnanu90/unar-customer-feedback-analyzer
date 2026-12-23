"""Multilingual reply drafts: generation, caching, edits kept apart, single-flight, guardrails, isolation."""

import threading

import pytest

from app.ai.guards import GuardrailViolation, check_reply
from app.models import ReplyDraft
from app.services import replies as replies_svc
from tests.helpers import run_all, start, upload

TAMIL = "சாப்பிட்ட பிறகு வாந்தி வந்தது, உடல்நலம் சரியில்லை."
CSV = ("review_id,date,platform,rating,review_text\n"
       "R1,2026-12-14,Swiggy,1,Delivery romba late ah vandhuchu food ellam cold\n"
       f"R2,2026-12-15,Google,1,{TAMIL}\n"
       "R3,2026-12-16,Zomato,5,The biryani was delicious and fresh.\n").encode()


@pytest.fixture()
def reviews(client_a):
    up = upload(client_a, data=CSV, filename="replies.csv").json()
    analysis_id = start(client_a, up["id"]).json()["id"]
    run_all()
    items = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews").json()["items"]
    return {i["review_id"]: i for i in items}


def test_list_starts_empty_for_every_language(client_a, reviews):
    body = client_a.get(f"/api/v1/reviews/{reviews['R1']['id']}/replies").json()
    assert body["original_language"] == "Tanglish" and body["ai_available"] and body["mode"] == "demo"
    assert [(i["language"], i["status"]) for i in body["items"]] == [
        ("English", "not_generated"), ("Tamil", "not_generated"), ("Tanglish", "not_generated")]


@pytest.mark.parametrize(("rid", "language", "expected"), [("R1", "original", "Tanglish"),
                                                           ("R2", "original", "Tamil"),
                                                           ("R3", "Tamil", "Tamil"),
                                                           ("R2", "English", "English")])
def test_generates_reply_in_requested_language(client_a, reviews, rid, language, expected):
    r = client_a.post(f"/api/v1/reviews/{reviews[rid]['id']}/replies", json={"language": language})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["language"] == expected and body["status"] == "ready" and body["mode"] == "demo"
    assert body["provider"] == "fixture" and not body["is_edited"] and not body["stale"]
    assert check_reply(body["text"], expected) == body["text"]  # passes the same guard as live output


def test_cached_until_regenerated_and_edit_is_never_overwritten(client_a, reviews, db):
    url = f"/api/v1/reviews/{reviews['R1']['id']}/replies"
    first = client_a.post(url, json={"language": "Tamil"}).json()
    again = client_a.post(url, json={"language": "Tamil"}).json()
    assert again["generated_at"] == first["generated_at"]  # cache hit: no new generation

    edited = client_a.put(f"{url}/Tamil", json={"text": "  எங்கள் மன்னிப்பு. உங்கள் ஆர்டர் விவரங்களைப் பகிருங்கள்.  "})
    assert edited.status_code == 200
    assert edited.json()["is_edited"] and edited.json()["text"].startswith("எங்கள்")
    assert edited.json()["generated_text"] == first["generated_text"]

    draft = db.query(ReplyDraft).one()
    draft.generated_at = draft.generated_at.replace(year=2026, month=1)  # past the regenerate cooldown
    db.commit()
    regen = client_a.post(url, json={"language": "Tamil", "regenerate": True}).json()
    assert regen["edited_text"].startswith("எங்கள்")  # the person's edit survives regeneration
    assert regen["generated_at"] != first["generated_at"]

    cleared = client_a.put(f"{url}/Tamil", json={"text": None}).json()
    assert cleared["edited_text"] is None and cleared["text"] == regen["generated_text"]


def test_regenerate_cooldown(client_a, reviews):
    url = f"/api/v1/reviews/{reviews['R3']['id']}/replies"
    assert client_a.post(url, json={"language": "English"}).status_code == 200
    r = client_a.post(url, json={"language": "English", "regenerate": True})
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


def test_simultaneous_generation_is_single_flight(client_a, reviews, db, monkeypatch):
    row_id = reviews["R3"]["id"]
    entered, release = threading.Event(), threading.Event()
    real = replies_svc._generate

    def slow(*args, **kwargs):
        entered.set()
        release.wait(5)
        return real(*args, **kwargs)

    monkeypatch.setattr(replies_svc, "_generate", slow)
    results = {}

    def first():
        results["first"] = client_a.post(f"/api/v1/reviews/{row_id}/replies", json={"language": "English"})

    t = threading.Thread(target=first)
    t.start()
    assert entered.wait(5)
    second = client_a.post(f"/api/v1/reviews/{row_id}/replies", json={"language": "English"})
    release.set()
    t.join(10)
    assert second.status_code == 409 and second.json()["error"]["code"] == "reply_in_progress"
    assert results["first"].status_code == 200


def test_stale_flag_when_classification_changes(client_a, reviews, db):
    from app.models import ReviewResult

    url = f"/api/v1/reviews/{reviews['R3']['id']}/replies"
    client_a.post(url, json={"language": "English"})
    row = db.get(ReviewResult, reviews["R3"]["id"])
    row.sentiment = "neutral"
    db.commit()
    item = next(i for i in client_a.get(url).json()["items"] if i["language"] == "English")
    assert item["stale"] is True


def test_validation_and_isolation(client_a, client_b, reviews):
    url = f"/api/v1/reviews/{reviews['R1']['id']}/replies"
    assert client_a.post(url, json={"language": "Hindi"}).status_code == 422
    assert client_a.post(url, json={"language": "English", "publish": True}).status_code == 422  # no such thing
    assert client_a.put(f"{url}/English", json={"text": "   "}).status_code == 422
    assert client_a.put(f"{url}/English", json={"text": "x" * 2001}).status_code == 422
    assert client_b.get(url).status_code == 404
    assert client_b.post(url, json={"language": "English"}).status_code == 404
    assert client_b.put(f"{url}/English", json={"text": "hello there friend"}).status_code == 404


@pytest.mark.parametrize(("text", "language"), [
    ("We will refund your money today, sorry for the trouble.", "English"),
    ("Ungal panam thirumba tharuvom, romba sorry.", "Tanglish"),
    ("உங்கள் பணத்தைத் திரும்பத் தருகிறோம், மன்னிக்கவும்.", "Tamil"),
    ("Thank you so much for your kind words, see you again soon!", "Tamil"),
    ("உங்கள் கருத்துக்கு நன்றி, மீண்டும் வருக.", "English"),
    ("Please call us at +91 98765 43210 so we can help you.", "English"),
    ("Please visit https://example.invalid to share your order details.", "English"),
])
def test_reply_guard_blocks_promises_wrong_language_and_contacts(text, language):
    with pytest.raises(GuardrailViolation):
        check_reply(text, language)
