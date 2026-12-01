
import unittest

from armenia_rentals.validators import (
    parse_price,
    parse_area,
    parse_integer,
    parse_currency,
)


class TestValidators(unittest.TestCase):

    def test_parse_price(self):
        self.assertEqual(parse_price("250 000 AMD"), 250000)
        self.assertEqual(parse_price("150000"), 150000)

    def test_parse_area(self):
        self.assertEqual(parse_area("65 m²"), 65.0)
        self.assertEqual(parse_area("72.5"), 72.5)

    def test_parse_integer(self):
        self.assertEqual(parse_integer("2 rooms"), 2)
        self.assertEqual(parse_integer("4th floor"), 4)

    def test_missing_values(self):
        self.assertIsNone(parse_price(None))
        self.assertIsNone(parse_area(None))
        self.assertIsNone(parse_integer(None))

    def test_invalid_values(self):
        self.assertIsNone(parse_price("unknown"))
        self.assertIsNone(parse_area("unknown"))
        self.assertIsNone(parse_integer("unknown"))

    def test_rejects_negative_area(self):
        with self.assertRaises(ValueError):
            parse_area("-65 m²")

    def test_parse_amd_currency(self):
        self.assertEqual(parse_currency("250,000 AMD"), "AMD")

    def test_parse_usd_currency(self):
        self.assertEqual(parse_currency("$900"), "USD")

    def test_unknown_currency(self):
        self.assertIsNone(parse_currency("250,000"))

    def test_missing_currency(self):
        self.assertIsNone(parse_currency(None))


if __name__ == "__main__":
    unittest.main()
