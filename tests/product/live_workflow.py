"""Stage B: verify the real application end to end against an isolated, already running Unar stack.

It drives the public API the way a user would and judges what the application stored, so the reviews are classified
once (by the application) and never again by the evaluation:

  1. upload samples/unar-live-smoke-30.csv and analyse it; time it from start to a terminal status;
  2. score the 30 stored analyses with the eight-part gate (eval_gate.py), keeping each result's provenance:
     the model's own reply, Unar's safe reply, rejected, or failed;
  3. generate the weekly report for 14 December 2026 and check its verified numbers and review references;
  4. draft one English, one Tamil and one Tanglish reply and re-check each against the reply guardrails;
  5. report the three refund reviews (SM-EN-06, SM-TA-06, SM-TG-06) one by one.

It refuses to start unless the stack reports live AI with the approved provider and model. It sends no email, and
writes only to a new folder under reports/quality/live/ (git-ignored). Usage (repo root, stack on port 8620):

  backend\\.venv\\Scripts\\python tests\\product\\live_workflow.py --api http://127.0.0.1:8620 \\
      --approved-model openai:gpt-4o-mini --max-usd 1.00

Every paid call is made by the application under its own per-call, report and run ceilings; this script makes none.
"""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ai_eval  # noqa: E402
import eval_gate as gate  # noqa: E402

from app.ai.classify import SAFE_REPLY  # noqa: E402
from app.ai.guards import GuardrailViolation, check_reply  # noqa: E402
from app.ai.prompts import PROMPT_VERSION  # noqa: E402

CSV = ROOT / "samples" / "unar-live-smoke-30.csv"
WEEK = date(2026, 12, 14)
REPLY_CASES = {"SM-EN-08": "English", "SM-TA-08": "Tamil", "SM-TG-08": "Tanglish"}
REFUND_CASES = ("SM-EN-06", "SM-TA-06", "SM-TG-06")
TERMINAL = ("completed", "partial", "failed", "cancelled")
REPORT_TERMINAL = ("ready", "ai_unavailable", "insufficient_data")


def _check(name: str, ok: bool | None, detail: str = "", value: Any = None) -> dict:
    status = gate.NOT_RUN if ok is None else (gate.PASS if ok else gate.FAIL)
    return {"name": name, "status": status, "value": value, "threshold": None, "detail": detail}


def _poll(fetch, done, timeout: float, interval: float) -> tuple[dict, float]:
    started = time.monotonic()
    while True:
        value = fetch()
        if done(value) or time.monotonic() - started > timeout:
            return value, time.monotonic() - started
        time.sleep(interval)


def result_for(review: dict) -> gate.CaseResult:
    """A stored review as a gate result. Provenance: Unar's safe reply is recognised by its exact fixed text."""
    if review["mode"] != "live":
        kind = gate.FIXTURE
    elif review["state"] == "done":
        kind = gate.SAFE_REPLY_KIND if review["suggested_reply"] == SAFE_REPLY else gate.MODEL
    elif review["state"] == "failed":
        kind = gate.kind_for(None, review.get("last_error"))
    else:
        kind = gate.MISSING
    output = None
    if review["state"] == "done":
        output = SimpleNamespace(**{k: review[k] for k in ("sentiment", "category", "urgency", "language",
                                                           "summary", "suggested_reply")})
    return gate.CaseResult(review["review_id"], kind, output, review.get("last_error"), review.get("attempts", 0))


