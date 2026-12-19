"""Structural validation of the handoff files (guideline section 11 checklist).

This checks structure only: columns, encoding, JSON syntax, matching IDs.
It does not judge whether values are "correct"; that would be cleaning.
"""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from scraper.models import (
    CSV_COLUMNS,
    ERROR_COLUMNS,
    JSONL_KEYS,
    PRICE_STATUSES,
    RETRIEVAL_STATUSES,
    split_multi,
)
from scraper.output_files import OutputFiles


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


def _read_csv(path: Path) -> tuple[list[list[str]] | None, str]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None, "file is missing"
    except UnicodeDecodeError as exc:
        return None, f"not valid UTF-8: {exc}"
    return list(csv.reader(io.StringIO(text, newline=""))), ""


def validate_outputs(files: OutputFiles) -> list[CheckResult]:
    checks: list[CheckResult] = []

    rows, problem = _read_csv(files.listings_csv)
    checks.append(CheckResult("Listings CSV exists and decodes as UTF-8", rows is not None, problem))
    if rows is None:
        return checks

    header, data = (rows[0], rows[1:]) if rows else ([], [])
    header_ok = header == CSV_COLUMNS
    checks.append(
        CheckResult(
            "Listings CSV header matches guideline section 5",
            header_ok,
            "" if header_ok else f"got {header}",
        )
    )

    bad_widths = [i for i, row in enumerate(data, start=2) if len(row) != len(CSV_COLUMNS)]
    checks.append(
        CheckResult(
            f"Every CSV row has {len(CSV_COLUMNS)} fields",
            not bad_widths,
            f"wrong field count on lines {bad_widths[:10]}" if bad_widths else "",
        )
    )

    csv_records = [dict(zip(header, row)) for row in data] if header_ok and not bad_widths else []
    missing: list[str] = []
    for line_no, rec in enumerate(csv_records, start=2):
        required = ["source", "listing_url", "scraped_at", "retrieval_status"]
        if rec["retrieval_status"] == "success":
            required.append("external_id")
        missing += [f"line {line_no}: {col}" for col in required if not rec[col]]
    checks.append(
        CheckResult(
            "Identity fields present (external_id required for successful records)",
            not missing,
            "; ".join(missing[:10]),
        )
    )

    bad_values = [
        f"line {i}: retrieval_status={rec['retrieval_status']!r}"
        for i, rec in enumerate(csv_records, start=2)
        if rec["retrieval_status"] not in RETRIEVAL_STATUSES
    ] + [
        f"line {i}: price_status={rec['price_status']!r}"
        for i, rec in enumerate(csv_records, start=2)
        if rec["price_status"] and rec["price_status"] not in PRICE_STATUSES
    ]
    checks.append(
        CheckResult("retrieval_status and price_status use allowed values", not bad_values, "; ".join(bad_values[:10]))
    )

    json_records: list[dict] = []
    json_problems: list[str] = []
    try:
        lines = files.listings_jsonl.read_text(encoding="utf-8").splitlines()
    except (FileNotFoundError, UnicodeDecodeError) as exc:
        lines, json_problems = [], [f"cannot read JSONL: {exc}"]
    for line_no, line in enumerate(lines, start=1):
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            json_problems.append(f"line {line_no}: {exc.msg}")
            continue
        if not isinstance(obj, dict):
            json_problems.append(f"line {line_no}: not a JSON object")
        elif list(obj) != JSONL_KEYS:
            json_problems.append(f"line {line_no}: unexpected keys")
        else:
            json_records.append(obj)
    checks.append(
        CheckResult("JSONL has one valid JSON object per line with the expected keys", not json_problems, "; ".join(json_problems[:10]))
    )

    counts_match = len(data) == len(lines)
    checks.append(
        CheckResult(
            "CSV row count equals JSONL line count",
            counts_match,
            f"CSV {len(data)} rows, JSONL {len(lines)} lines",
        )
    )

    csv_ids = [rec["external_id"] for rec in csv_records if rec["external_id"]]
    json_ids = [str(obj["external_id"]) for obj in json_records if obj.get("external_id")]
    duplicates = sorted(i for i, n in Counter(csv_ids).items() if n > 1)
    ids_ok = sorted(csv_ids) == sorted(json_ids) and not duplicates
    detail = ""
    if duplicates:
        detail = f"duplicate IDs: {duplicates[:10]}"
    elif not ids_ok:
        detail = "CSV and JSONL contain different external IDs"
    checks.append(CheckResult("Same external IDs in CSV and JSONL, no duplicates", ids_ok, detail))

    # Both files are written from the same records in the same order, so row N matches line N.
    if csv_records and len(csv_records) == len(json_records):
        mismatched = [
            f"line {line_no}"
            for line_no, (rec, obj) in enumerate(zip(csv_records, json_records), start=2)
            if split_multi(rec["parse_warnings"]) != obj["parse_warnings"]
        ]
        warnings_detail = f"different warnings on CSV {', '.join(mismatched[:10])}" if mismatched else ""
    elif not csv_records and not json_records and not data and not lines:
        mismatched, warnings_detail = [], ""  # two empty files agree
    else:
        mismatched, warnings_detail = ["n/a"], "not compared: the CSV or JSONL has structural problems"
    checks.append(CheckResult("CSV parse_warnings match the JSONL", not mismatched, warnings_detail))

    error_rows, problem = _read_csv(files.errors_csv)
    errors_ok = bool(error_rows) and error_rows[0] == ERROR_COLUMNS
    checks.append(
        CheckResult(
            "Errors CSV exists with the guideline section 8 header",
            errors_ok,
            problem or ("" if errors_ok else "unexpected header"),
        )
    )
    return checks
