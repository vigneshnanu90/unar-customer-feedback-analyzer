"""Email bodies. Responsive, table-based HTML with inline styles (what mail clients support) plus a plain-text part.

Only verified data goes in: numbers from the digest (pandas), AI prose only when the weekly insights are ready, and
review excerpts. Everything is HTML-escaped; nothing from a review can add markup, links or headers.
"""

from html import escape
from typing import Any

from app.services.pdf_report import CATEGORY, _fmt_change, _fmt_pct

INDIGO = "#4F46E5"
TEXT = "#0F172A"
MUTED = "#475569"
BORDER = "#E2E8F0"
GOOD = "#047857"
BAD = "#BE123C"
GREY = "#64748B"
FONT = "'Segoe UI', 'Noto Sans', 'Noto Sans Tamil', 'Nirmala UI', Arial, sans-serif"


def _e(value: object) -> str:
    return escape("" if value is None else str(value), quote=True)


def _pp(value: float | None) -> str:
    return "–" if value is None else f"{value:+.1f} pp"


def _arrow(metric: dict[str, Any]) -> tuple[str, str, str]:
    """(symbol, colour, words) for a metric's change. Words make the meaning clear without colour."""
    a = metric["assessment"]
    colour = GOOD if a == "improved" else BAD if a == "deteriorated" else GREY
    symbol = {"up": "▲", "down": "▼", "flat": "●"}.get(metric["direction"], "")
    words = {"improved": "better", "deteriorated": "worse"}.get(a, "")
    return symbol, colour, words