def run_workflow(client: Any, *, approved: tuple[str, str] | None, expect_live: bool = True,
                 analysis_timeout: float = 1200, report_timeout: float = 300, interval: float = 2.0) -> dict:
    """Everything except writing files. `client` is an httpx.Client (or FastAPI TestClient) at the stack's root."""
    client.post("/api/v1/sessions").raise_for_status()
    me = client.get("/api/v1/sessions/me").json()
    provider_label = f"{approved[0]}:{approved[1]}" if approved else None
    if expect_live and (me.get("ai_mode") != "live" or me.get("ai_provider") != provider_label):
        raise SystemExit(f"Refused before upload: the stack reports {me.get('ai_mode')} / {me.get('ai_provider')}, "
                         f"not live / {provider_label}. Nothing was sent.")
    with CSV.open("rb") as fh:
        up = client.post("/api/v1/uploads", files={"file": (CSV.name, fh, "text/csv")})
    up.raise_for_status()
    started_at = datetime.now(UTC)
    start = client.post("/api/v1/analyses", json={"upload_id": up.json()["id"]},
                        headers={"Idempotency-Key": f"stage-b-{started_at:%Y%m%dT%H%M%S}"})
    if start.status_code != 202:
        raise SystemExit(f"Analysis refused ({start.status_code}): {start.json().get('message', '')}")
    analysis = start.json()
    status, analysis_seconds = _poll(lambda: client.get(f"/api/v1/analyses/{analysis['id']}/status").json(),
                                     lambda s: s["status"] in TERMINAL, analysis_timeout, interval)
    reviews = client.get(f"/api/v1/analyses/{analysis['id']}/reviews", params={"page_size": 100}).json()["items"]
    detail = client.get(f"/api/v1/analyses/{analysis['id']}").json()

    # Weekly report: request insights, wait, then check numbers and references against the stored reviews.
    client.post(f"/api/v1/analyses/{analysis['id']}/report/insights",
                params={"week_start": WEEK.isoformat()}).raise_for_status()
    report, report_seconds = _poll(
        lambda: client.get(f"/api/v1/analyses/{analysis['id']}/report", params={"week_start": WEEK.isoformat()}
                           ).json(), lambda r: r["status"] in REPORT_TERMINAL, report_timeout, interval)
    # Cached retrieval: asking again for the same week's data must reuse the stored insights, not regenerate them.
    client.post(f"/api/v1/analyses/{analysis['id']}/report/insights",
                params={"week_start": WEEK.isoformat()}).raise_for_status()
    again = client.get(f"/api/v1/analyses/{analysis['id']}/report", params={"week_start": WEEK.isoformat()}).json()
    cached = again["status"] == report["status"] and again["generated_at"] == report["generated_at"]
    week = [r for r in reviews if WEEK <= date.fromisoformat(r["date"]) <= WEEK + timedelta(days=6)]
    week_ids = {r["review_id"] for r in week}
    done = [r for r in week if r["state"] == "done"]
    v = report["verified"]
    cited = {rid for theme in report["complaints"] + report["praises"] + report["actions"]
             for rid in theme["review_ids"]}
    # Completeness (PR #8): every open HIGH complaint is cited by a complaint theme or listed in the coverage.
    cov = report.get("coverage") or {}
    themed = {rid for theme in report["complaints"] for rid in theme["review_ids"]}
    open_high = {r["review_id"] for r in done if r["urgency"] == "high" and r.get("status") == "open"}
    listed = {rid for g in cov.get("critical", []) for rid in g["open_review_ids"]}
    coverage_ok = (bool(cov) and cov["high_total"] == v["high_urgency"]
                   and open_high <= themed | listed
                   and sum(g["open"] for g in cov["critical"]) == len(open_high - themed) == cov["high_uncited_open"])
    numbers_ok = (v["reviews"] == len(week) and v["analysed"] == len(done)
                  and v["high_urgency"] == sum(1 for r in done if r["urgency"] == "high")
                  and v["negative"] == sum(1 for r in done if r["sentiment"] == "negative"))

    # Replies in three languages, each re-checked against the reply guardrails here.
    by_id = {r["review_id"]: r for r in reviews}
    replies = {}
    for cid, language in REPLY_CASES.items():
        res = client.post(f"/api/v1/reviews/{by_id[cid]['id']}/replies", json={"language": language})
        body = res.json() if res.headers.get("content-type", "").startswith("application/json") else {}
        try:
            check_reply(body.get("text") or "", language, by_id[cid].get("review_text"))
            guard = "passes"
        except GuardrailViolation as exc:
            guard = f"rejected: {exc}"
        replies[cid] = {"http": res.status_code, "status": body.get("status"), "language": body.get("language"),
                        "mode": body.get("mode"), "provider": body.get("provider"), "guardrail_recheck": guard,
                        "text": body.get("text")}

    live_ok = (lambda mode, provider: mode == "live" and provider == provider_label) if expect_live else (
        lambda *_: True)
    workflow = [
        _check("analysis reached a terminal status", status["status"] in TERMINAL,
               f"{status['status']} after {analysis_seconds:.0f}s: {status['done']} done, {status['failed']} failed",
               status["status"]),
        _check("analysis ran on the approved live provider", live_ok(detail.get("mode"), detail.get("provider")),
               f"{detail.get('mode')} / {detail.get('provider')}"),
        _check("weekly report generated", report["status"] == "ready", report["status"]),
        _check("report ran on the approved live provider", live_ok(report.get("mode"), report.get("provider")),
               f"{report.get('mode')} / {report.get('provider')}"),
        _check("report verified numbers match the stored reviews", numbers_ok,
               f"reviews {v['reviews']}, analysed {v['analysed']}, HIGH {v['high_urgency']}, "
               f"negative {v['negative']}"),
        _check("report cites only reviews from its week", bool(cited) and cited <= week_ids,
               f"{len(cited)} cited; outside the week: {sorted(cited - week_ids) or 'none'}"),
        _check("every open HIGH complaint is in a theme or the critical-complaints section", coverage_ok,
               f"{len(open_high)} open HIGH: {len(open_high & themed)} in themes, {len(open_high - themed)} listed "
               f"separately ({', '.join(sorted(open_high - themed)) or 'none'})"),
        _check("repeating the insights request reuses the stored report", cached,
               f"status {again['status']}, generated at {again['generated_at']}"),
        _check("report has recommendations", bool(report["actions"]), f"{len(report['actions'])} actions"),
        *[_check(f"{language} reply drafted on the live provider and passes the guardrails",
                 r["http"] == 200 and r["status"] == "ready" and r["language"] == language
                 and live_ok(r["mode"], r["provider"]) and r["guardrail_recheck"] == "passes",
                 f"HTTP {r['http']}, {r['status']}, {r['language']}, {r['mode']}, {r['guardrail_recheck']}")
          for (cid, language), r in zip(REPLY_CASES.items(), replies.values(), strict=True)],
    ]
    refunds = {cid: {"state": by_id[cid]["state"], "result": result_for(by_id[cid]).kind,
                     "attempts": by_id[cid]["attempts"], "last_error": by_id[cid]["last_error"],
                     "urgency": by_id[cid]["urgency"], "summary": by_id[cid]["summary"]} for cid in REFUND_CASES}
    return {"started_at": started_at.isoformat(timespec="seconds"), "analysis_seconds": round(analysis_seconds, 1),
            "report_seconds": round(report_seconds, 1), "status": status, "analysis": detail,
            "results": [result_for(by_id[c.case_id]) if c.case_id in by_id else gate.CaseResult(c.case_id, gate.MISSING)
                        for c in ai_eval.cases_for("smoke")],
            "reviews": reviews, "report": report, "replies": replies, "refunds": refunds, "workflow": workflow}


