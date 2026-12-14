#!/usr/bin/env python3
"""Run RentScope test groups independently and return a useful summary."""
from __future__ import annotations
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GROUPS = [
    ("cleaning", ROOT / "cleaning" / "tests"),
    ("scraping", ROOT / "scraping" / "tests"),
    ("data-pipeline", ROOT / "data-pipeline" / "tests"),
    ("ml-engine", ROOT / "ml-engine" / "tests"),
]

def main() -> int:
    print(f"RentScope test suite\nProject: {ROOT}\nPython: {sys.executable} ({sys.version.split()[0]})\n", flush=True)
    if importlib.util.find_spec("pytest") is None:
        print("ERROR: pytest is not installed in this Python environment.")
        return 2
    results = []
    for name, path in GROUPS:
        if not path.is_dir() or not any(path.glob("test_*.py")):
            print(f"\n[{name}] SKIPPED — no tests found")
            results.append((name, "SKIPPED", 0))
            continue
        print(f"\n===== {name} =====", flush=True)
        env = os.environ.copy()
        extra_path = ROOT / ("scraping" if name == "scraping" else "data-pipeline" if name == "data-pipeline" else "ml-engine" if name == "ml-engine" else ".")
        env["PYTHONPATH"] = str(extra_path) + os.pathsep + env.get("PYTHONPATH", "")
        targets = [str(path)]
        if name == "data-pipeline" and importlib.util.find_spec("scrapy") is None:
            # Run dependency-free validators; report the Scrapy-dependent tests separately.
            targets = [str(path / "test_validators.py")]
            print("Scrapy is missing: spider/pipeline tests will be skipped; validator tests will still run.")
        proc = subprocess.run([sys.executable, "-m", "pytest", "-q", *targets], cwd=ROOT, env=env)
        status = "PASSED" if proc.returncode == 0 else "FAILED"
        if name == "data-pipeline" and importlib.util.find_spec("scrapy") is None and proc.returncode == 0:
            status = "PARTIAL (Scrapy tests skipped)"
        results.append((name, status, proc.returncode))
    print("\n===== SUMMARY =====")
    for name, status, _ in results:
        print(f"{name}: {status}")
    failed = [x for x in results if x[2] != 0]
    return 1 if failed else 0

if __name__ == "__main__":
    raise SystemExit(main())
