"""A3 reviews: combined filters, HIGH inbox, detail, resolve/reopen, Excel-safe export."""

import csv
import io

from tests.helpers import failing_provider, new_analysis, run_all


def all_reviews(client, analysis_id, **params):
    return client.get(f"/api/v1/analyses/{analysis_id}/reviews", params={"page_size": 100, **params}).json()


def test_combined_filters_match_manual_filtering(client_a):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    run_all()
    everything = []
    for page in (1, 2):
        everything += all_reviews(client_a, analysis_id, page=page)["items"]
    assert len(everything) == 200

    params = {"urgency": ["high", "medium"], "language": ["Tamil", "Tanglish"], "platform": ["Zomato", "Swiggy"],
              "date_from": "2026-12-10", "date_to": "2026-12-18", "sentiment": "negative", "status": "open"}
    got = all_reviews(client_a, analysis_id, **params)
    expected = [r for r in everything if r["urgency"] in ("high", "medium") and r["language"] in ("Tamil", "Tanglish")
                and r["platform"] in ("Zomato", "Swiggy") and "2026-12-10" <= r["date"] <= "2026-12-18"
                and r["sentiment"] == "negative" and r["status"] == "open"]
    assert got["total"] == len(expected) > 0
    assert {r["id"] for r in got["items"]} == {r["id"] for r in expected}

    ratings = all_reviews(client_a, analysis_id, rating=[1, 2], category="delivery")
    assert ratings["total"] == sum(1 for r in everything if r["rating"] in (1, 2) and r["category"] == "delivery")


def test_search_and_pagination(client_a):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    run_all()
    hit = all_reviews(client_a, analysis_id, q="biryani")
    assert hit["total"] > 0 and all("biryani" in (r["review_text"] + (r["summary"] or "")).lower()
                                    for r in hit["items"])
    tamil = all_reviews(client_a, analysis_id, q="சாப்பாடு")
    assert tamil["total"] > 0
    p1 = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews", params={"page_size": 7}).json()
    p2 = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews", params={"page_size": 7, "page": 2}).json()
    assert p1["total"] == 200 and len(p1["items"]) == 7
    assert not {r["id"] for r in p1["items"]} & {r["id"] for r in p2["items"]}
    assert p1["items"][0]["urgency"] == "high"  # sorted high first


def test_high_inbox_and_resolution_never_change_urgency(client_a):
    analysis_id = new_analysis(client_a)
    run_all()
    inbox = all_reviews(client_a, analysis_id, urgency="high")
    assert inbox["total"] > 0 and all(r["urgency"] == "high" for r in inbox["items"])
    target = inbox["items"][0]
    detail = client_a.get(f"/api/v1/reviews/{target['id']}").json()
    assert detail["suggested_reply"] and detail["summary"] and detail["platform"] and detail["mode"] == "demo"

    resolved = client_a.patch(f"/api/v1/reviews/{target['id']}", json={"status": "resolved"}).json()
    assert resolved["status"] == "resolved" and resolved["urgency"] == "high" and resolved["resolved_at"]
    open_inbox = all_reviews(client_a, analysis_id, urgency="high", status="open")
    assert target["id"] not in {r["id"] for r in open_inbox["items"]}
    reopened = client_a.patch(f"/api/v1/reviews/{target['id']}", json={"status": "open"}).json()
    assert reopened["status"] == "open" and reopened["urgency"] == "high" and reopened["resolved_at"] is None

    bad = client_a.patch(f"/api/v1/reviews/{target['id']}", json={"status": "resolved", "urgency": "low"})
    assert bad.status_code == 422  # urgency cannot be sent at all


def test_failed_rows_cannot_be_resolved_and_status_filter_validated(client_a):
    analysis_id = new_analysis(client_a)
    run_all(failing_provider(lambda t: True, "MALFORMED"))
    failed = all_reviews(client_a, analysis_id, status="needs_review")
    assert failed["total"] == 20
    res = client_a.patch(f"/api/v1/reviews/{failed['items'][0]['id']}", json={"status": "resolved"})
    assert res.status_code == 409
    assert client_a.get(f"/api/v1/analyses/{analysis_id}/reviews", params={"status": "bogus"}).status_code == 422


def test_export_is_excel_safe_utf8_bom_with_tamil(client_a):
    analysis_id = new_analysis(client_a, "invalid-mixed-rows.csv")
    run_all()
    res = client_a.get(f"/api/v1/analyses/{analysis_id}/export")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    assert "unar-demo-fixture" in res.headers["content-disposition"]
    raw = res.content
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert "\r\n" in text
    rows = list(csv.DictReader(io.StringIO(text)))
    assert list(rows[0].keys()) == ["review_id", "date", "platform", "rating", "review_text", "sentiment", "category",
                                    "urgency", "language", "summary", "suggested_reply", "status"]
    assert len(rows) == 5
    injected = [r for r in rows if "HYPERLINK" in r["review_text"]]
    assert injected and injected[0]["review_text"].startswith("'=")
    for r in rows:
        assert not any(v.startswith(("=", "+", "-", "@")) for v in r.values())


def test_export_preserves_tamil(client_a):
    analysis_id = new_analysis(client_a, "unar-synthetic-200.csv")
    run_all()
    text = client_a.get(f"/api/v1/analyses/{analysis_id}/export").content.decode("utf-8-sig")
    assert "சாப்பாடு மிகவும் சுவையாக இருந்தது" in text
    assert len(list(csv.DictReader(io.StringIO(text)))) == 200
