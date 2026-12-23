"""Week-over-week comparison: every number computed by pandas from the deduplicated feedback pool.

Conventions
- Weeks run Monday to Sunday in India time (Asia/Kolkata); review dates are calendar dates in that zone.
- Rates (shares of analysed or uploaded reviews) change in percentage points (pp). Counts and the mean rating change
  in absolute units and, when the previous value is not zero, by a relative percentage.
- A zero or missing denominator never produces Infinity or NaN: the change is null and `assessment` says why
  (`new`, `no_previous_data`, `no_current_data`).
- Small weeks are flagged (`low_sample`) and the most improved / deteriorated category is not named when either
  week has fewer analysed reviews than MIN_SAMPLE.
"""

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy.orm import Session

from app.ai.schemas import CATEGORIES, LANGUAGES, SENTIMENTS, URGENCIES
from app.errors import ApiError
from app.models import utcnow
from app.services.metrics import between, week_start_for
from app.services.pool import DEDUPE_POLICY, Pool, load_aspects, load_pool

TIMEZONE = "Asia/Kolkata"
TZ = ZoneInfo(TIMEZONE)
MIN_SAMPLE = 10
EPS_PP = 0.05  # changes smaller than this (in pp) are "unchanged" (they round to 0.0)
EPS_STARS = 0.005
CompareMode = Literal["latest", "this_week", "custom"]

# (id, label, kind, polarity). kind: count | rate | mean. polarity: higher_better | lower_better | neutral.
METRICS: list[tuple[str, str, str, str]] = [
    ("reviews", "Reviews uploaded", "count", "neutral"),
    ("analysed", "Reviews analysed", "count", "neutral"),
    ("mean_rating", "Average star rating", "mean", "higher_better"),
    ("positive_rate", "Positive reviews", "rate", "higher_better"),
    ("neutral_rate", "Neutral reviews", "rate", "neutral"),
    ("negative_rate", "Negative reviews", "rate", "lower_better"),
    ("high_count", "HIGH urgency reviews", "count", "lower_better"),
    ("high_rate", "HIGH urgency share", "rate", "lower_better"),
    ("high_open", "HIGH urgency still open", "count", "lower_better"),
    ("resolved_count", "Reviews resolved", "count", "higher_better"),
    ("resolved_rate", "Resolved share", "rate", "higher_better"),
]


def today_in_india(now: datetime | None = None) -> date:
    return (now or utcnow()).astimezone(TZ).date()


def _validate_monday(value: date, name: str) -> None:
    if value.weekday() != 0:
        raise ApiError(422, "validation_error", "Weeks start on a Monday (Monday–Sunday, India time).",
                       [{"row": None, "field": name, "code": "not_monday", "message": str(value)}])


def resolve_weeks(mode: CompareMode, frame: pd.DataFrame, week: date | None, against: date | None,
                  now: datetime | None = None) -> tuple[date, date]:
    """(current week start, comparison week start)."""
    if mode == "custom":
        if week is None or against is None:
            raise ApiError(422, "validation_error", "Choose both weeks to compare.",
                           [{"row": None, "field": "week" if week is None else "against", "code": "required",
                             "message": "required for mode=custom"}])
        _validate_monday(week, "week")
        _validate_monday(against, "against")
        if week == against:
            raise ApiError(422, "validation_error", "Choose two different weeks.",
                           [{"row": None, "field": "against", "code": "same_week", "message": str(against)}])
        return week, against
    if mode == "this_week":
        current = week_start_for(today_in_india(now))
    else:  # latest available week with reviews, against the calendar week before it
        dates = frame["review_date"].dropna()
        current = week_start_for(max(dates)) if len(dates) else week_start_for(today_in_india(now))
    return current, current - timedelta(days=7)


def _pct(n: int, d: int) -> float | None:
    return n * 100.0 / d if d else None


def _r1(x: float | None) -> float | None:
    return None if x is None else round(x, 1)


