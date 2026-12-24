"""Branded weekly PDF report, rendered on the server with real (selectable, searchable) text.

- Fonts: Noto Sans and Noto Sans Tamil (SIL Open Font License 1.1, see app/assets/fonts/OFL.txt), embedded as
  subsets. Text shaping goes through HarfBuzz (uharfbuzz), which Tamil needs: vowel signs, conjuncts and reordering
  are rendered correctly instead of as separate code points.
- Every number comes from the digest (pandas). Without ready AI insights the report is statistics-only and says so.
- Characters that neither font can draw (for example emoji in a review) are replaced, never dropped silently.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
from fpdf import FPDF

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
INDIGO = (79, 70, 229)
INDIGO_SOFT = (238, 242, 255)
TEXT = (15, 23, 42)
MUTED = (71, 85, 105)
BORDER = (226, 232, 240)
GOOD = (4, 120, 87)
BAD = (190, 18, 60)
NEUTRAL = (100, 116, 139)
SENTIMENT_COLOURS = {"positive": (5, 150, 105), "neutral": (148, 163, 184), "negative": (225, 29, 72)}
DEMO = (109, 40, 217)
CATEGORY = {"food_quality": "Food quality", "delivery": "Delivery", "price": "Price", "staff": "Staff",
            "packaging": "Packaging", "app": "App"}
REPLACEMENT = "?"


@lru_cache(maxsize=1)
def _supported() -> frozenset[int]:
    points: set[int] = set()
    for name in ("NotoSans-Regular.ttf", "NotoSansTamil-Regular.ttf"):
        points |= set(TTFont(FONTS / name, lazy=True).getBestCmap().keys())
    return frozenset(points)


def safe(text: object) -> str:
    """Keep what the embedded fonts can draw; zero-width joiners stay (HarfBuzz uses them)."""
    supported = _supported()
    out = []
    for ch in "" if text is None else str(text):
        if ch in "\n\t" or ord(ch) in supported or ch in "\u200c\u200d":
            out.append(ch)
        elif ch.isspace():
            out.append(" ")
        elif ord(ch) >= 0xFE00 and ord(ch) <= 0xFE0F:  # variation selectors: invisible, drop
            continue
        else:
            out.append(REPLACEMENT)
    return "".join(out)


def _fmt_pct(v: float | None) -> str:
    return "–" if v is None else f"{v:.1f}%"


def _fmt_change(metric: dict[str, Any], short: bool = False) -> str:
    a = metric["assessment"]
    if a == "no_previous_data":
        return "No previous data"
    if a == "no_current_data":
        return "No data this week"
    if a == "new":
        return "New this week"
    change = metric["change"]
    if change is None:
        return "–"
    sign = "+" if change > 0 else "−" if change < 0 else "±"
    mag = abs(change)
    suffix = "" if short else " vs previous week"
    if metric["unit"] == "pp":
        return f"{sign}{mag:.1f} pp{suffix}"
    if metric["unit"] == "stars":
        return f"{sign}{mag:.2f} stars{suffix}"
    rel = metric.get("relative_change_pct")
    tail = f" ({sign}{abs(rel):.1f}%)" if rel is not None else ""
    return f"{sign}{int(mag)}{tail}{suffix}"


class ReportPDF(FPDF):
    def __init__(self, digest: dict[str, Any]) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.digest = digest
        self.set_margins(16, 22, 16)
        self.set_auto_page_break(True, margin=20)
        for style, suffix in (("", "Regular"), ("B", "Bold")):
            self.add_font("NotoSans", style, str(FONTS / f"NotoSans-{suffix}.ttf"))
            self.add_font("NotoTamil", style, str(FONTS / f"NotoSansTamil-{suffix}.ttf"))
        self.set_fallback_fonts(["NotoTamil"], exact_match=False)
        self.set_text_shaping(True)
        self.set_title(safe(f"Unar weekly feedback report, {digest['label']}"))
        self.set_author("Unar")
        self.set_creator("Unar")
        self.set_subject("Weekly customer feedback report")
        self.set_lang("en-IN")

    # ---- page furniture --------------------------------------------------------------------------------------
    def header(self) -> None:
        self.set_fill_color(*INDIGO)
        self.rect(0, 0, self.w, 4, style="F")
        self.set_xy(16, 9)
        self.set_font("NotoSans", "B", 10)
        self.set_text_color(*INDIGO)
        self.cell(40, 5, "Unar · உணர்")
        self.set_font("NotoSans", "", 8.5)
        self.set_text_color(*MUTED)
        self.set_xy(self.w - 16 - 120, 9)
        self.cell(120, 5, safe(f"Weekly feedback report · {self.digest['label']}"), align="R")
        self.set_draw_color(*BORDER)
        self.line(16, 16, self.w - 16, 16)
        self.set_y(22)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("NotoSans", "", 7.5)
        self.set_text_color(*MUTED)
        mode = "Demo data · deterministic fixture, not live AI" if self.digest["is_demo"] else "Live analysis"
        when = self.digest["generated_at"].strftime("%d %b %Y, %H:%M IST")
        self.cell(0, 4, safe(f"Generated {when} · {mode} · numbers computed from stored reviews"), align="L")
        self.set_x(16)
        self.cell(0, 4, f"Page {self.page_no()} of {{nb}}", align="R")

    # ---- building blocks -------------------------------------------------------------------------------------
    def h2(self, text: str) -> None:
        if self.get_y() > self.h - 50:
            self.add_page()
        self.ln(3)
        self.set_font("NotoSans", "B", 12)
        self.set_text_color(*TEXT)
        self.cell(0, 7, safe(text), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*INDIGO)
        self.set_line_width(0.6)
        self.line(16, self.get_y(), 30, self.get_y())
        self.set_line_width(0.2)
        self.ln(2.5)

    def para(self, text: str, size: float = 9.5, colour: tuple[int, int, int] = TEXT, bold: bool = False) -> None:
        self.set_font("NotoSans", "B" if bold else "", size)
        self.set_text_color(*colour)
        self.multi_cell(0, size * 0.52, safe(text), new_x="LMARGIN", new_y="NEXT")

    def arrow(self, x: float, y: float, direction: str, colour: tuple[int, int, int]) -> None:
        self.set_fill_color(*colour)
        if direction == "up":
            self.polygon([(x, y + 3), (x + 3.4, y + 3), (x + 1.7, y)], style="F")
        elif direction == "down":
            self.polygon([(x, y), (x + 3.4, y), (x + 1.7, y + 3)], style="F")
        else:
            self.rect(x, y + 1.1, 3.4, 0.9, style="F")

    def tile(self, x: float, y: float, w: float, label: str, value: str, metric: dict[str, Any] | None) -> None:
        self.set_fill_color(255, 255, 255)
        self.set_draw_color(*BORDER)
        self.rect(x, y, w, 24, style="DF", round_corners=True, corner_radius=2)
        self.set_xy(x + 3, y + 2.5)
        self.set_font("NotoSans", "", 7.5)
        self.set_text_color(*MUTED)
        self.cell(w - 6, 4, safe(label))
        self.set_xy(x + 3, y + 7.5)
        self.set_font("NotoSans", "B", 15)
        self.set_text_color(*TEXT)
        self.cell(w - 6, 8, safe(value))
        if metric is not None:
            a = metric["assessment"]
            colour = GOOD if a == "improved" else BAD if a == "deteriorated" else NEUTRAL
            direction = metric["direction"] if metric["direction"] in ("up", "down") else "flat"
            if a in ("no_previous_data", "no_current_data"):
                direction = "none"
            if direction != "none":
                self.arrow(x + 3, y + 17.6, direction, colour)
            self.set_xy(x + (8 if direction != "none" else 3), y + 16.5)
            self.set_font("NotoSans", "", 6.8)
            self.set_text_color(*colour)
            self.cell(w - 10, 5, safe(_fmt_change(metric, short=True)))

    def grid(self, headers: list[str], rows: list[list[str]], widths: list[float],
              aligns: list[str] | None = None) -> None:
        aligns = aligns or ["L"] + ["R"] * (len(headers) - 1)
        self.set_font("NotoSans", "B", 8)
        self.set_fill_color(*INDIGO_SOFT)
        self.set_text_color(*TEXT)
        for h, w, a in zip(headers, widths, aligns, strict=True):
            self.cell(w, 6.5, safe(h), border=0, align=a, fill=True)
        self.ln()
        self.set_font("NotoSans", "", 8.5)
        self.set_draw_color(*BORDER)
        for row in rows:
            if self.get_y() > self.h - 28:
                self.add_page()
            for value, w, a in zip(row, widths, aligns, strict=True):
                self.cell(w, 6, safe(value), border="B", align=a)
            self.ln()


def render_pdf(digest: dict[str, Any]) -> bytes:
    cmp = digest["comparison"]
    metrics = {m["id"]: m for m in cmp["metrics"]}
    cur, prev = cmp["current"], cmp["previous"]
    pdf = ReportPDF(digest)
    pdf.add_page()

    # Title block
    pdf.set_font("NotoSans", "B", 20)
    pdf.set_text_color(*TEXT)
    pdf.cell(0, 10, "Weekly feedback report", new_x="LMARGIN", new_y="NEXT")
    pdf.para(f"{digest['label']} (Monday–Sunday, India time) · compared with {prev['label']}", 9.5, MUTED)
    scope = cmp["scope"]
    scope_text = ("One analysis" if scope["kind"] == "analysis"
                  else f"All uploads in this workspace ({scope['analyses']})")
    if scope["duplicates_removed"]:
        scope_text += f" · {scope['duplicates_removed']} duplicate reviews counted once"
    pdf.para(scope_text, 8.5, MUTED)
    if digest["is_demo"]:
        pdf.ln(1)
        pdf.set_font("NotoSans", "B", 8)
        pdf.set_text_color(*DEMO)
        pdf.set_fill_color(245, 243, 255)
        pdf.cell(0, 6, "  DEMO DATA · classified by the deterministic fixture, not by live AI", fill=True,
                 new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # KPI tiles
    gap, w = 3.0, (pdf.w - 32 - 4 * 3.0) / 5
    y = pdf.get_y()
    tiles = [("Reviews", f"{cur['uploaded']}", metrics["reviews"]),
             ("Positive", _fmt_pct(metrics["positive_rate"]["current"]), metrics["positive_rate"]),
             ("Negative", _fmt_pct(metrics["negative_rate"]["current"]), metrics["negative_rate"]),
             ("Average rating", "–" if metrics["mean_rating"]["current"] is None
              else f"{metrics['mean_rating']['current']:.2f} / 5", metrics["mean_rating"]),
             ("HIGH urgency", f"{int(metrics['high_count']['current'] or 0)}", metrics["high_count"])]
    for i, (label, value, metric) in enumerate(tiles):
        pdf.tile(16 + i * (w + gap), y, w, label, value, metric)
    pdf.set_y(y + 28)
    pdf.para(f"Arrows compare with the previous week. Percentages use {cur['analysed']} analysed reviews this week "
             f"and {prev['analysed']} the week before; changes in shares are percentage points (pp). Green is better, "
             "red is worse, grey is neither.", 7.5, MUTED)
    if cur["failed"] or cur["pending"]:
        pdf.para(f"{cur['failed']} reviews need review and {cur['pending']} are still pending; they are excluded "
                 "from AI-derived figures.", 7.5, BAD)

    # Sentiment bar
    pdf.h2("Sentiment this week")
    total = sum(r["current_count"] for r in cmp["sentiment"])
    x, y, width = 16.0, pdf.get_y(), pdf.w - 32
    if total:
        for row in cmp["sentiment"]:
            seg = width * row["current_count"] / total
            if seg > 0:
                pdf.set_fill_color(*SENTIMENT_COLOURS.get(row["key"], NEUTRAL))
                pdf.rect(x, y, seg, 6, style="F")
                x += seg
        pdf.set_y(y + 8)
        pdf.para("   ".join(f"{r['key'].title()} {r['current_count']} ({_fmt_pct(r['current_pct'])})"
                           for r in cmp["sentiment"]), 8.5, MUTED)
    else:
        pdf.para("No analysed reviews this week.", 9, MUTED)

    # What changed
    pdf.h2("What changed since the previous week")
    verdict = cmp["category_verdict"]
    if verdict["most_improved"] or verdict["most_deteriorated"]:
        parts = []
        if verdict["most_improved"]:
            parts.append(f"Most improved: {CATEGORY[verdict['most_improved']]}")
        if verdict["most_deteriorated"]:
            parts.append(f"Most deteriorated: {CATEGORY[verdict['most_deteriorated']]}")
        pdf.para(" · ".join(parts), 9.5, TEXT, bold=True)
    elif verdict["reason"] == "insufficient_data":
        pdf.para(f"Not enough data to name a most improved or deteriorated category (each week needs at least "
                 f"{verdict['min_sample']} analysed reviews).", 8.5, MUTED)
    rows = [[CATEGORY.get(r["key"], r["key"]), f"{r['previous_count']}", _fmt_pct(r["previous_pct"]),
             f"{r['current_count']}", _fmt_pct(r["current_pct"]),
             "–" if r["change_pp"] is None else f"{r['change_pp']:+.1f} pp"] for r in cmp["categories"]]
    pdf.para("Complaint share: negative reviews about each topic as a share of all analysed reviews.", 7.5, MUTED)
    pdf.ln(1)
    pdf.grid(["Topic", "Prev. count", "Prev. share", "This week", "Share", "Change"], rows,
              [46, 26, 26, 26, 26, 28])

    # Insights
    pdf.h2("Insights")
    ins = digest["insights"]
    if ins is None:
        pdf.para("Statistics-only report: AI insights for this week are not available "
                 f"({digest['insights_status'].replace('_', ' ')}). Every number in this report is exact.", 9, MUTED)
    else:
        for title, key in (("Top complaints", "complaints"), ("Top praise", "praises")):
            if ins[key]:
                pdf.para(title, 9.5, TEXT, bold=True)
                for t in ins[key]:
                    pdf.para(f"•  {t['title']} — {t['count']} reviews ({_fmt_pct(t['share_pct'])}). {t['explanation']}",
                             8.8)
                pdf.ln(1)
        cov = ins.get("coverage") or {}
        if cov.get("critical"):
            pdf.para("Additional critical complaints requiring attention", 9.5, TEXT, bold=True)
            pdf.para("HIGH-urgency reviews still open that no complaint theme above cites. Counted from stored "
                     "reviews.", 7.5, MUTED)
            for g in cov["critical"]:
                ids = ", ".join(g["open_review_ids"]) + (" …" if g["open"] > len(g["open_review_ids"]) else "")
                resolved = f", {g['resolved']} resolved" if g["resolved"] else ""
                pdf.para(f"•  {CATEGORY.get(g['category'], g['category'])}: {g['open']} open{resolved} ({ids})", 8.8)
            pdf.ln(1)
        if cov.get("other"):
            pdf.para("Other open complaints not in the themes: " + ", ".join(
                f"{CATEGORY.get(g['category'], g['category'])} {g['open']}" for g in cov["other"]) + ".", 8.5, MUTED)
            pdf.ln(1)
        if ins["actions"]:
            pdf.para("Action items", 9.5, TEXT, bold=True)
            for i, a in enumerate(ins["actions"], start=1):
                pdf.para(f"{i}.  {a['action']} {a['rationale']}", 8.8)
        if ins.get("mode") == "demo":
            pdf.para("Insights written by the deterministic demo fixture.", 7.5, DEMO)

    # Urgent
    pdf.h2(f"Urgent reviews still open ({int(metrics['high_open']['current'] or 0)})")
    if not digest["urgent"]:
        pdf.para("No open HIGH-urgency reviews this week.", 9, MUTED)
    for u in digest["urgent"]:
        if pdf.get_y() > pdf.h - 40:
            pdf.add_page()
        pdf.para(f"{u['review_id']} · {u['platform']} · rated {u['rating']}/5 · {u['date']:%d %b} · "
                 f"{CATEGORY.get(u['category'] or '', u['category'] or '')} · {u['language']}", 8, MUTED)
        pdf.para(u["excerpt"], 9)
        if u["summary"]:
            pdf.para(f"Summary: {u['summary']}", 8, MUTED)
        pdf.ln(1.5)

    # Aspects
    asp = digest["aspects"]
    pdf.h2("Aspects mentioned")
    if not asp["covered"]:
        pdf.para("No reviews with aspect analysis this week.", 9, MUTED)
    else:
        pdf.para(f"Across {asp['covered']} analysed reviews with aspect analysis; {asp['multi_aspect_reviews']} "
                 "mention more than one topic.", 7.5, MUTED)
        pdf.ln(1)
        pdf.grid(["Topic", "Mentions", "Positive", "Neutral", "Negative", "Negative share"],
                  [[CATEGORY[r["category"]], str(r["mentions"]), str(r["positive"]), str(r["neutral"]),
                    str(r["negative"]), _fmt_pct(r["negative_pct"])] for r in asp["categories"]],
                  [46, 26, 26, 26, 26, 28])

    # Platforms and languages
    pdf.h2("Platforms and languages")
    pdf.grid(["Platform", "Prev.", "This week", "Share"],
              [[r["key"], str(r["previous_count"]), str(r["current_count"]), _fmt_pct(r["current_pct"])]
               for r in cmp["platform"]], [70, 34, 34, 40])
    pdf.ln(3)
    pdf.grid(["Language", "Prev.", "This week", "Share"],
              [[r["key"], str(r["previous_count"]), str(r["current_count"]), _fmt_pct(r["current_pct"])]
               for r in cmp["language"]], [70, 34, 34, 40])
    return bytes(pdf.output())
