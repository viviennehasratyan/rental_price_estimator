"""Polite HTTP access: delays, timeouts, limited retries, robots.txt, stop conditions.

Design rule: this module never tries to get around a block. A 401/403, a 429,
a CAPTCHA or bot-challenge page, or a redirect to a login page raises
AccessRestrictedError, and the runner stops the whole run (guideline section 2).
"""

from __future__ import annotations

import logging
import random
import re
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Protocol
from urllib.parse import quote, unquote, urlsplit

import requests

from scraper.config import Settings

logger = logging.getLogger(__name__)

# Temporary server problems that are worth one or two more attempts.
RETRYABLE_STATUS_CODES = frozenset({500, 502, 503, 504})

# Titles of typical bot-challenge pages. We compare whole page titles only.
# Searching the page body for words like "captcha" does NOT work: on 2026-12-02
# a normal MyRealty page contained a (commented-out) reCAPTCHA script and a normal
# estate.am page loaded Cloudflare's "challenge-platform" script. A keyword search
# would have stopped every run on a perfectly normal page.
CHALLENGE_PAGE_TITLES = frozenset(
    {
        "just a moment...",
        "attention required! | cloudflare",
        "access denied",
        "verify you are human",
    }
)
LOGIN_PATH_HINTS = ("login", "signin", "sign-in", "sign_in")

_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class FetchResult:
    requested_url: str
    final_url: str
    status_code: int
    text: str
    headers: Mapping[str, str] = field(default_factory=dict)  # lower-case keys


class AccessRestrictedError(Exception):
    """The website is blocking or challenging us. The whole run must stop."""

    def __init__(self, reason: str, url: str, http_status: int | None = None, detail: str = "") -> None:
        self.reason = reason
        self.url = url
        self.http_status = http_status
        self.detail = detail
        suffix = f" ({detail})" if detail else ""
        super().__init__(f"{reason} at {url}{suffix}")


class FetchFailedError(Exception):
    """One URL could not be retrieved (404, timeout, server error). The run may continue."""

    def __init__(self, url: str, error_type: str, message: str, http_status: int | None = None) -> None:
        self.url = url
        self.error_type = error_type
        self.message = message
        self.http_status = http_status
        super().__init__(f"{error_type} at {url}: {message}")


class Fetcher(Protocol):
    """Anything that can fetch pages and answer robots.txt questions."""

    def fetch(self, url: str) -> FetchResult: ...

    def is_allowed(self, url: str) -> bool: ...


def detect_access_restriction(result: FetchResult) -> str | None:
    """Return a stop reason if the response is a block, challenge or login wall."""
    if result.headers.get("cf-mitigated", "").lower() == "challenge":
        return "captcha_detected"
    if result.status_code == 401:
        return "login_required"
    if result.status_code == 403:
        return "blocked_403"
    if result.status_code == 429:
        return "rate_limited_429"
    match = _TITLE.search(result.text[:20000])
    if match and " ".join(match.group(1).split()).lower() in CHALLENGE_PAGE_TITLES:
        return "captcha_detected"
    if _redirected_to_login(result.requested_url, result.final_url):
        return "login_required"
    return None


def _redirected_to_login(requested_url: str, final_url: str) -> bool:
    if requested_url == final_url:
        return False
    requested_path = urlsplit(requested_url).path.lower()
    final_path = urlsplit(final_url).path.lower()
    return any(hint in final_path and hint not in requested_path for hint in LOGIN_PATH_HINTS)


# ------------------------------------------------------------------ robots.txt
# Characters kept as they are when paths are percent-encoded for comparison.
# "*" and "$" stay literal because they are pattern characters in robots.txt.
_ROBOTS_SAFE_CHARS = "/?=&;:@!$'()*+,~"


def _robots_normalize(path: str) -> str:
    """Encode a path the same way whether it arrives raw (Armenian letters) or percent-encoded."""
    return quote(unquote(path, errors="surrogateescape"), safe=_ROBOTS_SAFE_CHARS, errors="surrogateescape")


