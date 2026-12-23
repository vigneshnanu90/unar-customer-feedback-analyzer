"""The demo scenario datasets: well-formed, reproducible, separate from the evaluation set, and they tell the
intended story (delivery improves, packaging complaints rise) when classified by the demo fixture."""

import csv
import json
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

from tests.helpers import run_all

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "samples"
EVAL = ROOT / "tests" / "product" / "eval" / "unar-multilingual-v1.jsonl"
FILES = {"two_weeks": "unar-scenario-two-weeks.csv", "previous_week": "unar-scenario-previous-week.csv",
         "current_week": "unar-scenario-current-week.csv", "quick": "unar-scenario-quick.csv",
         "multi_aspect": "unar-scenario-multi-aspect.csv", "tamil_tanglish": "unar-scenario-tamil-tanglish.csv",
         "urgent": "unar-scenario-urgent.csv"}


def norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def rows(name: str) -> list[dict[str, str]]:
    with (SAMPLES / FILES[name]).open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.mark.parametrize("name", list(FILES))
def test_files_are_valid_uploads(name):
    data = rows(name)
    assert data and set(data[0]) >= {"review_id", "date", "platform", "rating", "review_text"}
    ids = [(r["platform"].lower(), r["review_id"].lower()) for r in data]
    assert len(ids) == len(set(ids))
    assert all(r["review_id"].startswith("SCN-") for r in data)


def test_scenario_texts_never_overlap_the_evaluation_set():
    held = {norm(json.loads(line)["review_text"]) for line in EVAL.read_text(encoding="utf-8").splitlines() if line}
    scenario = {norm(r["review_text"]) for name in FILES for r in rows(name)}
    assert held and not (held & scenario)


def _content(path: Path) -> bytes:
    # Git stores the CSVs with LF and checks them out with CRLF on Windows (core.autocrlf), while the generator
    # always writes CRLF. Compare the bytes with line endings normalised; any other difference still fails.
    return path.read_bytes().replace(b"\r\n", b"\n")


def test_generator_is_reproducible(tmp_path):
    before = {name: _content(SAMPLES / f) for name, f in FILES.items()}
    subprocess.run([sys.executable, str(SAMPLES / "generate_scenario.py"), "--out", str(tmp_path)], check=True,
                   capture_output=True)
    assert {name: _content(tmp_path / f) for name, f in FILES.items()} == before


def test_two_weeks_tells_the_story(client_a):
    client_a.post("/api/v1/demo", params={"dataset": "two_weeks"})
    run_all()
    cmp = client_a.get("/api/v1/compare").json()
    assert (cmp["current"]["week_start"], cmp["previous"]["week_start"]) == ("2026-12-14", "2026-12-07")
    assert cmp["category_verdict"]["most_improved"] == "delivery"
    assert cmp["category_verdict"]["most_deteriorated"] == "packaging"


def test_unknown_dataset_is_rejected(client_a):
    assert client_a.post("/api/v1/demo", params={"dataset": "../../etc/passwd"}).status_code == 422
