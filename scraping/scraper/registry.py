"""Registry of supported rental listing sources."""

from __future__ import annotations

from scraper.adapters.bnakaran import BnakaranScraper
from scraper.adapters.estate import EstateScraper
from scraper.adapters.kvartal import KvartalScraper
from scraper.adapters.list import ListScraper
from scraper.adapters.wse import WSEScraper
from scraper.base import BaseScraper

SCRAPERS: dict[str, type[BaseScraper]] = {
    scraper.name: scraper
    for scraper in (
        BnakaranScraper,
        EstateScraper,
        KvartalScraper,
        ListScraper,
        WSEScraper,
    )
}