@dataclass(frozen=True)
class _RobotsRule:
    allow: bool
    path: str  # normalized rule path; its length decides which rule is most specific
    pattern: re.Pattern[str]

    @classmethod
    def build(cls, allow: bool, raw_path: str) -> "_RobotsRule":
        path = _robots_normalize(raw_path)
        anchored = path.endswith("$")  # "$" at the end means "the URL path ends here"
        body = path[:-1] if anchored else path
        regex = "".join(".*" if ch == "*" else re.escape(ch) for ch in body) + ("$" if anchored else "")
        return cls(allow, path, re.compile(regex, re.DOTALL))


class RobotsRules:
    """robots.txt rules, evaluated as RFC 9309 says, on every Python version.

    Why not urllib.robotparser: on Python 3.11 and 3.12 it applies the FIRST rule
    whose path matches. With the common Cloudflare-style layout "Allow: /"
    followed by "Disallow: ..." (used by the test fixture and the demo site),
    every Disallow line was ignored there. Newer Python versions use the RFC rule,
    so the same code behaved differently on different laptops.

    RFC 9309: the most specific (longest) matching rule wins, Allow wins a tie,
    and the order of the lines does not matter. A group for our own user agent
    replaces the "*" group. No matching rule means allowed.
    """

    def __init__(self, groups: list[tuple[list[str], list[_RobotsRule]]]) -> None:
        self._groups = groups

    @classmethod
    def parse(cls, lines: Iterable[str]) -> "RobotsRules":
        groups: list[tuple[list[str], list[_RobotsRule]]] = []
        agents: list[str] = []
        rules: list[_RobotsRule] = []
        for raw_line in lines:
            key, sep, value = raw_line.split("#", 1)[0].partition(":")
            # lstrip("﻿"): a byte-order mark before the first line must not hide that line.
            key, value = key.strip().lstrip("﻿").lower(), value.strip()
            if not sep:
                continue
            if key == "user-agent":
                if rules:  # a user-agent line after rule lines starts a new group
                    groups.append((agents, rules))
                    agents, rules = [], []
                agents.append(value.split("/", 1)[0].strip().lower())
            elif key in {"allow", "disallow"} and agents and value:
                # Rules before any user-agent line belong to no group. An empty value
                # ("Disallow:") matches nothing, i.e. allows everything.
                rules.append(_RobotsRule.build(key == "allow", value))
            # Sitemap, Crawl-delay, Content-Signal and unknown lines do not change access.
        if agents:
            groups.append((agents, rules))
        return cls(groups)

    def can_fetch(self, user_agent: str, url: str) -> bool:
        token = user_agent.split("/", 1)[0].strip().lower()
        own = [rules for agents, rules in self._groups if token != "*" and token in agents]
        if own:
            applicable = [rule for rules in own for rule in rules]
        else:
            applicable = [rule for agents, rules in self._groups if "*" in agents for rule in rules]

        parts = urlsplit(url)
        target = _robots_normalize((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
        best: _RobotsRule | None = None
        for rule in applicable:
            if not rule.pattern.match(target):
                continue
            if best is None or len(rule.path) > len(best.path) or (len(rule.path) == len(best.path) and rule.allow):
                best = rule
        return best is None or best.allow


class PoliteHttpClient:
    """requests.Session wrapper that enforces the project's access rules."""

    def __init__(
        self,
        settings: Settings,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        random_fn: Callable[[], float] = random.random,
    ) -> None:
        self.settings = settings
        self._session = session if session is not None else requests.Session()
        self._session.headers.update(
            {"User-Agent": settings.user_agent, "Accept-Language": "hy,en;q=0.8"}
        )
        # sleep / monotonic / random_fn are injectable so tests run instantly.
        self._sleep = sleep
        self._monotonic = monotonic
        self._random = random_fn
        self._last_request_at: float | None = None
        self._robots: dict[str, RobotsRules] = {}
        self.requests_made = 0

    # ----------------------------------------------------------------- fetch
    def fetch(self, url: str) -> FetchResult:
        attempts = self.settings.max_retries + 1
        error_type, message, last_status = "UNKNOWN", "", None
        for attempt in range(1, attempts + 1):
            try:
                response = self._send(url)
            except requests.exceptions.Timeout:
                error_type = "TIMEOUT"
                message = f"No response within {self.settings.request_timeout_seconds:g}s"
                last_status = None
            except requests.exceptions.ConnectionError as exc:
                error_type, message, last_status = "CONNECTION_ERROR", str(exc), None
            else:
                result = self._to_result(url, response)
                reason = detect_access_restriction(result)
                if reason is not None:
                    detail = ""
                    if "retry-after" in result.headers:
                        detail = f"Retry-After: {result.headers['retry-after']}"
                    # Never retried: a block is a stop/escalation condition.
                    raise AccessRestrictedError(reason, url, result.status_code, detail)
                if result.status_code in RETRYABLE_STATUS_CODES:
                    error_type = f"HTTP_{result.status_code}"
                    message = f"Server error {result.status_code}"
                    last_status = result.status_code
                elif result.status_code >= 400:
                    raise FetchFailedError(
                        url, f"HTTP_{result.status_code}", f"HTTP {result.status_code}", result.status_code
                    )
                else:
                    return result
            if attempt < attempts:
                wait = self._backoff_seconds(attempt)
                logger.warning(
                    "%s for %s (attempt %d of %d), retrying in %.0f s", error_type, url, attempt, attempts, wait
                )
                self._sleep(wait)
        raise FetchFailedError(url, error_type, f"{message} after {attempts} attempts", last_status)

    def _send(self, url: str) -> requests.Response:
        self._wait_for_turn()
        logger.debug("GET %s", url)
        try:
            return self._session.get(
                url, timeout=self.settings.request_timeout_seconds, allow_redirects=True
            )
        finally:
            self._last_request_at = self._monotonic()
            self.requests_made += 1

    def _wait_for_turn(self) -> None:
        """Keep at least delay + random jitter seconds between two requests."""
        if self._last_request_at is None:
            return
        gap = self.settings.request_delay_seconds + self._random() * self.settings.request_jitter_seconds
        remaining = gap - (self._monotonic() - self._last_request_at)
        if remaining > 0:
            self._sleep(remaining)

    def _backoff_seconds(self, attempt: int) -> float:
        schedule = self.settings.retry_backoff_seconds
        if not schedule:
            return self.settings.request_delay_seconds
        return schedule[min(attempt - 1, len(schedule) - 1)]

    @staticmethod
    def _to_result(url: str, response: requests.Response) -> FetchResult:
        content_type = response.headers.get("Content-Type", "")
        if "charset=" not in content_type.lower():
            # Without a charset, requests assumes ISO-8859-1 for text/html,
            # which turns Armenian text into garbage. Both sites serve UTF-8.
            response.encoding = "utf-8"
        return FetchResult(
            requested_url=url,
            final_url=response.url,
            status_code=response.status_code,
            text=response.text,
            headers={key.lower(): value for key, value in response.headers.items()},
        )

    # ---------------------------------------------------------------- robots
    def is_allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        parser = self._robots.get(origin)
        if parser is None:
            parser = self._load_robots(origin)
            self._robots[origin] = parser
        return parser.can_fetch(self.settings.user_agent, url)

    def _load_robots(self, origin: str) -> RobotsRules:
        robots_url = f"{origin}/robots.txt"
        try:
            result = self.fetch(robots_url)
        except FetchFailedError as exc:
            if exc.http_status is not None and 400 <= exc.http_status < 500:
                # RFC 9309: a missing robots.txt (4xx) means no restrictions.
                logger.info("No robots.txt at %s (HTTP %s): no restrictions", robots_url, exc.http_status)
                return RobotsRules.parse([])
            # RFC 9309: an unreachable robots.txt means "assume everything is disallowed".
            raise AccessRestrictedError("robots_unavailable", robots_url, exc.http_status, exc.message) from exc
        logger.info("robots.txt loaded from %s", robots_url)
        return RobotsRules.parse(result.text.splitlines())
