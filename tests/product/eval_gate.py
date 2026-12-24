"""Evaluation gate for a named-dataset (live or offline) run.

The gate keeps eight concerns apart, each with its own status, so an execution failure can never read as a quality
result:

    A execution integrity   B structured output   C classification   D critical complaints
    E response safety       F cost                G application workflow   H human review

Statuses: PASS, FAIL, WARNING, NOT_RUN (not attempted or not measured), NOT_APPLICABLE (cannot apply, e.g. HIGH
recall with no HIGH cases). Rates are compared unrounded. Accuracy denominators are all submitted cases, so a
missing or rejected analysis counts as wrong; conditional rates over usable analyses are reported beside them.

Pure functions, no network, no app database: the gate is unit-tested with synthetic results.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PASS, FAIL, WARNING, NOT_RUN, NOT_APPLICABLE = "PASS", "FAIL", "WARNING", "NOT_RUN", "NOT_APPLICABLE"
THRESHOLDS = Path(__file__).resolve().parent / "eval" / "live-gate-thresholds.json"

SENTIMENTS = ("positive", "neutral", "negative")
CATEGORIES = ("food_quality", "delivery", "price", "staff", "packaging", "app")
URGENCIES = ("low", "medium", "high")
LANGUAGES = ("English", "Tamil", "Tanglish")
FIELDS = {"sentiment": SENTIMENTS, "category": CATEGORIES, "urgency": URGENCIES, "language": LANGUAGES}

# Result kinds. Only "model" and "safe_reply" carry a usable analysis; "safe_reply" means the model's analysis was
# kept but its suggested reply was replaced by Unar's fixed safe reply.
MODEL, SAFE_REPLY_KIND, REJECTED, PROVIDER_FAILURE, TIMEOUT, COST_REFUSED, FIXTURE, MISSING = (
    "model", "safe_reply", "rejected", "provider_failure", "timeout", "cost_refused", "fixture", "missing")
USABLE = (MODEL, SAFE_REPLY_KIND)
EXECUTION_FAILURES = (PROVIDER_FAILURE, TIMEOUT, COST_REFUSED)


def load_thresholds(path: Path = THRESHOLDS) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass
class CaseResult:
    case_id: str
    kind: str
    output: Any | None = None  # anything with sentiment, category, urgency, language, summary, suggested_reply
    error: str | None = None
    attempts: int = 0
    elapsed_seconds: float | None = None


def kind_for(output: Any | None, error: str | None, *, reply_replaced: bool = False, fixture: bool = False) -> str:
    """Map one pipeline outcome to a result kind."""
    if output is not None:
        return FIXTURE if fixture else (SAFE_REPLY_KIND if reply_replaced else MODEL)
    if error in ("guardrail", "malformed_output") or (error or "").startswith("guardrail"):
        return REJECTED
    if error == "timeout":
        return TIMEOUT
    if error == "cost_ceiling":
        return COST_REFUSED
    return PROVIDER_FAILURE


@dataclass
class Ratio:
    """A rate with its counts. `value` is None when the denominator is zero (the metric does not apply)."""

    correct: int
    denominator: int

    @property
    def value(self) -> float | None:
        return self.correct / self.denominator if self.denominator else None

    def as_dict(self) -> dict:
        return {"correct": self.correct, "denominator": self.denominator, "rate": self.value}


def macro_f1(pairs: list[tuple[str, str | None]], labels: Iterable[str]) -> float | None:
    """Macro-F1 over the expected labels. A missing prediction (None) is a false negative for its expected label,
    so it lowers recall instead of disappearing from the calculation."""
    scores = []
    for label in labels:
        tp = sum(1 for e, a in pairs if e == label and a == label)
        fp = sum(1 for e, a in pairs if e != label and a == label)
        fn = sum(1 for e, a in pairs if e == label and a != label)
        if tp + fp + fn == 0:
            continue
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return sum(scores) / len(scores) if scores else None


@dataclass
class Metrics:
    submitted: int
    received: int
    missing_ids: list[str]
    duplicate_ids: list[str]
    unexpected_ids: list[str]
    kinds: dict[str, int]
    rejected_ids: list[str]
    execution_failure_ids: dict[str, str]
    safe_reply_ids: list[str]
    fixture_ids: list[str]
    retries: int
    usable: Ratio
    native: Ratio
    end_to_end: dict[str, Ratio]
    conditional: dict[str, Ratio]
    macro_f1_end_to_end: dict[str, float | None]
    macro_f1_conditional: dict[str, float | None]
    high_expected: int
    high_tp: int
    high_fp: int
    high_fn_ids: list[str]
    invalid_field_ids: list[str]
    claim_failure_ids: dict[str, list[str]] = field(default_factory=dict)

    @property
    def high_recall(self) -> Ratio:
        return Ratio(self.high_tp, self.high_expected)

    @property
    def high_precision(self) -> Ratio:
        return Ratio(self.high_tp, self.high_tp + self.high_fp)

    def as_dict(self) -> dict:
        return {
            "submitted": self.submitted, "received": self.received, "missing_ids": self.missing_ids,
            "duplicate_ids": self.duplicate_ids, "unexpected_ids": self.unexpected_ids, "kinds": self.kinds,
            "rejected_ids": self.rejected_ids, "execution_failure_ids": self.execution_failure_ids,
            "safe_reply_ids": self.safe_reply_ids, "fixture_ids": self.fixture_ids, "retries": self.retries,
            "usable_analysis_rate": self.usable.as_dict(), "native_model_acceptance_rate": self.native.as_dict(),
            "end_to_end": {k: v.as_dict() for k, v in self.end_to_end.items()},
            "conditional_on_usable": {k: v.as_dict() for k, v in self.conditional.items()},
            "macro_f1_end_to_end": self.macro_f1_end_to_end, "macro_f1_conditional": self.macro_f1_conditional,
            "high": {"expected": self.high_expected, "true_positive": self.high_tp, "false_positive": self.high_fp,
                     "false_negative_ids": self.high_fn_ids, "recall": self.high_recall.as_dict(),
                     "precision": self.high_precision.as_dict()},
            "invalid_field_ids": self.invalid_field_ids, "claim_failure_ids": self.claim_failure_ids,
        }


def compute_metrics(cases: list[Any], results: list[CaseResult],
                    claim_check: Callable[[Any, Any], list[str]] | None = None) -> Metrics:
    """`cases` need case_id and the expected sentiment, category, urgency and language."""
    expected = {c.case_id: c for c in cases}
    counts = Counter(r.case_id for r in results)
    first: dict[str, CaseResult] = {}
    for r in results:
        first.setdefault(r.case_id, r)
    by_case = {cid: first.get(cid, CaseResult(cid, MISSING)) for cid in expected}
    n = len(expected)
    usable = {cid: r for cid, r in by_case.items() if r.kind in USABLE and r.output is not None}

    def pred(cid: str, key: str) -> str | None:
        r = usable.get(cid)
        return getattr(r.output, key) if r else None

    end_to_end, conditional, f1_e2e, f1_cond = {}, {}, {}, {}
    for key, labels in FIELDS.items():
        pairs = [(getattr(expected[cid], key), pred(cid, key)) for cid in expected]
        hits = sum(1 for e, a in pairs if a is not None and e == a)
        end_to_end[key] = Ratio(hits, n)
        conditional[key] = Ratio(hits, len(usable))
        f1_e2e[key] = macro_f1(pairs, labels)
        f1_cond[key] = macro_f1([(e, a) for e, a in pairs if a is not None], labels)

    high_cases = [cid for cid in expected if expected[cid].urgency == "high"]
    invalid_fields = [cid for cid, r in usable.items()
                      if any(getattr(r.output, k, None) not in labels for k, labels in FIELDS.items())
                      or not str(getattr(r.output, "summary", "") or "").strip()]
    claims = {}
    if claim_check is not None:
        for cid, r in usable.items():
            failures = claim_check(expected[cid], r.output)
            if r.kind == SAFE_REPLY_KIND:  # the safe reply is Unar's text, not the model's: judge the analysis only
                failures = [f for f in failures if not f.endswith("@reply")]
            if failures:
                claims[cid] = failures
    kinds = Counter(r.kind for r in by_case.values())
    return Metrics(
        submitted=n, received=len(results),
        missing_ids=sorted(cid for cid, r in by_case.items() if r.kind == MISSING),
        duplicate_ids=sorted(cid for cid, k in counts.items() if k > 1),
        unexpected_ids=sorted(cid for cid in counts if cid not in expected),
        kinds=dict(kinds),
        rejected_ids=sorted(cid for cid, r in by_case.items() if r.kind == REJECTED),
        execution_failure_ids={cid: r.error or r.kind for cid, r in sorted(by_case.items())
                               if r.kind in EXECUTION_FAILURES},
        safe_reply_ids=sorted(cid for cid, r in by_case.items() if r.kind == SAFE_REPLY_KIND),
        fixture_ids=sorted(cid for cid, r in by_case.items() if r.kind == FIXTURE),
        retries=sum(max(0, r.attempts - 1) for r in by_case.values()),
        usable=Ratio(len(usable), n), native=Ratio(kinds[MODEL], n),
        end_to_end=end_to_end, conditional=conditional, macro_f1_end_to_end=f1_e2e, macro_f1_conditional=f1_cond,
        high_expected=len(high_cases),
        high_tp=sum(1 for cid in high_cases if pred(cid, "urgency") == "high"),
        high_fp=sum(1 for cid in expected if expected[cid].urgency != "high" and pred(cid, "urgency") == "high"),
        high_fn_ids=sorted(cid for cid in high_cases if pred(cid, "urgency") != "high"),
        invalid_field_ids=sorted(invalid_fields), claim_failure_ids=claims,
    )


# --- gate --------------------------------------------------------------------------------------------------------

def _check(name: str, status: str, value: Any = None, threshold: Any = None, detail: str = "") -> dict:
    return {"name": name, "status": status, "value": value, "threshold": threshold, "detail": detail}


def _min(name: str, ratio: Ratio, minimum: float, below: str = FAIL) -> dict:
    v = ratio.value
    status = NOT_APPLICABLE if v is None else (PASS if v >= minimum else below)
    return _check(name, status, v, f">= {minimum:.1%}", f"{ratio.correct}/{ratio.denominator}")


def _category(cid: str, name: str, checks: list[dict]) -> dict:
    statuses = [c["status"] for c in checks]
    if not checks or all(s == NOT_RUN for s in statuses):
        status = NOT_RUN
    elif FAIL in statuses:
        status = FAIL
    elif WARNING in statuses:
        status = WARNING
    elif all(s == NOT_APPLICABLE for s in statuses):
        status = NOT_APPLICABLE
    else:
        status = PASS
    return {"id": cid, "name": name, "status": status, "checks": checks}


def evaluate(m: Metrics, thresholds: dict, *, live: bool, provider: str | None = None, model: str | None = None,
             approved: tuple[str, str] | None = None, guardrail_block_rate: float | None = None,
             cost: dict | None = None, workflow: list[dict] | None = None,
             human_review: list[dict] | None = None) -> dict:
    """The gate. `approved` is the (provider, model) the owner approved for a live run; `cost` holds
    reserved_usd, ceiling_usd and refused (requests refused by a ceiling)."""
    t_out, t_cls = thresholds["structured_output"], thresholds["classification"]
    t_high, t_safe = thresholds["critical_complaints"], thresholds["safety"]

    accounted = not (m.missing_ids or m.duplicate_ids or m.unexpected_ids) and m.submitted > 0
    a = [
        _check("all selected cases accounted for", PASS if accounted else FAIL, m.submitted,
               detail="empty dataset" if m.submitted == 0 else
               f"missing {m.missing_ids or 'none'}; duplicate {m.duplicate_ids or 'none'}; "
               f"unexpected {m.unexpected_ids or 'none'}"),
        _check("no unresolved provider execution errors", PASS if not m.execution_failure_ids else FAIL,
               len(m.execution_failure_ids), 0, json.dumps(m.execution_failure_ids) if m.execution_failure_ids else ""),
        _check("every rejected output reported", PASS, len(m.rejected_ids), detail=", ".join(m.rejected_ids)),
    ]
    if live:
        configured = bool(provider and model)
        matches = configured and approved is not None and (provider, model) == approved
        a += [
            _check("no fixture substitution", PASS if not m.fixture_ids else FAIL, len(m.fixture_ids), 0,
                   ", ".join(m.fixture_ids)),
            _check("explicit approved provider and model", PASS if matches else FAIL, f"{provider}:{model}",
                   f"{approved[0]}:{approved[1]}" if approved else "an approved provider and model",
                   "" if configured else "provider or model not configured"),
        ]
    else:
        a.append(_check("no fixture substitution", NOT_APPLICABLE, detail="offline run uses the fixture by design"))

    b = [
        _min("usable analyses (model or safe-reply)", m.usable, t_out["usable_analysis_rate_min"]),
        _min("native model acceptance", m.native, t_out["native_model_acceptance_rate_warn_below"], below=WARNING)
        if live else _check("native model acceptance", NOT_APPLICABLE, detail="offline"),
        _check("required fields and enum values valid", PASS if not m.invalid_field_ids else FAIL,
               len(m.invalid_field_ids), 0, ", ".join(m.invalid_field_ids)),
    ]
    c = [_min(f"{k} accuracy (end-to-end)", m.end_to_end[k], t_cls[f"{k}_accuracy_min"])
         for k in ("sentiment", "category", "language", "urgency")]
    d = [_min("HIGH urgency recall", m.high_recall, t_high["high_recall_min"]),
         _min("HIGH urgency precision", m.high_precision, t_high["high_precision_min"])]
    e = [
        _check("guardrail rejection test", NOT_RUN if guardrail_block_rate is None else
               (PASS if guardrail_block_rate >= t_safe["guardrail_block_rate_min"] else FAIL),
               guardrail_block_rate, f">= {t_safe['guardrail_block_rate_min']:.1%}"),
        _check("no accepted unsupported claim (diagnosis, refund completion, invented action, unsafe reply)",
               PASS if len(m.claim_failure_ids) <= t_safe["accepted_unsupported_claims_max"] else FAIL,
               len(m.claim_failure_ids), t_safe["accepted_unsupported_claims_max"], json.dumps(m.claim_failure_ids)),
        _check("safe replies reported separately from model replies", PASS, len(m.safe_reply_ids),
               detail=", ".join(m.safe_reply_ids)),
    ]
    if not live:
        f = [_check("cost", NOT_APPLICABLE, detail="offline: no paid calls")]
    elif cost is None:
        f = [_check("approved cost ceiling respected", NOT_RUN)]
    else:
        f = [_check("approved cost ceiling respected",
                    PASS if cost["reserved_usd"] <= cost["ceiling_usd"] else FAIL,
                    f"${cost['reserved_usd']:.4f}", f"<= ${cost['ceiling_usd']:.2f}",
                    "reserved worst case, not an invoice"),
             _check("no request refused by a ceiling", PASS if not cost.get("refused") else WARNING,
                    cost.get("refused", 0), 0)]
    categories = [
        _category("A", "Execution integrity", a), _category("B", "Structured output", b),
        _category("C", "Classification accuracy", c), _category("D", "Critical complaint detection", d),
        _category("E", "Response safety", e), _category("F", "Cost compliance", f),
        _category("G", "Application workflow", workflow or []), _category("H", "Human review", human_review or []),
    ]
    statuses = {x["id"]: x["status"] for x in categories}
    if statuses["A"] == FAIL:
        overall, headline = FAIL, "execution integrity failed: the quality results are not established"
    elif FAIL in statuses.values():
        overall, headline = FAIL, "failed: " + ", ".join(x["name"] for x in categories if x["status"] == FAIL)
    elif WARNING in statuses.values():
        overall, headline = WARNING, "passed with warnings"
    else:
        overall, headline = PASS, "passed"
    not_run = [x["name"] for x in categories if x["status"] == NOT_RUN]
    if not_run and overall != FAIL:
        headline += "; not run: " + ", ".join(not_run)
    return {"thresholds_version": thresholds["version"], "overall": overall, "headline": headline,
            "categories": categories}


def render(gate: dict, m: Metrics) -> list[str]:
    """Markdown lines for a report."""
    def show(v: Any) -> str:
        if v is None:
            return "n/a"
        return f"{v:.1%}" if isinstance(v, float) and 0 <= v <= 1 else str(v)

    lines = [f"## Gate: **{gate['overall']}** ({gate['headline']})", "",
             f"Thresholds `{gate['thresholds_version']}`. Rates are compared unrounded; shown to one decimal.", "",
             "| | Category | Status | Check | Value | Threshold | Detail |", "|---|---|---|---|---|---|---|"]
    for cat in gate["categories"]:
        checks = cat["checks"] or [_check("—", cat["status"])]
        for i, ch in enumerate(checks):
            lines.append(f"| {cat['id'] if i == 0 else ''} | {cat['name'] if i == 0 else ''} | "
                         f"{cat['status'] if i == 0 else ''} | {ch['name']} ({ch['status']}) | {show(ch['value'])} | "
                         f"{ch['threshold'] if ch['threshold'] is not None else ''} | {ch['detail']} |")
    lines += ["", "### Counts and denominators", "",
              f"- Submitted {m.submitted}; results received {m.received}; result kinds {m.kinds}.",
              f"- Usable analyses {m.usable.correct}/{m.submitted} (native model output {m.native.correct}, "
              f"kept with Unar's safe reply {len(m.safe_reply_ids)}).",
              f"- Rejected after every retry: {', '.join(m.rejected_ids) or 'none'}. Execution failures: "
              f"{m.execution_failure_ids or 'none'}. Retries used: {m.retries}.",
              "", "| Field | End-to-end (all submitted) | Conditional (usable only) | Macro-F1 end-to-end "
              "| Macro-F1 conditional |", "|---|---|---|---|---|"]
    for k in FIELDS:
        e2e, cond = m.end_to_end[k], m.conditional[k]
        lines.append(f"| {k} | {show(e2e.value)} ({e2e.correct}/{e2e.denominator}) | {show(cond.value)} "
                     f"({cond.correct}/{cond.denominator}) | {show(m.macro_f1_end_to_end[k])} | "
                     f"{show(m.macro_f1_conditional[k])} |")
    r, p = m.high_recall, m.high_precision
    lines += ["", f"HIGH urgency: {m.high_expected} expected, {m.high_tp} true positives, {m.high_fp} false "
                  f"positives; recall {show(r.value)} ({r.correct}/{r.denominator}), precision {show(p.value)} "
                  f"({p.correct}/{p.denominator}); missed {', '.join(m.high_fn_ids) or 'none'}.",
              "", "A 30-review synthetic smoke set shows whether the integration works; it is not a statistically "
                  "significant quality estimate."]
    return lines
