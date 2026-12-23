"""Evaluation integrity: the challenge set is frozen and independent, and no evaluation text is built into the app."""

import csv
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "tests" / "product" / "eval"
BENCHMARK = EVAL / "unar-multilingual-v1.jsonl"
CHALLENGE = EVAL / "unar-challenge-v1.jsonl"
# Recorded when the set was written, before the classifier changes it measures. Changing the file breaks this test
# on purpose: a new challenge set needs a new file name and a new recorded checksum, never an edited one.
CHALLENGE_SHA256 = "0e43c3e54760724981449c9c3da369c67f0d5e8c32ac013374a1be325f38e544"
LABELS = {
    "expected_language": {"English", "Tamil", "Tanglish"},
    "expected_sentiment": {"positive", "neutral", "negative"},
    "expected_category": {"food_quality", "delivery", "price", "staff", "packaging", "app"},
    "expected_urgency": {"low", "medium", "high"},
}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text).casefold()).strip()


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_challenge_set_is_frozen():
    # Line endings normalised: git may check the file out with CRLF on Windows.
    data = CHALLENGE.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest() == CHALLENGE_SHA256


def test_challenge_set_is_balanced_and_well_formed():
    cases = rows(CHALLENGE)
    assert len(cases) == 60 and len({c["case_id"] for c in cases}) == 60
    for lang in LABELS["expected_language"]:
        assert sum(c["expected_language"] == lang for c in cases) == 20
    for c in cases:
        assert c["split"] == "challenge" and c["required_semantic_facts"]
        for field, allowed in LABELS.items():
            assert c[field] in allowed, (c["case_id"], field)


def test_challenge_set_shares_no_text_with_benchmark_or_samples():
    challenge = {norm(c["review_text"]) for c in rows(CHALLENGE)}
    benchmark = {norm(c["review_text"]) for c in rows(BENCHMARK)}
    samples = set()
    for path in (ROOT / "samples").glob("*.csv"):
        try:
            with path.open(encoding="utf-8-sig", newline="") as fh:
                samples |= {norm(r.get("review_text") or "") for r in csv.DictReader(fh)}
        except UnicodeDecodeError:
            continue  # the deliberately invalid sample
    assert not challenge & benchmark
    assert not challenge & samples


def test_demonstration_csv_is_not_evaluation_data():
    """The buildathon demo upload must not double as evidence: it shares no review with either evaluation set."""
    with (ROOT / "samples" / "unar-buildathon-demo.csv").open(encoding="utf-8-sig", newline="") as fh:
        demo = list(csv.DictReader(fh))
    assert len(demo) == 36 and len({r["review_id"] for r in demo}) == 36
    assert {r["date"][:8] for r in demo} == {"2026-12-"}
    texts = {norm(r["review_text"]) for r in demo}
    assert not texts & {norm(c["review_text"]) for c in rows(BENCHMARK) + rows(CHALLENGE)}


def test_no_evaluation_text_is_built_into_the_classifier():
    """Rules are concepts from the label policy; a review copied into the code would be a hardcoded answer."""
    source = norm(" ".join(p.read_text(encoding="utf-8") for p in (ROOT / "backend" / "app" / "ai").glob("*.py")))
    for case in rows(BENCHMARK) + rows(CHALLENGE):
        text = norm(case["review_text"]).rstrip(".!? ")
        if len(text) >= 25:  # short phrases ("very good") are legitimately shared vocabulary
            assert text not in source, case["case_id"]
