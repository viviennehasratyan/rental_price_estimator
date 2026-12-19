"""Writers for the handoff files.

Files are first written to a temporary name and then renamed. Renaming is atomic,
so a crash can never leave a half-written file that looks complete.
"""

from __future__ import annotations

import csv
import json
import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TextIO

from scraper.models import CSV_COLUMNS, ERROR_COLUMNS, ErrorRecord, ListingRecord

# UTF-8 with a byte-order mark: Excel (macOS and Windows) needs it to show
# Armenian correctly, and pandas.read_csv handles it with default settings.
CSV_ENCODING = "utf-8-sig"
JSONL_ENCODING = "utf-8"


def _atomic_write(path: Path, encoding: str, write: Callable[[TextIO], None]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    with tmp_path.open("w", encoding=encoding, newline="") as handle:
        write(handle)
    os.replace(tmp_path, path)


def write_listings_csv(path: Path, records: Iterable[ListingRecord]) -> None:
    def write(handle: TextIO) -> None:
        # QUOTE_MINIMAL quotes any field containing a comma, quote or line break,
        # so descriptions cannot break the row structure (guideline section 5).
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        for record in records:
            writer.writerow(record.to_csv_row())

    _atomic_write(path, CSV_ENCODING, write)


def write_listings_jsonl(path: Path, records: Iterable[ListingRecord]) -> None:
    def write(handle: TextIO) -> None:
        for record in records:
            # ensure_ascii=False keeps Armenian readable instead of Ա escapes.
            handle.write(json.dumps(record.to_json_dict(), ensure_ascii=False) + "\n")

    _atomic_write(path, JSONL_ENCODING, write)


def write_errors_csv(path: Path, errors: Iterable[ErrorRecord]) -> None:
    def write(handle: TextIO) -> None:
        writer = csv.DictWriter(handle, fieldnames=ERROR_COLUMNS, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        for error in errors:
            writer.writerow(error.to_csv_row())

    _atomic_write(path, CSV_ENCODING, write)


def write_text(path: Path, text: str) -> None:
    _atomic_write(path, "utf-8", lambda handle: handle.write(text))
