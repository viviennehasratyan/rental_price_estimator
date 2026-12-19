
import unittest
from pathlib import Path

from scrapy.http import HtmlResponse, Request

from armenia_rentals.spiders.list_am_spider import ListAmSpider


class TestListAmSpider(unittest.TestCase):

    def setUp(self):
        self.spider = ListAmSpider()

        fixture_path = (
            Path(__file__).parent
            / "fixtures"
            / "listam_search.html"
        )

        html = fixture_path.read_bytes()

        request = Request(
            url="https://www.list.am/category/56"
        )

        self.response = HtmlResponse(
            url=request.url,
            request=request,
            body=html,
            encoding="utf-8",
        )

    def test_spider_name(self):
        self.assertEqual(self.spider.name, "listam")

    def test_spider_allowed_domain(self):
        self.assertIn("list.am", self.spider.allowed_domains)

    def test_extracts_two_listings(self):
        items = list(self.spider.parse(self.response))

        self.assertEqual(len(items), 2)

    def test_extracts_first_listing(self):
        items = list(self.spider.parse(self.response))
        first = items[0]

        self.assertEqual(first["external_id"], "123456")
        self.assertEqual(
            first["listing_url"],
            "https://www.list.am/item/123456",
        )
        self.assertEqual(first["rooms"], "2 rooms")
        self.assertEqual(first["area_sqm"], "65 sq.m.")
        self.assertEqual(first["district"], "Arabkir")

    def test_extracts_second_listing(self):
        items = list(self.spider.parse(self.response))
        second = items[1]

        self.assertEqual(second["external_id"], "789012")
        self.assertEqual(second["rooms"], "3 rooms")
        self.assertEqual(second["area_sqm"], "95 sq.m.")
        self.assertEqual(second["district"], "Kentron")

    def test_extracts_floor_information(self):
        items = list(self.spider.parse(self.response))

        self.assertEqual(items[0]["floor"], "4")
        self.assertEqual(items[0]["total_floors"], "9")


if __name__ == "__main__":
    unittest.main()
