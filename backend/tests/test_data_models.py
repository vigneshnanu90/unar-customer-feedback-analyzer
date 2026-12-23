"""Data task: migrations, keys, tenant scoping and retention."""

from datetime import date, timedelta
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError

from alembic import command
from app.models import Analysis, Base, ReviewResult, Upload, UploadRow, Workspace, WorkspaceSession, utcnow
from app.services.retention import purge_analysis, purge_expired

BACKEND = Path(__file__).resolve().parents[1]


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_empty_upgrade_matches_models_and_downgrades(tmp_path, database_url):
    url = database_url if not database_url.startswith("sqlite") else f"sqlite:///{(tmp_path / 'mig.db').as_posix()}"
    eng = create_engine(url)
    Base.metadata.drop_all(eng)
    with eng.begin() as conn:
        conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    cfg = alembic_config(url)
    command.upgrade(cfg, "head")
    with eng.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": False}), Base.metadata)
    assert diff == [], diff
    command.downgrade(cfg, "base")
    assert set(inspect(eng).get_table_names()) <= {"alembic_version"}
    eng.dispose()


def make_workspace(db, name="A") -> Workspace:
    ws = Workspace(name=name)
    db.add(ws)
    db.flush()
    return ws


def make_batch(db, ws: Workspace, n=3, created_at=None) -> Analysis:
    up = Upload(workspace_id=ws.id, filename="t.csv", status="validated", total_rows=n, valid_rows=n,
                excluded_rows=0, exclusions=[], extra_columns=[], is_demo=False)
    if created_at:
        up.created_at = created_at
    db.add(up)
    db.flush()
    an = Analysis(workspace_id=ws.id, upload_id=up.id, status="queued", mode="demo", provider="fixture", total=n)
    db.add(an)
    db.flush()
    for i in range(n):
        common = {"workspace_id": ws.id, "row_number": i + 2, "review_id": f"R{i}", "review_date": date(2026, 12, 14),
                      "platform": "Zomato", "rating": 3, "review_text": "ok"}
        db.add(UploadRow(upload_id=up.id, **common))
        db.add(ReviewResult(analysis_id=an.id, **common))
    db.commit()
    return an


def test_unique_result_per_batch_and_review_id(db):
    ws = make_workspace(db)
    an = make_batch(db, ws, n=1)
    db.add(ReviewResult(analysis_id=an.id, workspace_id=ws.id, row_number=9, review_id="R0",
                        review_date=date(2026, 12, 14), platform="Google", rating=1, review_text="dup"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_one_analysis_per_upload_and_idempotency_key_scoped(db):
    a, b = make_workspace(db, "A"), make_workspace(db, "B")
    an = make_batch(db, a, n=1)
    an.idempotency_key = "k1"
    db.commit()
    other = make_batch(db, b, n=1)
    other.idempotency_key = "k1"  # same key in another workspace is allowed
    db.commit()
    db.add(Analysis(workspace_id=a.id, upload_id=an.upload_id, status="queued", mode="demo", provider="fixture"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_purge_analysis_is_workspace_scoped(db):
    a, b = make_workspace(db, "A"), make_workspace(db, "B")
    an_a, an_b = make_batch(db, a), make_batch(db, b)
    purge_analysis(db, b.id, an_a.id)  # B cannot purge A's batch
    db.commit()
    assert db.get(Analysis, an_a.id) is not None
    purge_analysis(db, a.id, an_a.id)
    db.commit()
    assert db.get(Analysis, an_a.id) is None
    assert db.scalars(select(ReviewResult).where(ReviewResult.analysis_id == an_a.id)).all() == []
    assert db.scalars(select(Upload).where(Upload.workspace_id == a.id)).all() == []
    assert db.get(Analysis, an_b.id) is not None


def test_retention_purges_old_batches_and_expired_sessions(db):
    ws = make_workspace(db)
    old = make_batch(db, ws, created_at=utcnow() - timedelta(days=31))
    fresh = make_batch(db, ws)
    db.add(WorkspaceSession(workspace_id=ws.id, token_hash="x" * 64, expires_at=utcnow() - timedelta(days=1)))
    db.commit()
    result = purge_expired(db, retention_days=30)
    assert result == {"uploads": 1, "sessions": 1}
    assert db.get(Analysis, old.id) is None
    assert db.get(Analysis, fresh.id) is not None
    assert db.scalars(select(UploadRow).where(UploadRow.upload_id == old.upload_id)).all() == []
