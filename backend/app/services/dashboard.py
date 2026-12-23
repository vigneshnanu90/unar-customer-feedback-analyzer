"""A4 dashboard: totals, distributions, daily trend and urgent counts, all computed by pandas."""

from datetime import date

from sqlalchemy.orm import Session

from app.models import Analysis
from app.schemas import DashboardOut
from app.services.metrics import between, daily, load_frame, pct, summarize


def build_dashboard(db: Session, analysis: Analysis, date_from: date | None, date_to: date | None) -> DashboardOut:
    df = between(load_frame(db, analysis), date_from, date_to)
    s = summarize(df)
    negative = next(b["count"] for b in s["sentiment"] if b["key"] == "negative")
    return DashboardOut.model_validate({
        "analysis_id": analysis.id,
        "mode": analysis.mode,
        "status": analysis.status,
        "date_from": date_from,
        "date_to": date_to,
        "totals": {k: s[k] for k in ("uploaded", "analysed", "failed", "pending")},
        "mean_rating": {"value": s["mean_rating"], "denominator": s["uploaded"],
                        "label": f"Mean star rating of {s['uploaded']} uploaded reviews"},
        "negative_share": {"key": "negative", "count": negative, "pct": pct(negative, s["analysed"])},
        "sentiment": s["sentiment"],
        "category": s["category"],
        "platform": s["platform"],
        "language": s["language"],
        "urgency": s["urgency"],
        "daily": daily(df),
        "urgent": {"high_total": s["high_total"], "high_open": s["high_open"], "high_resolved": s["high_resolved"]},
        "denominators": {
            "sentiment": f"{s['analysed']} analysed reviews",
            "category": f"{s['analysed']} analysed reviews",
            "language": f"{s['analysed']} analysed reviews",
            "urgency": f"{s['analysed']} analysed reviews",
            "platform": f"{s['uploaded']} uploaded reviews",
            "mean_rating": f"{s['uploaded']} uploaded reviews",
            "failed": f"{s['failed']} reviews need review and are excluded from AI-derived charts",
        },
    })
