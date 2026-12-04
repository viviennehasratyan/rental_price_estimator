"""All available website adapters, keyed by the --source name."""

from __future__ import annotations

from scraper.adapters.bnakaran import BnakaranScraper
from scraper.adapters.demo import DemoScraper
from scraper.adapters.estate import EstateScraper
from scraper.adapters.myrealty import MyRealtyScraper
from scraper.base import BaseScraper

SCRAPERS: dict[str, type[BaseScraper]] = {
    scraper.name: scraper for scraper in (BnakaranScraper, DemoScraper, EstateScraper, MyRealtyScraper)
}
