"""Registry of supported rental listing sources."""

from scraper.adapters.bnakaran import BnakaranScraper
from scraper.adapters.estate import EstateScraper
from scraper.adapters.myrealty import MyRealtyScraper
from scraper.base import BaseScraper

SCRAPERS: dict[str, type[BaseScraper]] = {
    scraper.name: scraper
    for scraper in (BnakaranScraper, EstateScraper, MyRealtyScraper)
}