@dataclass
class WeekStats:
    start: date
    frame: pd.DataFrame
    analysed: pd.DataFrame

    @property
    def end(self) -> date:
        return self.start + timedelta(days=6)

    @property
    def uploaded(self) -> int:
        return len(self.frame)

    @property
    def n_done(self) -> int:
        return len(self.analysed)


def _week(pool: Pool, start: date) -> WeekStats:
    df = between(pool.frame, start, start + timedelta(days=6))
    return WeekStats(start, df, df[df["state"] == "done"])


def _values(w: WeekStats) -> dict[str, tuple[float | None, int | None, int]]:
    """metric id -> (value, numerator for rates, denominator)."""
    a = w.analysed
    n = w.n_done
    sent = a["sentiment"].value_counts()
    high = a[a["urgency"] == "high"]
    resolved = int((a["resolution"] == "resolved").sum())
    return {
        "reviews": (float(w.uploaded), None, w.uploaded),
        "analysed": (float(n), None, w.uploaded),
        "mean_rating": (float(w.frame["rating"].mean()) if w.uploaded else None, None, w.uploaded),
        "positive_rate": (_pct(int(sent.get("positive", 0)), n), int(sent.get("positive", 0)), n),
        "neutral_rate": (_pct(int(sent.get("neutral", 0)), n), int(sent.get("neutral", 0)), n),
        "negative_rate": (_pct(int(sent.get("negative", 0)), n), int(sent.get("negative", 0)), n),
        "high_count": (float(len(high)), None, n),
        "high_rate": (_pct(len(high), n), len(high), n),
        "high_open": (float(int((high["resolution"] == "open").sum())), None, n),
        "resolved_count": (float(resolved), None, n),
        "resolved_rate": (_pct(resolved, n), resolved, n),
    }


def _assess(kind: str, polarity: str, cur: float | None, prev: float | None, cur_den: int, prev_den: int,
            cur_week_empty: bool, prev_week_empty: bool) -> dict[str, Any]:
    out: dict[str, Any] = {"change": None, "relative_change_pct": None, "direction": "none"}
    if prev_week_empty:
        return {**out, "assessment": "no_previous_data"}
    if cur_week_empty:
        return {**out, "assessment": "no_current_data"}
    if cur is None or prev is None:  # a rate or mean whose denominator is zero in one week
        return {**out, "assessment": "no_previous_data" if prev is None else "no_current_data"}
    change = cur - prev
    eps = EPS_PP if kind == "rate" else EPS_STARS if kind == "mean" else 0.5
    if kind == "count":
        out["change"] = round(change)
        out["relative_change_pct"] = _r1(change * 100.0 / prev) if prev else None
        if prev == 0 and cur > 0:
            return {**out, "direction": "up", "assessment": "new"}
    else:
        out["change"] = round(change, 2 if kind == "mean" else 1)
        if kind == "mean" and prev:
            out["relative_change_pct"] = _r1(change * 100.0 / prev)
    if abs(change) < eps:
        return {**out, "direction": "flat", "assessment": "unchanged"}
    direction = "up" if change > 0 else "down"
    if polarity == "neutral":
        assessment = "changed"
    else:
        better = (direction == "up") == (polarity == "higher_better")
        assessment = "improved" if better else "deteriorated"
    return {**out, "direction": direction, "assessment": assessment}


def _metric_rows(cur: WeekStats, prev: WeekStats) -> list[dict[str, Any]]:
    cv, pv = _values(cur), _values(prev)
    rows = []
    for mid, label, kind, polarity in METRICS:
        c, c_num, c_den = cv[mid]
        p, p_num, p_den = pv[mid]
        rows.append({
            "id": mid, "label": label, "kind": kind, "polarity": polarity,
            "unit": {"count": "reviews", "rate": "pp", "mean": "stars"}[kind],
            "current": None if c is None else (round(c, 2) if kind == "mean" else _r1(c) if kind == "rate" else c),
            "previous": None if p is None else (round(p, 2) if kind == "mean" else _r1(p) if kind == "rate" else p),
            "current_count": c_num, "previous_count": p_num,
            "current_denominator": c_den, "previous_denominator": p_den,
            "low_sample": kind != "count" and (0 < c_den < MIN_SAMPLE or 0 < p_den < MIN_SAMPLE),
            **_assess(kind, polarity, c, p, c_den, p_den, cur.uploaded == 0, prev.uploaded == 0),
        })
    return rows