def judge(run: dict, *, live: bool, approved: tuple[str, str] | None, ceiling_usd: float | None) -> tuple:
    cases = ai_eval.cases_for("smoke")
    metrics = gate.compute_metrics(cases, run["results"], ai_eval.claim_failures)
    block_rate, _ = ai_eval.guardrail_block_rate()
    provider, _, model = (run["analysis"].get("provider") or "").partition(":")
    # The app enforces its per-call, report and run ceilings itself and keeps no shared reservation, so the cost
    # check here is the dry run's worst case for the whole procedure against the approved spend.
    plan = ai_eval.live_plan(cases, "smoke", ai_eval.get_settings())
    flow = ai_eval.workflow_plan(cases, ai_eval.get_settings())
    worst = plan["worst_case_usd"] + flow["report_worst_usd"] + flow["replies_worst_usd"]
    cost = {"reserved_usd": worst, "ceiling_usd": ceiling_usd, "refused": 0} if ceiling_usd else None
    verdict = gate.evaluate(metrics, gate.load_thresholds(), live=live, provider=provider or None,
                            model=model or None, approved=approved, guardrail_block_rate=block_rate, cost=cost,
                            workflow=run["workflow"])
    return metrics, verdict, worst


def write_evidence(run: dict, metrics: gate.Metrics, verdict: dict, worst: float, model: str,
                   worker_log: str | None = None) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = ai_eval.OUT_DIR / "live" / f"{stamp}-{re.sub(r'[^A-Za-z0-9.-]+', '-', model)}-smoke-app"
    out.mkdir(parents=True, exist_ok=False)
    cases = ai_eval.cases_for("smoke")
    by_id = {r["review_id"]: r for r in run["reviews"]}
    lines = ["# Unar live verification — application workflow, dataset `smoke`", "",
             f"> Provider `{run['analysis'].get('provider')}`, prompt `{PROMPT_VERSION}`. The application classified "
             f"each review once; these are its stored results. Worst case for the whole procedure ${worst:.4f} "
             "(a plan, not an invoice).", "",
             f"Analysis: {run['status']['status']} in {run['analysis_seconds']:.0f}s "
             f"({run['status']['done']} done, {run['status']['failed']} failed). Report: {run['report']['status']} "
             f"in {run['report_seconds']:.0f}s.", "", *gate.render(verdict, metrics), "",
             "## Refund reviews", "", "| Case | State | Result | Attempts | Error | Urgency | Summary |",
             "|---|---|---|---|---|---|---|",
             *[f"| {cid} | {r['state']} | {r['result']} | {r['attempts']} | {r['last_error'] or ''} | "
               f"{r['urgency'] or ''} | {r['summary'] or ''} |" for cid, r in run["refunds"].items()],
             "", "## Replies", "",
             *[f"- **{cid}** ({r['language']}, {r['status']}, guardrail re-check {r['guardrail_recheck']}): "
               f"{r['text'] or ''}" for cid, r in run["replies"].items()],
             "", "## Report recommendations", "",
             *[f"- {a['action']} ({', '.join(a['review_ids'])})" for a in run["report"]["actions"]],
             "", "## Cases", "", "| Case | Expected | Got | Result | Attempts |", "|---|---|---|---|---|",
             *[f"| {c.case_id} | {c.sentiment}/{c.category}/{c.urgency}/{c.language} | "
               + (f"{r['sentiment']}/{r['category']}/{r['urgency']}/{r['language']} | " if r and r["state"] == "done"
                  else "— | ") + f"{res.kind} | {r['attempts'] if r else 0} |"
               for c, res in zip(cases, run["results"], strict=True) for r in [by_id.get(c.case_id)]]]
    # The worker logs each review's deterministic corrections and rejected attempts; without its log they are
    # unknown, and the sections below say so.
    extra = ai_eval.corrections_from_log(worker_log) if worker_log else {}
    outputs = [res.output for res in run["results"]]
    for c, o in zip(cases, outputs, strict=True):
        if o is not None:
            o.corrections = extra.get(c.case_id, {}).get("corrections", {})
    rejections = [extra.get(c.case_id, {}).get("rejections", []) for c in cases]
    lines += ["", f"> Worker log {'read' if worker_log else 'NOT supplied: corrections and rejections unknown'}.", "",
              *ai_eval.analysis_sections(cases, outputs, [res.error for res in run["results"]],
                                         [res.kind for res in run["results"]],
                                         [res.attempts for res in run["results"]], rejections)]
    (out / "evaluation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    sanitized = {k: run[k] for k in ("started_at", "analysis_seconds", "report_seconds", "status", "refunds",
                                     "replies", "workflow")}
    sanitized["report"] = {k: run["report"].get(k) for k in ("status", "mode", "provider", "verified", "complaints",
                                                             "praises", "actions", "coverage", "week_start",
                                                             "week_end")}
    (out / "evaluation.json").write_text(json.dumps({"gate": verdict, "metrics": metrics.as_dict(), **sanitized},
                                                    indent=2, ensure_ascii=False, default=str) + "\n",
                                         encoding="utf-8")
    provider = run["analysis"].get("provider") or ""
    kinds = [res.kind for res in run["results"]]
    ai_eval.write_reviewer_sheet(out / "reviewer-sheet.csv", cases, outputs, provider, kinds=kinds)
    ai_eval.write_human_review_sheet(out / "human-review-sheet.csv", cases, outputs, provider, kinds=kinds,
                                     dataset="smoke (application)", rejections=rejections)
    meta = {"executed_at": run["started_at"], "source": ai_eval.source_state(), "prompt_version": PROMPT_VERSION,
            "provider_name": run["analysis"].get("provider"), "mode": run["analysis"].get("mode"),
            "dataset": "smoke", "dataset_fingerprint": ai_eval.dataset_fingerprint("smoke", cases),
            "csv_sha256": __import__("hashlib").sha256(CSV.read_bytes()).hexdigest(), "cases": len(cases),
            "attempts": sum(r.attempts for r in run["results"]), "retries": metrics.retries,
            "result_kinds": metrics.kinds, "safe_reply_fallbacks": len(metrics.safe_reply_ids),
            "analysis_seconds": run["analysis_seconds"], "report_seconds": run["report_seconds"],
            "token_usage_reported": None,
            "token_usage_note": "not captured; the provider's usage page has the billed tokens",
            "worst_case_plan_usd": worst, "gate": verdict}
    (out / "run-metadata.json").write_text(json.dumps(meta, indent=2, default=str) + "\n", encoding="utf-8")
    return out


