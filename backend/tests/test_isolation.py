"""Workspace isolation: independent sessions A and B; missing, foreign, revoked and expired sessions."""

from datetime import timedelta

import pytest
from sqlalchemy import update

from app.models import WorkspaceSession, utcnow
from tests.helpers import new_analysis, run_all, start, upload


@pytest.fixture()
def a_data(client_a):
    up = upload(client_a).json()
    analysis_id = start(client_a, up["id"]).json()["id"]
    run_all()
    review_id = client_a.get(f"/api/v1/analyses/{analysis_id}/reviews").json()["items"][0]["id"]
    return {"upload": up["id"], "analysis": analysis_id, "review": review_id}


def foreign_requests(ids):
    a, r, u = ids["analysis"], ids["review"], ids["upload"]
    return [
        ("get", f"/api/v1/uploads/{u}", None),
        ("post", "/api/v1/analyses", {"upload_id": u}),
        ("get", f"/api/v1/analyses/{a}", None),
        ("get", f"/api/v1/analyses/{a}/status", None),
        ("get", f"/api/v1/analyses/{a}/reviews", None),
        ("get", f"/api/v1/analyses/{a}/export", None),
        ("get", f"/api/v1/analyses/{a}/dashboard", None),
        ("get", f"/api/v1/analyses/{a}/weeks", None),
        ("get", f"/api/v1/analyses/{a}/report", None),
        ("post", f"/api/v1/analyses/{a}/report/insights", None),
        ("post", f"/api/v1/analyses/{a}/retry", None),
        ("get", f"/api/v1/reviews/{r}", None),
        ("patch", f"/api/v1/reviews/{r}", {"status": "resolved"}),
        ("delete", f"/api/v1/analyses/{a}", None),
    ]


def call(client, method, path, body):
    return getattr(client, method)(path, json=body) if body is not None else getattr(client, method)(path)


def test_foreign_ids_are_hidden_from_workspace_b(client_a, client_b, a_data):
    for method, path, body in foreign_requests(a_data):
        res = call(client_b, method, path, body)
        assert res.status_code == 404, (method, path, res.status_code)
        assert res.json()["error"]["code"] == "not_found"
    assert client_b.get("/api/v1/analyses").json()["total"] == 0
    # A's data is untouched by B's attempts (delete, resolve, retry).
    assert client_a.get(f"/api/v1/analyses/{a_data['analysis']}").status_code == 200
    assert client_a.get(f"/api/v1/reviews/{a_data['review']}").json()["status"] == "open"


def test_missing_session_is_rejected_everywhere(anon, a_data):
    extra = [("get", "/api/v1/analyses", None), ("get", "/api/v1/sessions/me", None), ("post", "/api/v1/demo", None)]
    for method, path, body in [*foreign_requests(a_data), *extra]:
        res = call(anon, method, path, body)
        assert res.status_code == 401, (method, path)
        assert res.json()["error"]["code"] == "unauthenticated"


def test_forged_cookie_rejected(anon):
    anon.cookies.set("unar_session", "forged-token")
    assert anon.get("/api/v1/sessions/me").status_code == 401


def test_revoked_and_expired_sessions_rejected(client_a, db):
    assert client_a.get("/api/v1/sessions/me").status_code == 200
    db.execute(update(WorkspaceSession).values(revoked_at=utcnow()))
    db.commit()
    assert client_a.get("/api/v1/sessions/me").status_code == 401
    db.execute(update(WorkspaceSession).values(revoked_at=None, expires_at=utcnow() - timedelta(minutes=1)))
    db.commit()
    assert client_a.get("/api/v1/analyses").status_code == 401


def test_two_workspaces_process_independently(client_a, client_b):
    a = new_analysis(client_a)
    b = new_analysis(client_b, "unar-synthetic-200.csv")
    run_all()
    assert client_a.get(f"/api/v1/analyses/{a}/status").json()["done"] == 20
    assert client_b.get(f"/api/v1/analyses/{b}/status").json()["done"] == 200
    assert client_a.get(f"/api/v1/analyses/{b}/status").status_code == 404
    a_ids = {r["review_id"] for r in client_a.get(f"/api/v1/analyses/{a}/reviews",
                                                    params={"page_size": 100}).json()["items"]}
    export_b = client_b.get(f"/api/v1/analyses/{b}/export").content.decode("utf-8-sig")
    assert not any(rid in export_b for rid in a_ids)


def test_session_cookie_is_http_only(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        res = c.post("/api/v1/sessions")
        cookie = res.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=lax" in cookie
        assert "unar_session" not in res.text  # token never in the body