def _distribution(cur: pd.Series, prev: pd.Series, keys: tuple[str, ...] | None, cur_den: int,
                  prev_den: int) -> list[dict[str, Any]]:
    cc, pc = cur.value_counts(), prev.value_counts()
    ordered = list(keys) if keys else sorted(set(cc.index.tolist()) | set(pc.index.tolist()))
    if keys:
        ordered += sorted((set(cc.index.tolist()) | set(pc.index.tolist())) - set(keys))
    out = []
    for k in ordered:
        c, p = int(cc.get(k, 0)), int(pc.get(k, 0))
        c_pct, p_pct = _pct(c, cur_den), _pct(p, prev_den)
        out.append({"key": str(k), "current_count": c, "previous_count": p, "current_pct": _r1(c_pct),
                    "previous_pct": _r1(p_pct), "change_count": c - p,
                    "change_pp": _r1(c_pct - p_pct) if c_pct is not None and p_pct is not None else None})
    return out


def _category_movement(cur: WeekStats, prev: WeekStats) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Complaint share per category: negative reviews with that primary category / analysed reviews, in pp."""
    rows = _distribution(cur.analysed.loc[cur.analysed["sentiment"] == "negative", "category"],
                         prev.analysed.loc[prev.analysed["sentiment"] == "negative", "category"],
                         CATEGORIES, cur.n_done, prev.n_done)
    verdict: dict[str, Any] = {"most_improved": None, "most_deteriorated": None, "reason": None,
                               "basis": "complaint_share", "min_sample": MIN_SAMPLE}
    if cur.n_done < MIN_SAMPLE or prev.n_done < MIN_SAMPLE:
        verdict["reason"] = "insufficient_data"
        return rows, verdict
    movers = [r for r in rows if r["change_pp"] is not None and abs(r["change_pp"]) >= EPS_PP]
    order = {c: i for i, c in enumerate(CATEGORIES)}
    improved = sorted((r for r in movers if r["change_pp"] < 0),
                      key=lambda r: (r["change_pp"], r["change_count"], order.get(r["key"], 99)))
    worse = sorted((r for r in movers if r["change_pp"] > 0),
                   key=lambda r: (-r["change_pp"], -r["change_count"], order.get(r["key"], 99)))
    verdict["most_improved"] = improved[0]["key"] if improved else None
    verdict["most_deteriorated"] = worse[0]["key"] if worse else None
    if not improved and not worse:
        verdict["reason"] = "no_change"
    return rows, verdict


def _aspect_rows(db: Session, workspace_id: str, cur: WeekStats, prev: WeekStats) -> dict[str, Any]:
    """Negative aspect mentions per category / reviews whose aspects were analysed (aspect_version set)."""
    def part(w: WeekStats) -> tuple[pd.Series, int]:
        covered = w.analysed[w.analysed["aspect_version"].notna()]
        aspects = load_aspects(db, workspace_id, covered)
        neg = aspects[aspects["sentiment"] == "negative"]
        return neg["category"], len(covered)

    c_neg, c_cov = part(cur)
    p_neg, p_cov = part(prev)
    return {"current_covered": c_cov, "previous_covered": p_cov,
            "negative_mentions": _distribution(c_neg, p_neg, CATEGORIES, c_cov, p_cov)}


def _week_meta(w: WeekStats) -> dict[str, Any]:
    f = w.frame
    return {"week_start": w.start, "week_end": w.end, "label": f"{w.start:%d %b %Y} – {w.end:%d %b %Y}",
            "uploaded": w.uploaded, "analysed": w.n_done, "failed": int((f["state"] == "failed").sum()),
            "pending": int(f["state"].isin(["pending", "processing"]).sum()),
            "modes": sorted(set(f["mode"].dropna().tolist()))}


def fingerprint(payload: dict[str, Any]) -> str:
    """Identity of a comparison's numbers (for caching its AI wording)."""
    core = {"current": str(payload["current"]["week_start"]), "previous": str(payload["previous"]["week_start"]),
            "scope": payload["scope"], "metrics": payload["metrics"], "categories": payload["categories"]}
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()


