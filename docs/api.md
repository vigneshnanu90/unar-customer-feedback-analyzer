# API guide

The full contract (conventions, every route, error codes, shapes and data model) is in [`contracts/api.md`](../contracts/api.md). The machine-readable schema is [`contracts/openapi.json`](../contracts/openapi.json), and a running API serves interactive docs at http://localhost:8000/docs.

This page walks through a complete analysis with `curl`.

## Walkthrough

All routes are under `/api/v1` and authenticate with the httpOnly `unar_session` cookie, so keep a cookie jar.

```bash
API=http://127.0.0.1:8000/api/v1

# 1. Create an anonymous workspace session
curl -s -c jar.txt -X POST $API/sessions
# → {"workspace_id": "...", "ai_mode": "demo", "ai_provider": "fixture", ...}

# 2. Upload and validate a CSV
curl -s -b jar.txt -F "file=@samples/unar-synthetic-20.csv;type=text/csv" $API/uploads
# → {"id": "<upload_id>", "status": "validated", "valid_rows": 20, "excluded_rows": 0, "preview": [...], ...}

# 3. Start the analysis (idempotent per key and per upload)
curl -s -b jar.txt -X POST $API/analyses \
  -H "Content-Type: application/json" -H "Idempotency-Key: first-run" \
  -d '{"upload_id": "<upload_id>"}'
# → 202 {"id": "<analysis_id>", "status": "queued", ...}

# 4. Poll progress until status is completed (or partial / failed)
curl -s -b jar.txt $API/analyses/<analysis_id>/status
# → {"status": "completed", "total": 20, "done": 20, "failed": 0, "pending": 0, "reconciled": true, ...}

# 5. Read results: urgent first, filters combine with AND
curl -s -b jar.txt "$API/analyses/<analysis_id>/reviews?urgency=high&status=open&page_size=50"

# 6. Dashboard metrics and weekly report
curl -s -b jar.txt $API/analyses/<analysis_id>/dashboard
curl -s -b jar.txt $API/analyses/<analysis_id>/weeks
curl -s -b jar.txt "$API/analyses/<analysis_id>/report?week_start=2026-12-14"          # numbers now; status says where the AI insights are
curl -s -b jar.txt -X POST "$API/analyses/<analysis_id>/report/insights?week_start=2026-12-14"   # 202: queue insights (idempotent)
# then poll the GET until status is ready, ai_unavailable or insufficient_data

# 7. Resolve a review, then export everything
curl -s -b jar.txt -X PATCH $API/reviews/<review_uuid> -H "Content-Type: application/json" -d '{"status": "resolved"}'
curl -s -b jar.txt -o unar-export.csv $API/analyses/<analysis_id>/export
```

`POST /api/v1/demo` loads the 200-review demo dataset and starts its analysis in one call; it always uses the fixture provider.

## Errors

Every error has the same envelope:

```json
{"error": {"code": "invalid_csv", "message": "...", "request_id": "...",
           "details": [{"row": 1, "field": "platform", "code": "missing_column", "message": "..."}]}}
```

Common codes: `unauthenticated` (401), `not_found` (404, also returned for another workspace's IDs), `invalid_csv` / `empty_upload` / `validation_error` (422), `payload_too_large` (413), `conflict` (409), `live_ai_disabled` (503). Every response carries an `X-Request-ID` header.

## Health probes

| Route | Meaning |
|---|---|
| `GET /health/live` | Process is up |
| `GET /health/ready` | Database answers; returns 503 otherwise |
