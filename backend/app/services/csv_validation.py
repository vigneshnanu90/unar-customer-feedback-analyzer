"""A1: parse and validate review CSVs. Row numbers follow spreadsheet convention (header = row 1)."""

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date

REQUIRED = ("review_id", "date", "platform", "rating", "review_text")
KNOWN_PLATFORMS = {"google": "Google", "zomato": "Zomato", "swiggy": "Swiggy", "amazon": "Amazon"}
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_TEXT = 5000
MAX_ID = 64
MAX_PLATFORM = 40

MESSAGES = {
    "missing_review_id": "review_id is blank",
    "review_id_too_long": f"review_id is longer than {MAX_ID} characters",
    "duplicate_review_id": "review_id already appears in row {first}",
    "invalid_date": "date must be an ISO date (YYYY-MM-DD)",
    "missing_platform": "platform is blank",
    "platform_too_long": f"platform is longer than {MAX_PLATFORM} characters",
    "invalid_rating": "rating must be a whole number from 1 to 5",
    "missing_review_text": "review_text is blank",
    "review_text_too_long": f"review_text is longer than {MAX_TEXT} characters",
}


class CsvFileError(ValueError):
    """Whole-file problem: nothing can be imported."""

    def __init__(self, message: str, details: list[dict] | None = None):
        super().__init__(message)
        self.details = details or []


@dataclass
class ValidRow:
    row_number: int
    review_id: str
    review_date: date
    platform: str
    rating: int
    review_text: str


@dataclass
class ValidationResult:
    total_rows: int
    valid: list[ValidRow] = field(default_factory=list)
    exclusions: list[dict] = field(default_factory=list)
    extra_columns: list[str] = field(default_factory=list)


def _reason(code: str, **fmt: object) -> dict:
    return {"code": code, "message": MESSAGES[code].format(**fmt)}


def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CsvFileError(
            "The file is not valid UTF-8. Save it as 'CSV UTF-8' and upload again.",
            [{"row": None, "field": None, "code": "invalid_encoding", "message": str(exc.reason)}],
        ) from exc


def validate_csv(raw: bytes, max_rows: int) -> ValidationResult:
    text = decode(raw)
    if not text.strip():
        raise CsvFileError("The file is empty.", [{"row": None, "field": None, "code": "empty_file",
                                                    "message": "No header or rows found"}])
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
    except (StopIteration, csv.Error) as exc:
        raise CsvFileError("The header row could not be read.") from exc
    normalized = [h.strip().lower() for h in header]
    missing = [c for c in REQUIRED if c not in normalized]
    if missing:
        raise CsvFileError(
            "Required columns are missing: " + ", ".join(missing),
            [{"row": 1, "field": c, "code": "missing_column", "message": f"Column '{c}' is required"}
             for c in missing],
        )
    index = {c: normalized.index(c) for c in REQUIRED}
    extra = [h for h in header if h.strip().lower() not in REQUIRED and h.strip()]

    result = ValidationResult(total_rows=0, extra_columns=extra)
    first_seen: dict[str, int] = {}
    row_number = 1
    try:
        for record in reader:
            row_number += 1
            if not any(cell.strip() for cell in record):
                continue  # fully blank line: not a review
            result.total_rows += 1
            if result.total_rows > max_rows:
                raise CsvFileError(f"The file has more than {max_rows} reviews. Split it into smaller files.")
            cell = lambda name, record=record: (record[index[name]] if index[name] < len(record) else "")  # noqa: E731
            reasons: list[dict] = []

            review_id = cell("review_id").strip()
            if not review_id:
                reasons.append(_reason("missing_review_id"))
            elif len(review_id) > MAX_ID:
                reasons.append(_reason("review_id_too_long"))
            elif review_id in first_seen:
                reasons.append(_reason("duplicate_review_id", first=first_seen[review_id]))

            raw_date = cell("date").strip()
            parsed_date: date | None = None
            if ISO_DATE.match(raw_date):
                try:
                    parsed_date = date.fromisoformat(raw_date)
                except ValueError:
                    parsed_date = None
            if parsed_date is None:
                reasons.append(_reason("invalid_date"))

            platform = cell("platform").strip()
            if not platform:
                reasons.append(_reason("missing_platform"))
            elif len(platform) > MAX_PLATFORM:
                reasons.append(_reason("platform_too_long"))
            platform = KNOWN_PLATFORMS.get(platform.lower(), platform)

            raw_rating = cell("rating").strip()
            rating = int(raw_rating) if re.fullmatch(r"[1-5]", raw_rating) else None
            if rating is None:
                reasons.append(_reason("invalid_rating"))

            review_text = cell("review_text").strip()
            if not review_text:
                reasons.append(_reason("missing_review_text"))
            elif len(review_text) > MAX_TEXT:
                reasons.append(_reason("review_text_too_long"))

            if review_id and review_id not in first_seen:
                first_seen[review_id] = row_number
            if reasons:
                result.exclusions.append({"row": row_number, "review_id": review_id or None, "reasons": reasons})
                continue
            assert parsed_date is not None and rating is not None
            result.valid.append(ValidRow(row_number, review_id, parsed_date, platform, rating, review_text))
    except csv.Error as exc:
        raise CsvFileError(f"The CSV is malformed near row {row_number}: {exc}") from exc
    if result.total_rows == 0:
        raise CsvFileError("The file has a header but no review rows.",
                           [{"row": None, "field": None, "code": "no_rows", "message": "No data rows"}])
    return result