def build_comparison(db: Session, workspace_id: str, *, mode: CompareMode = "latest", week: date | None = None,
                     against: date | None = None, analysis_id: str | None = None,
                     now: datetime | None = None, only: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """`only` narrows both weeks to the same reviews, e.g. {"platform": ["Swiggy"]}: a filtered comparison
    compares like with like (Ask Unar keeps the filters a question names)."""
    pool = load_pool(db, workspace_id, analysis_id)
    for column, values in (only or {}).items():
        if values:
            pool = replace(pool, frame=pool.frame[pool.frame[column].isin(values)])
    current, previous = resolve_weeks(mode, pool.frame, week, against, now)
    cur, prev = _week(pool, current), _week(pool, previous)
    categories, verdict = _category_movement(cur, prev)
    warnings = []
    if cur.uploaded == 0:
        warnings.append("no_current_data")
    if prev.uploaded == 0:
        warnings.append("no_previous_data")
    if any(_week_meta(w)["pending"] or _week_meta(w)["failed"] for w in (cur, prev)):
        warnings.append("incomplete_analysis")
    if len(set(cur.frame["mode"].dropna()) | set(prev.frame["mode"].dropna())) > 1:
        warnings.append("mixed_modes")
    if (0 < cur.n_done < MIN_SAMPLE) or (0 < prev.n_done < MIN_SAMPLE):
        warnings.append("low_sample")
    payload: dict[str, Any] = {
        "mode": mode, "timezone": TIMEZONE,
        "scope": {"kind": "analysis" if analysis_id else "workspace", "analysis_id": analysis_id,
                  "analyses": len(pool.analysis_ids), "dedupe_policy": DEDUPE_POLICY,
                  "duplicates_removed": pool.duplicates_removed},
        "current": _week_meta(cur), "previous": _week_meta(prev),
        "metrics": _metric_rows(cur, prev),
        "sentiment": _distribution(cur.analysed["sentiment"], prev.analysed["sentiment"], SENTIMENTS,
                                   cur.n_done, prev.n_done),
        "category": _distribution(cur.analysed["category"], prev.analysed["category"], CATEGORIES,
                                  cur.n_done, prev.n_done),
        "urgency": _distribution(cur.analysed["urgency"], prev.analysed["urgency"], URGENCIES,
                                 cur.n_done, prev.n_done),
        "language": _distribution(cur.analysed["language"], prev.analysed["language"], LANGUAGES,
                                  cur.n_done, prev.n_done),
        "platform": _distribution(cur.frame["platform"], prev.frame["platform"], None, cur.uploaded, prev.uploaded),
        "categories": categories, "category_verdict": verdict,
        "aspects": _aspect_rows(db, workspace_id, cur, prev),
        "warnings": warnings,
    }
    payload["fingerprint"] = fingerprint(payload)
    return payload


def available_weeks(db: Session, workspace_id: str, analysis_id: str | None = None) -> list[dict[str, Any]]:
    frame = load_pool(db, workspace_id, analysis_id).frame
    if frame.empty:
        return []
    starts = frame["review_date"].map(week_start_for)
    out = []
    for start in sorted(starts.unique(), reverse=True):
        part = frame[starts == start]
        out.append({"week_start": start, "week_end": start + timedelta(days=6), "reviews": len(part),
                    "analysed": int((part["state"] == "done").sum())})
    return out
