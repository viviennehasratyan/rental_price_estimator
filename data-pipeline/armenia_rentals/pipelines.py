
from itemadapter import ItemAdapter
from scrapy.exceptions import DropItem

from armenia_rentals.validators import (
    parse_price,
    parse_area,
    parse_integer,
    parse_currency,
)


class ArmeniaRentalsPipeline:

    def process_item(self, item, spider=None):
        adapter = ItemAdapter(item)

        # Preserve and normalize the original price
        raw_price = adapter.get("original_price") or adapter.get("price")

        try:
            if raw_price is not None:
                adapter["original_price"] = raw_price
                adapter["price"] = parse_price(raw_price)
                adapter["currency"] = parse_currency(raw_price)

            # Normalize other numeric fields
            parsers = {
                "area_sqm": parse_area,
                "rooms": parse_integer,
                "floor": parse_integer,
                "total_floors": parse_integer,
            }

            for field, parser in parsers.items():
                value = adapter.get(field)
                adapter[field] = parser(value)

        except ValueError as error:
            raise DropItem(f"Invalid listing: {error}") from error

        return item
