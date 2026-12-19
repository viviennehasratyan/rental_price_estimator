"""HTTP client: politeness, retries and stop conditions, tested without the internet."""

from __future__ import annotations

import pytest
import requests
from requests.structures import CaseInsensitiveDict

from scraper.adapters.demo import DEMO_SITE_DIR, LocalSiteFetcher
from scraper.http_client import (
    AccessRestrictedError,
    FetchFailedError,
    FetchResult,
    PoliteHttpClient,
    RobotsRules,
    detect_access_restriction,
)

NORMAL_PAGE = "<html><head><title>Վարձով բնակարաններ</title></head><body>ok</body></html>"


def make_response(url, status=200, body=NORMAL_PAGE, headers=None, final_url=None):
    response = requests.Response()
    response.status_code = status
    response._content = body.encode("utf-8")
    response.headers = CaseInsensitiveDict(headers or {"Content-Type": "text/html"})
    response.url = final_url or url
    response.encoding = "ISO-8859-1"  # what requests assumes for text/html without a charset
    return response


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.headers = {}
        self.calls: list[str] = []

    def get(self, url, timeout, allow_redirects):
        self.calls.append(url)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds

    def monotonic(self):
        return self.now


def make_client(settings, responses):
    session, fake_time = FakeSession(responses), FakeTime()
    client = PoliteHttpClient(
        settings, session=session, sleep=fake_time.sleep, monotonic=fake_time.monotonic, random_fn=lambda: 0.5
    )
    return client, session, fake_time


def result(status=200, text=NORMAL_PAGE, headers=None, url="https://x.am/a", final_url=None):
    return FetchResult(url, final_url or url, status, text, headers or {})


# ------------------------------------------------------- detection rules
@pytest.mark.parametrize(
    ("page", "reason"),
    [
        (result(status=403), "blocked_403"),
        (result(status=429), "rate_limited_429"),
        (result(status=401), "login_required"),
        (result(status=503, headers={"cf-mitigated": "challenge"}), "captcha_detected"),
        (result(text="<html><title> Just a moment... </title></html>"), "captcha_detected"),
        (result(final_url="https://x.am/hy/login?next=/a"), "login_required"),
    ],
)
def test_access_restrictions_are_detected(page, reason):
    assert detect_access_restriction(page) == reason


@pytest.mark.parametrize(
    "body",
    [
        # Real situations found on 2026-12-02: normal pages that mention these words.
        NORMAL_PAGE + '<!--<script src="https://www.google.com/recaptcha/api.js"></script>-->',
        NORMAL_PAGE + "<script>var u='/cdn-cgi/challenge-platform/scripts/jsd/main.js';</script>",
    ],
)
def test_normal_pages_with_captcha_words_are_not_blocks(body):
    assert detect_access_restriction(result(text=body)) is None


# ------------------------------------------------------ politeness rules
def test_delay_with_jitter_between_requests(settings):
    client, session, fake_time = make_client(settings, [make_response("u1"), make_response("u2")])
    client.fetch("https://x.am/1")
    client.fetch("https://x.am/2")
    # first request: no wait; second: 3 s delay + 0.5 * 1 s jitter
    assert fake_time.sleeps == [3.5]
    assert session.headers["User-Agent"] == settings.user_agent


def test_server_error_is_retried_with_backoff(settings):
    client, session, fake_time = make_client(settings, [make_response("u", status=503), make_response("u")])
    assert client.fetch("https://x.am/1").status_code == 200
    assert len(session.calls) == 2
    assert 5.0 in fake_time.sleeps


@pytest.mark.parametrize(("status", "reason"), [(403, "blocked_403"), (429, "rate_limited_429")])
def test_blocks_are_never_retried(settings, status, reason):
    headers = {"Content-Type": "text/html", "Retry-After": "3600"}
    client, session, _ = make_client(settings, [make_response("u", status=status, headers=headers)] * 3)
    with pytest.raises(AccessRestrictedError) as info:
        client.fetch("https://x.am/1")
    assert info.value.reason == reason
    assert len(session.calls) == 1
    assert "Retry-After: 3600" in info.value.detail


def test_not_found_fails_without_retry(settings):
    client, session, _ = make_client(settings, [make_response("u", status=404)])
    with pytest.raises(FetchFailedError) as info:
        client.fetch("https://x.am/1")
    assert (info.value.error_type, info.value.http_status, len(session.calls)) == ("HTTP_404", 404, 1)


