
import re

import scrapy

from armenia_rentals.items import ArmeniaRentalsItem


class ListAmSpider(scrapy.Spider):
    name = "listam"
    allowed_domains = ["list.am"]

    def parse(self, response):
        """
        Parse listing cards from a search-results page.
        Selectors currently target our synthetic test fixture.
        """

        for listing in response.css(".listing"):
            item = ArmeniaRentalsItem()

            listing_url = listing.css(
                "a.listing-link::attr(href)"
            ).get()

            if not listing_url:
                continue

            item["source"] = "list.am"
            item["listing_url"] = response.urljoin(listing_url)

            match = re.search(r"/item/(\d+)", listing_url)
            item["external_id"] = match.group(1) if match else None

            item["description"] = listing.css(
                ".listing-title::text"
            ).get()

            price_text = listing.css(".price::text").get()

            item["original_price"] = price_text
            item["price"] = price_text
            item["rooms"] = listing.css(".rooms::text").get()
            item["area_sqm"] = listing.css(".area::text").get()

            address = listing.css(".address::text").get()
            item["address"] = address

            if address:
                parts = address.split(",")
                item["district"] = (
                    parts[-1].strip() if len(parts) > 1 else None
                )

            floor_text = listing.css(".floor::text").get()

            if floor_text:
                match = re.search(r"(\d+)\s*/\s*(\d+)", floor_text)
                if match:
                    item["floor"] = match.group(1)
                    item["total_floors"] = match.group(2)

            yield item
