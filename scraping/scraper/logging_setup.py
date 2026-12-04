"""Logging configuration.

Console shows INFO and above; the log file keeps DEBUG detail (every URL
requested, retries, stack traces). Log files are developer tools, not handoff
files, so they live in logs/ and not in output/.
"""

from __future__ import annotations

import logging
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"


def setup_logging(log_dir: Path, source_name: str, run_date: str, verbose: bool = False) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{source_name}_{run_date}.log"

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    # Remove handlers from an earlier call so messages are not printed twice.
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(LOG_FORMAT)

    console = logging.StreamHandler()
    console.setLevel(logging.DEBUG if verbose else logging.INFO)
    console.setFormatter(formatter)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    root.addHandler(console)
    root.addHandler(file_handler)
    # urllib3 is very chatty at DEBUG level; its warnings are enough.
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    return log_path
