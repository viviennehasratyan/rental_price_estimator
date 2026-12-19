"""Output file names, the no-overwrite rule and the run lock.

Every run writes exactly four handoff files (guideline section 11) into
output/<source>/. A run never overwrites files from an earlier run, and two runs
for the same source can never work at the same time.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class OutputFiles:
    directory: Path
    listings_csv: Path
    listings_jsonl: Path
    errors_csv: Path
    run_summary: Path
    lock: Path

    @classmethod
    def for_run(cls, output_root: Path, source_name: str, run_date: str) -> "OutputFiles":
        directory = output_root / source_name
        stem = f"{source_name}_{run_date}"
        return cls(
            directory=directory,
            listings_csv=directory / f"listings_{stem}.csv",
            listings_jsonl=directory / f"listings_{stem}.jsonl",
            errors_csv=directory / f"errors_{stem}.csv",
            run_summary=directory / f"run_summary_{stem}.md",
            lock=directory / ".lock",
        )

    def handoff_files(self) -> list[Path]:
        return [self.listings_csv, self.listings_jsonl, self.errors_csv, self.run_summary]

    def existing(self) -> list[Path]:
        return [path for path in self.handoff_files() if path.exists()]


class RunLockedError(Exception):
    pass


class RunLock:
    """A lock file that prevents overlapping runs (e.g. two cron jobs).

    os.O_EXCL makes creation atomic: if two processes try at the same moment,
    exactly one succeeds. If a run crashes hard, the lock stays; the error
    message says which file to delete after checking no run is active.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._held = False

    def __enter__(self) -> "RunLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise RunLockedError(
                f"Another run is active (lock file {self.path}). "
                "If no run is active, a previous run crashed: delete the lock file and try again."
            ) from exc
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"pid={os.getpid()} started={datetime.now().isoformat(timespec='seconds')}\n")
        self._held = True
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self._held:
            self.path.unlink(missing_ok=True)
            self._held = False
