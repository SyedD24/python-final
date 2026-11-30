"""Import and export helpers for CSV and JSON card files."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field

MAX_FIELD_LENGTH = 2000
EXPORT_FIELDS = ["front", "back", "tags", "card_type"]


@dataclass
class ParseResult:
    """Valid rows ready to import plus a readable list of rejected rows."""

    rows: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _validate(row: object, label: str, result: ParseResult) -> None:
    if not isinstance(row, dict):
        result.errors.append(f"{label}: not a record")
        return
    front = str(row.get("front") or "").strip()
    back = str(row.get("back") or "").strip()
    if not front or not back:
        result.errors.append(f"{label}: 'front' and 'back' are both required")
    elif len(front) > MAX_FIELD_LENGTH or len(back) > MAX_FIELD_LENGTH:
        result.errors.append(f"{label}: text longer than {MAX_FIELD_LENGTH} characters")
    else:
        card_type = str(row.get("card_type") or "qa").strip().lower()
        result.rows.append(
            {
                "front": front,
                "back": back,
                "tags": str(row.get("tags") or "").strip(),
                "card_type": card_type if card_type in {"qa", "cloze"} else "qa",
            }
        )


def decode_upload(data: bytes) -> str:
    """Decode uploaded bytes, trying UTF-8 (with BOM) first and Latin-1 as a fallback."""
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Could not decode the file")


def parse_csv(text: str) -> ParseResult:
    result = ParseResult()
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or not {"front", "back"} <= set(reader.fieldnames):
        result.errors.append("CSV must have 'front' and 'back' columns")
        return result
    for number, row in enumerate(reader, start=2):
        _validate(row, f"Row {number}", result)
    return result


def parse_json(text: str) -> ParseResult:
    result = ParseResult()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        result.errors.append(f"Invalid JSON: {exc.msg}")
        return result
    if isinstance(payload, dict):
        payload = payload.get("cards", [])
    if not isinstance(payload, list):
        result.errors.append("JSON must be a list of cards")
        return result
    for number, row in enumerate(payload, start=1):
        _validate(row, f"Item {number}", result)
    return result


def cards_to_records(cards: list) -> list[dict]:
    return [
        {"front": c.front, "back": c.back, "tags": c.tags, "card_type": c.card_type} for c in cards
    ]


def export_csv(cards: list) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_FIELDS)
    writer.writeheader()
    writer.writerows(cards_to_records(cards))
    return buffer.getvalue()


def export_json(cards: list) -> str:
    return json.dumps({"cards": cards_to_records(cards)}, indent=2, ensure_ascii=False)
