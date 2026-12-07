
import unittest

from scrapy.exceptions import DropItem

from armenia_rentals.items import ArmeniaRentalsItem
from armenia_rentals.pipelines import ArmeniaRentalsPipeline


class TestArmeniaRentalsPipeline(unittest.TestCase):

    def setUp(self):
        self.pipeline = ArmeniaRentalsPipeline()

    def test_normalizes_listing(self):
        item = ArmeniaRentalsItem(
            price="250 000 AMD",
            area_sqm="65 m²",
            rooms="2 rooms",
            floor="4th floor",
            total_floors="9 floors",
        )

        result = self.pipeline.process_item(item, None)

        self.assertEqual(result["price"], 250000)
        self.assertEqual(result["area_sqm"], 65.0)
        self.assertEqual(result["rooms"], 2)
        self.assertEqual(result["floor"], 4)
        self.assertEqual(result["total_floors"], 9)

    def test_preserves_missing_values(self):
        item = ArmeniaRentalsItem()

        result = self.pipeline.process_item(item, None)

        self.assertIsNone(result.get("price"))
        self.assertIsNone(result.get("area_sqm"))

    def test_rejects_negative_price(self):
        item = ArmeniaRentalsItem(price="-250000")

        with self.assertRaises(DropItem):
            self.pipeline.process_item(item, None)


if __name__ == "__main__":
    unittest.main()