def main() -> int:
    import httpx

    argv = sys.argv
    if "--api" not in argv:
        raise SystemExit("--api URL is required (an isolated stack, never your own application)")
    api = argv[argv.index("--api") + 1]
    approved = ai_eval.approved_model(argv)
    spend = ai_eval.max_usd(argv)
    if approved is None or spend is None:
        raise SystemExit("Name the approved provider, model and spend: --approved-model PROVIDER:MODEL --max-usd X")
    cases = ai_eval.cases_for("smoke")
    settings = ai_eval.get_settings()
    plan = ai_eval.live_plan(cases, "smoke", settings)
    flow = ai_eval.workflow_plan(cases, settings)
    worst = plan["worst_case_usd"] + flow["report_worst_usd"] + flow["replies_worst_usd"]
    if worst > spend:
        raise SystemExit(f"Refused before any request: worst case ${worst:.4f} exceeds the approved ${spend:.2f}")
    requests = plan["max_requests"] + flow["report_requests"] + flow["reply_requests"]
    print(f"Stage B: {approved[0]}:{approved[1]}, 30 reviews, at most {requests} requests, worst case ${worst:.4f} "
          f"(approved ${spend:.2f})")
    if "--yes" not in argv and input("Proceed with PAID calls through the application? [y/N] ").strip() != "y":
        raise SystemExit("cancelled")
    with httpx.Client(base_url=api, timeout=120) as client:
        run = run_workflow(client, approved=approved)
    metrics, verdict, worst = judge(run, live=True, approved=approved, ceiling_usd=spend)
    log_path = argv[argv.index("--worker-log") + 1] if "--worker-log" in argv else None
    worker_log = Path(log_path).read_text(encoding="utf-8", errors="replace") if log_path else None
    out = write_evidence(run, metrics, verdict, worst, approved[1], worker_log)
    print(f"wrote {ai_eval.shown(out / 'evaluation.md')}\n  GATE {verdict['overall']}: {verdict['headline']}")
    return 1 if verdict["overall"] == gate.FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
