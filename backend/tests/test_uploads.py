"""A1 uploads: CSV parsing, validation, preview, exclusions, empty jobs."""

from tests.helpers import start, upload

HEADER = "review_id,date,platform,rating,review_text\r\n"


def test_valid_upload_previews_rows(client_a):
    res = upload(client_a)
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "validated"
    assert (body["total_rows"], body["valid_rows"], body["excluded_rows"]) == (20, 20, 0)
    assert len(body["preview"]) == 20 and body["preview"][0]["row"] == 2
    assert body["analysis_id"] is None


def test_bom_quoted_commas_newlines_and_tamil(client_a):
    csv_text = (
        "\ufeff" + HEADER
        + 'T1,2026-12-14,zomato,5,"சாப்பாடு மிகவும் சுவையாக இருந்தது"\r\n'
        + 'T2,2026-12-15,Swiggy,2,"Late, cold, and wrong — said ""sorry"" only"\r\n'
        + 'T3,2026-12-16,Google,4,"Line one\nLine two"\r\n'
    )
    body = upload(client_a, data=csv_text.encode("utf-8"), filename="tamil.csv").json()
    assert body["valid_rows"] == 3, body
    rows = {r["review_id"]: r for r in body["preview"]}
    assert rows["T1"]["review_text"] == "சாப்பாடு மிகவும் சுவையாக இருந்தது"
    assert rows["T1"]["platform"] == "Zomato"  # known platforms normalized
    assert rows["T2"]["review_text"] == 'Late, cold, and wrong — said "sorry" only'
    assert rows["T3"]["review_text"] == "Line one\nLine two"
    assert rows["T3"]["row"] == 4


def test_mixed_rows_are_explained_with_row_numbers(client_a):
    body = upload(client_a, "invalid-mixed-rows.csv").json()
    assert body["status"] == "validated"
    assert body["total_rows"] == 12 and body["valid_rows"] == 5 and body["excluded_rows"] == 7
    codes = {e["row"]: [r["code"] for r in e["reasons"]] for e in body["exclusions"]}
    assert codes == {
        3: ["invalid_date"], 4: ["invalid_rating"], 5: ["missing_review_text"], 6: ["duplicate_review_id"],
        7: ["missing_platform"], 8: ["invalid_rating"], 9: ["missing_review_id"],
    }
    dup = next(e for e in body["exclusions"] if e["row"] == 6)
    assert "row 2" in dup["reasons"][0]["message"]


def test_missing_columns_rejected_with_typed_error(client_a):
    res = upload(client_a, "invalid-missing-columns.csv")
    assert res.status_code == 422
    err = res.json()["error"]
    assert err["code"] == "invalid_csv" and err["request_id"]
    assert [(d["row"], d["field"], d["code"]) for d in err["details"]] == [(1, "platform", "missing_column")]


def test_empty_and_non_utf8_files_rejected(client_a):
    for name, code in (("invalid-empty.csv", "no_rows"), ("invalid-not-utf8.csv", "invalid_encoding")):
        res = upload(client_a, name)
        assert res.status_code == 422, name
        assert res.json()["error"]["details"][0]["code"] == code


def test_all_rows_invalid_cannot_start_a_job(client_a):
    body = upload(client_a, "invalid-all-rows.csv").json()
    assert body["status"] == "rejected" and body["valid_rows"] == 0 and body["excluded_rows"] == 5
    res = start(client_a, body["id"])
    assert res.status_code == 422 and res.json()["error"]["code"] == "empty_upload"


def test_too_large_and_too_many_rows(client_a, monkeypatch):
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "max_upload_bytes", 200)
    res = upload(client_a)
    assert res.status_code == 413 and res.json()["error"]["code"] == "payload_too_large"
    monkeypatch.setattr(settings, "max_upload_bytes", 2_000_000)
    monkeypatch.setattr(settings, "max_upload_rows", 10)
    assert upload(client_a).status_code == 422


def test_upload_requires_session(anon):
    res = upload(anon)
    assert res.status_code == 401 and res.json()["error"]["code"] == "unauthenticated"


def test_read_upload_again(client_a):
    up = upload(client_a).json()
    again = client_a.get(f"/api/v1/uploads/{up['id']}").json()
    assert again["valid_rows"] == 20 and again["preview"] == up["preview"]


def test_buildathon_demonstration_csv_uploads_cleanly(client_a):
    """The file the five-minute demo uploads live: every row valid, two weeks, all three languages."""
    body = upload(client_a, "unar-buildathon-demo.csv").json()
    assert (body["status"], body["total_rows"], body["valid_rows"], body["excluded_rows"]) == ("validated", 36, 36, 0)
    assert start(client_a, body["id"]).status_code in (201, 202)