def _shell(title: str, preheader: str, body: str, footer: str) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light"><title>{_e(title)}</title>
<style>@media (max-width: 620px) {{ .stack {{ display:block !important; width:100% !important; }}
.pad {{ padding-left:16px !important; padding-right:16px !important; }} }}</style></head>
<body style="margin:0;padding:0;background:#F8FAFC;">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{_e(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F8FAFC;">
<tr><td align="center" style="padding:24px 8px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0"
 style="width:100%;max-width:600px;background:#FFFFFF;border:1px solid {BORDER};border-radius:12px;">
<tr><td style="height:6px;background:{INDIGO};border-radius:12px 12px 0 0;font-size:0;line-height:0;">&nbsp;</td></tr>
<tr><td class="pad" style="padding:20px 28px 4px;font-family:{FONT};color:{INDIGO};font-weight:700;font-size:15px;">
Unar · உணர்</td></tr>
{body}
<tr><td class="pad" style="padding:18px 28px 24px;font-family:{FONT};color:{MUTED};font-size:12px;line-height:18px;
 border-top:1px solid {BORDER};">{footer}</td></tr>
</table></td></tr></table></body></html>"""


def _section(title: str, inner: str) -> str:
    return (f'<tr><td class="pad" style="padding:18px 28px 0;font-family:{FONT};">'
            f'<div style="font-size:16px;font-weight:700;color:{TEXT};margin:0 0 8px;">{_e(title)}</div>'
            f"{inner}</td></tr>")


def report_email(digest: dict[str, Any], app_url: str) -> tuple[str, str, str]:
    """(subject, plain text, html) for one week's report."""
    cmp = digest["comparison"]
    m = {x["id"]: x for x in cmp["metrics"]}
    cur, prev = cmp["current"], cmp["previous"]
    demo = digest["is_demo"]
    subject = f"Unar weekly report: {digest['week_start']:%d %b} – {digest['week_end']:%d %b %Y}"
    if demo:
        subject = "[Demo] " + subject

    tiles = [("Reviews", str(cur["uploaded"]), m["reviews"]),
             ("Positive", _fmt_pct(m["positive_rate"]["current"]), m["positive_rate"]),
             ("Negative", _fmt_pct(m["negative_rate"]["current"]), m["negative_rate"]),
             ("Average rating", "–" if m["mean_rating"]["current"] is None
              else f"{m['mean_rating']['current']:.2f}/5", m["mean_rating"]),
             ("HIGH urgency", str(int(m["high_count"]["current"] or 0)), m["high_count"])]
    cells = []
    for label, value, metric in tiles:
        symbol, colour, words = _arrow(metric)
        change = _fmt_change(metric, short=True)
        cells.append(
            f'<td class="stack" width="33%" style="padding:6px;vertical-align:top;">'
            f'<div style="border:1px solid {BORDER};border-radius:10px;padding:10px 12px;">'
            f'<div style="font-size:12px;color:{MUTED};">{_e(label)}</div>'
            f'<div style="font-size:22px;font-weight:700;color:{TEXT};line-height:30px;">{_e(value)}</div>'
            f'<div style="font-size:12px;color:{colour};">{_e(symbol)} {_e(change)}'
            f'{(" · " + _e(words)) if words else ""}</div></div></td>')
    rows_html = "".join(f"<tr>{''.join(cells[i:i + 3])}</tr>" for i in range(0, len(cells), 3))
    intro = (f'<tr><td class="pad" style="padding:6px 28px 0;font-family:{FONT};color:{TEXT};">'
             f'<div style="font-size:22px;font-weight:700;">Weekly feedback report</div>'
             f'<div style="font-size:13px;color:{MUTED};margin-top:4px;">{_e(digest["label"])} (India time), '
             f'compared with {_e(prev["label"])}</div>'
             + ('<div style="margin-top:10px;font-size:12px;color:#6D28D9;background:#F5F3FF;padding:6px 10px;'
                'border-radius:6px;">Demo data, classified by the deterministic fixture, not live AI.</div>'
                if demo else "")
             + "</td></tr>"
             f'<tr><td class="pad" style="padding:8px 22px 0;font-family:{FONT};">'
             f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows_html}</table>'
             f'<div style="font-size:11px;color:{MUTED};padding:4px 6px;">Arrows compare with the previous week; '
             f"shares change in percentage points (pp). {cur['analysed']} analysed reviews this week.</div></td></tr>")

    verdict = cmp["category_verdict"]
    moved = []
    if verdict["most_improved"]:
        moved.append(f'<span style="color:{GOOD};">▼ Most improved: {_e(CATEGORY[verdict["most_improved"]])}</span>')
    if verdict["most_deteriorated"]:
        moved.append(f'<span style="color:{BAD};">▲ Most deteriorated: '
                     f'{_e(CATEGORY[verdict["most_deteriorated"]])}</span>')
    cat_rows = "".join(
        f'<tr><td style="padding:6px 0;border-bottom:1px solid {BORDER};">{_e(CATEGORY.get(r["key"], r["key"]))}</td>'
        f'<td align="right" style="padding:6px 0;border-bottom:1px solid {BORDER};">{_e(_fmt_pct(r["previous_pct"]))}'
        f'</td><td align="right" style="padding:6px 0;border-bottom:1px solid {BORDER};">'
        f'{_e(_fmt_pct(r["current_pct"]))}</td><td align="right" style="padding:6px 0;border-bottom:1px solid '
        f'{BORDER};">{_e(_pp(r["change_pp"]))}</td></tr>'
        for r in cmp["categories"] if r["current_count"] or r["previous_count"])
    changed = _section("What changed", (
        f'<div style="font-size:14px;margin-bottom:6px;">{" &nbsp;·&nbsp; ".join(moved)}</div>' if moved else "")
        + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:13px;'
          f'color:{TEXT};"><tr style="color:{MUTED};font-size:12px;"><td>Complaints about</td><td align="right">'
          f'Previous</td><td align="right">This week</td><td align="right">Change</td></tr>{cat_rows}</table>')

    ins = digest["insights"]
    if ins is None:
        insights = _section("Insights", f'<div style="font-size:13px;color:{MUTED};">Statistics only: AI insights '
                                        "for this week are not available. Every number above is exact.</div>")
    else:
        parts = []
        for title, key in (("Top complaints", "complaints"), ("Top praise", "praises")):
            if ins[key]:
                items = "".join(f'<li style="margin:0 0 6px;"><b>{_e(t["title"])}</b> — {t["count"]} reviews. '
                                f'{_e(t["explanation"])}</li>' for t in ins[key])
                parts.append(f'<div style="font-size:13px;font-weight:700;margin:6px 0 4px;">{title}</div>'
                             f'<ul style="margin:0;padding-left:18px;font-size:13px;color:{TEXT};">{items}</ul>')
        cov = ins.get("coverage") or {}
        if cov.get("critical"):
            items = "".join(
                f'<li style="margin:0 0 6px;"><b>{_e(CATEGORY.get(g["category"], g["category"]))}</b> — '
                f'{g["open"]} open: {_e(", ".join(g["open_review_ids"]))}'
                f'{" …" if g["open"] > len(g["open_review_ids"]) else ""}</li>' for g in cov["critical"])
            parts.append(f'<div style="font-size:13px;font-weight:700;margin:6px 0 4px;">Additional critical '
                         f'complaints requiring attention</div><ul style="margin:0;padding-left:18px;font-size:13px;'
                         f'color:{TEXT};">{items}</ul>')
        if ins["actions"]:
            items = "".join(f'<li style="margin:0 0 6px;">{_e(a["action"])}</li>' for a in ins["actions"])
            parts.append(f'<div style="font-size:13px;font-weight:700;margin:6px 0 4px;">Action items</div>'
                         f'<ol style="margin:0;padding-left:18px;font-size:13px;color:{TEXT};">{items}</ol>')
        insights = _section("Insights", "".join(parts))

    urgent_items = "".join(
        f'<div style="border-left:3px solid {BAD};padding:4px 10px;margin:0 0 10px;">'
        f'<div style="font-size:12px;color:{MUTED};">{_e(u["review_id"])} · {_e(u["platform"])} · '
        f'{_e(u["rating"])}/5 · {_e(u["language"])}</div>'
        f'<div style="font-size:14px;color:{TEXT};">{_e(u["excerpt"])}</div></div>' for u in digest["urgent"])
    urgent = _section(f"Urgent reviews still open ({int(m['high_open']['current'] or 0)})",
                      urgent_items or f'<div style="font-size:13px;color:{MUTED};">None this week.</div>')
    link = _e(app_url.rstrip("/") + "/compare")
    cta = (f'<tr><td class="pad" style="padding:20px 28px 4px;font-family:{FONT};">'
           f'<a href="{link}" style="display:inline-block;background:{INDIGO};color:#FFFFFF;text-decoration:none;'
           f'font-size:14px;font-weight:600;padding:10px 18px;border-radius:8px;">Open the comparison in Unar</a>'
           "</td></tr>")
    footer = ("You receive this because this address was verified for weekly reports in an Unar workspace. "
              "To stop, turn off the schedule in Unar's Settings. Numbers are computed from stored reviews; "
              "suggested replies are drafts and are never posted automatically.")
    html = _shell(subject, f"{cur['uploaded']} reviews, negative {_fmt_pct(m['negative_rate']['current'])}",
                  intro + changed + insights + urgent + cta, _e(footer))

    lines = [subject, "", f"{digest['label']} (India time), compared with {prev['label']}"]
    if demo:
        lines.append("Demo data, classified by the deterministic fixture, not live AI.")
    lines.append("")
    for label, value, metric in tiles:
        symbol, _, words = _arrow(metric)
        lines.append(f"- {label}: {value} ({_fmt_change(metric, short=True)}{', ' + words if words else ''})")
    if moved:
        lines += ["", "Most improved: " + (CATEGORY.get(verdict["most_improved"] or "", "–")),
                  "Most deteriorated: " + (CATEGORY.get(verdict["most_deteriorated"] or "", "–"))]
    if ins is None:
        lines += ["", "Statistics only: AI insights for this week are not available."]
    else:
        critical = (ins.get("coverage") or {}).get("critical") or []
        if critical:
            lines += ["", "Additional critical complaints requiring attention:"] + [
                f"- {CATEGORY.get(g['category'], g['category'])}: {g['open']} open "
                f"({', '.join(g['open_review_ids'])}{' …' if g['open'] > len(g['open_review_ids']) else ''})"
                for g in critical]
        lines += ["", "Action items:"] + [f"{i}. {a['action']}" for i, a in enumerate(ins["actions"], start=1)]
    lines += ["", f"Urgent reviews still open: {int(m['high_open']['current'] or 0)}"]
    lines += [f"- {u['review_id']} ({u['platform']}): {u['excerpt']}" for u in digest["urgent"]]
    lines += ["", f"Open Unar: {app_url.rstrip('/')}/compare", "", footer]
    return subject, "\n".join(lines), html


def verification_email(code: str, minutes: int) -> tuple[str, str, str]:
    subject = "Your Unar verification code"
    text = (f"Your Unar verification code is {code}. It expires in {minutes} minutes.\n\n"
            "Someone asked to send weekly Unar feedback reports to this address. If that was not you, ignore this "
            "email: nothing will be sent unless the code is entered.")
    body = _section("Confirm this address", (
        f'<div style="font-size:14px;color:{TEXT};">Enter this code in Unar to receive weekly feedback reports:</div>'
        f'<div style="font-size:30px;letter-spacing:6px;font-weight:700;color:{INDIGO};margin:12px 0;">{_e(code)}'
        f'</div><div style="font-size:13px;color:{MUTED};">It expires in {minutes} minutes. If you did not ask for '
        "this, ignore this email: nothing will be sent unless the code is entered.</div>"))
    return subject, text, _shell(subject, "Your verification code", body, "Unar · உணர்")
