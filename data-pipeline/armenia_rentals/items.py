import scrapy


class ArmeniaRentalsItem(scrapy.Item):
    # Source identification
    source = scrapy.Field()
    external_id = scrapy.Field()
    listing_url = scrapy.Field()

    # Property information
    property_type = scrapy.Field()
    transaction_type = scrapy.Field()
    district = scrapy.Field()
    address = scrapy.Field()

    # Rental characteristics
    price = scrapy.Field()
    currency = scrapy.Field()
    rooms = scrapy.Field()
    area_sqm = scrapy.Field()
    floor = scrapy.Field()
    total_floors = scrapy.Field()

    # Additional information
    description = scrapy.Field()
    latitude = scrapy.Field()
    longitude = scrapy.Field()

    # Collection metadata
    published_at = scrapy.Field()
    scraped_at = scrapy.Field()
    original_price = scrapy.Field()