def test_timeouts_give_up_after_max_retries(settings):
    timeouts = [requests.exceptions.Timeout()] * 3
    client, session, _ = make_client(settings, timeouts)
    with pytest.raises(FetchFailedError) as info:
        client.fetch("https://x.am/1")
    assert info.value.error_type == "TIMEOUT"
    assert len(session.calls) == settings.max_retries + 1


def test_armenian_text_decoded_when_charset_missing(settings):
    client, _, _ = make_client(settings, [make_response("u", body="<p>Վարձ</p>")])
    assert client.fetch("https://x.am/1").text == "<p>Վարձ</p>"


# ------------------------------------------------------------ robots.txt
ROBOTS = """# Cloudflare-style comments and Content-Signal lines must not break parsing
User-agent: *
Content-Signal: search=yes,ai-train=no
Allow: /
Disallow: /api/

User-agent: GPTBot
Disallow: /
"""


def test_robots_rules_are_respected_and_cached(settings):
    robots = make_response("r", body=ROBOTS, headers={"Content-Type": "text/plain"})
    client, session, _ = make_client(settings, [robots])
    assert client.is_allowed("https://x.am/hy/vardzakalel/bnakaranner")
    assert not client.is_allowed("https://x.am/api/listings")
    assert session.calls == ["https://x.am/robots.txt"]  # fetched once, then cached


def test_missing_robots_means_no_restrictions(settings):
    client, _, _ = make_client(settings, [make_response("r", status=404)])
    assert client.is_allowed("https://x.am/anything")


def test_unreachable_robots_stops_the_run(settings):
    client, _, _ = make_client(settings, [make_response("r", status=500)] * 3)
    with pytest.raises(AccessRestrictedError) as info:
        client.is_allowed("https://x.am/anything")
    assert info.value.reason == "robots_unavailable"


# Regression tests for the robots.txt failure on Python 3.11/3.12 (first-match
# instead of RFC 9309 longest-match). They must pass on every Python version.
def allowed(robots: str, path: str, agent: str = "*") -> bool:
    return RobotsRules.parse(robots.splitlines()).can_fetch(agent, f"https://x.am{path}")


def test_robots_rule_order_does_not_matter():
    disallow_first = "User-agent: *\nDisallow: /api/\nAllow: /\n"
    with_bom = "﻿" + disallow_first  # a byte-order mark must not hide the first line
    for robots in (ROBOTS, disallow_first, with_bom):
        assert allowed(robots, "/hy/vardzakalel/bnakaranner")
        assert not allowed(robots, "/api/listings")
        assert not allowed(robots, "/api/")
        assert allowed(robots, "/api")  # "/api/" does not match "/api"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/private/page", False),
        ("/private/public/page", True),  # the longer Allow wins
        ("/same", True),  # Allow and Disallow equally long: Allow wins
        ("/x/page?page=2", False),  # "*" wildcard
        ("/x/page?page", True),
        ("/file.pdf", False),  # "$" anchors the end of the path
        ("/file.pdf?download=1", True),
    ],
)
def test_robots_longest_match_ties_and_wildcards(path, expected):
    robots = (
        "User-agent: *\nDisallow: /private/\nAllow: /private/public/\n"
        "Disallow: /same\nAllow: /same\nDisallow: /*?page=\nDisallow: /*.pdf$\n"
    )
    assert allowed(robots, path) is expected


def test_robots_group_for_our_user_agent_replaces_the_star_group(settings):
    robots = "User-agent: *\nAllow: /\n\nUser-agent: RentalFairPriceEstimator-StudentProject\nDisallow: /\n"
    assert not allowed(robots, "/anything", agent=settings.user_agent)
    assert allowed(robots, "/anything", agent="SomeOtherBot/1.0")
    # A group for another crawler (GPTBot in ROBOTS) never applies to us.
    assert allowed(ROBOTS, "/anything", agent=settings.user_agent)


def test_robots_armenian_paths_match_raw_and_percent_encoded():
    robots = "User-agent: *\nAllow: /\nDisallow: /վարձ/\n"
    assert not allowed(robots, "/վարձ/1")
    assert not allowed(robots, "/%D5%BE%D5%A1%D6%80%D5%B1/1")
    assert allowed(robots, "/վաճառք/1")
    assert allowed("User-agent: *\nDisallow:\n", "/anything")  # empty Disallow allows everything


def test_demo_site_robots_disallow_holds():
    fetcher = LocalSiteFetcher(DEMO_SITE_DIR)
    assert fetcher.is_allowed("https://demo.invalid/rent?page=1")
    assert not fetcher.is_allowed("https://demo.invalid/admin/settings")
