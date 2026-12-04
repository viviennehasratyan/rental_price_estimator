"""Runtime settings.

Values come from environment variables. For local development, put them in
`scraping/.env` (copy `.env.example`). Every value has a conservative default,
so the scraper also works with no configuration at all.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Folder that contains main.py. Relative paths are resolved against it, so the
# scraper behaves the same whether it is started from the terminal or from cron.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Hard floor for the delay between requests. No configuration can go below it.
MIN_DELAY_SECONDS = 2.0


def _env(name: str) -> str | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return None
    return value.strip()


def _env_float(name: str, default: float) -> float:
    value = _env(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc


def _env_int(name: str, default: int) -> int:
    value = _env(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a whole number, got {value!r}") from exc


def _env_bool(name: str, default: bool) -> bool:
    value = _env(name)
    if value is None:
        return default
    lowered = value.lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be true or false, got {value!r}")


def _env_path(name: str, default: Path) -> Path:
    value = _env(name)
    path = Path(value) if value else default
    return path if path.is_absolute() else PROJECT_ROOT / path


@dataclass(frozen=True)
class Settings:
    """All tunable values in one immutable object."""

    request_delay_seconds: float = 3.0
    request_jitter_seconds: float = 1.0
    request_timeout_seconds: float = 20.0
    max_retries: int = 2
    retry_backoff_seconds: tuple[float, ...] = (5.0, 10.0)
    max_pages: int = 5
    default_limit: int = 10
    max_consecutive_failures: int = 5
    user_agent: str = (
        "RentalFairPriceEstimator-StudentProject/0.1 (+mailto:team@example.com)"
    )
    timezone: str = "Asia/Yerevan"
    output_dir: Path = PROJECT_ROOT / "output"
    log_dir: Path = PROJECT_ROOT / "logs"
    redact_contacts: bool = True

    def __post_init__(self) -> None:
        if self.request_delay_seconds < MIN_DELAY_SECONDS:
            raise ValueError(
                f"request_delay_seconds must be at least {MIN_DELAY_SECONDS}s, "
                f"got {self.request_delay_seconds}"
            )
        if self.request_jitter_seconds < 0:
            raise ValueError("request_jitter_seconds cannot be negative")
        if self.request_timeout_seconds <= 0:
            raise ValueError("request_timeout_seconds must be positive")
        if self.max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        for name in ("max_pages", "default_limit", "max_consecutive_failures"):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} must be at least 1")


def load_settings(env_file: Path | None = None) -> Settings:
    """Build Settings from environment variables and the optional .env file."""
    load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)
    return Settings(
        request_delay_seconds=_env_float("REQUEST_DELAY_SECONDS", 3.0),
        request_jitter_seconds=_env_float("REQUEST_JITTER_SECONDS", 1.0),
        request_timeout_seconds=_env_float("REQUEST_TIMEOUT_SECONDS", 20.0),
        max_retries=_env_int("MAX_RETRIES", 2),
        max_pages=_env_int("MAX_PAGES", 5),
        default_limit=_env_int("DEFAULT_LIMIT", 10),
        max_consecutive_failures=_env_int("MAX_CONSECUTIVE_FAILURES", 5),
        user_agent=_env("USER_AGENT") or Settings.user_agent,
        timezone=_env("TIMEZONE") or "Asia/Yerevan",
        output_dir=_env_path("OUTPUT_DIR", Path("output")),
        log_dir=_env_path("LOG_DIR", Path("logs")),
        redact_contacts=_env_bool("REDACT_CONTACTS", True),
    )
