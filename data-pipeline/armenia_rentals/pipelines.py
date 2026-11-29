
from itemadapter import ItemAdapter
from scrapy.exceptions import DropItem

from armenia_rentals.validators import (
    parse_price,
    parse_area,
    parse_integer,
)


class ArmeniaRentalsPipeline:

    def process_item(self, item, spider=None):
        adapter = ItemAdapter(item)

        # Normalize numeric fields
        parsers = {
            "price": parse_price,
            "area_sqm": parse_area,
            "rooms": parse_integer,
            "floor": parse_integer,
            "total_floors": parse_integer,
        }

        for field, parser in parsers.items():
            value = adapter.get(field)

            try:
                adapter[field] = parser(value)
            except ValueError as error:
                raise DropItem(
                    f"Invalid {field}: {value}. Reason: {error}"
                ) from error

        return item
