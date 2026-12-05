
import asyncio
import csv
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from cloakbrowser import launch_async
from playwright.async_api import TimeoutError as PlaywrightTimeoutError


# ============================================================
# CONFIGURATION
# ============================================================

OUTPUT_FILE = Path("output/listam_apartments.csv")

CATEGORY_URL = "https://www.list.am/category/56"

TARGET_LISTINGS = 15000
MAX_PAGES = 200

PAGE_DELAY_MS = 2500
NAVIGATION_TIMEOUT_MS = 60000

HEADLESS = False

FIELDNAMES = [
    "source",
    "external_id",
    "title",
    "price",
    "currency",
    "rooms",
    "area_sqm",
    "floor",
    "total_floors",
    "location_text",
    "listing_url",
    "raw_text",
]


# ============================================================
# LISTING PARSER
# ============================================================

def parse_listing(href, text):

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    if not lines:
        return None

    id_match = re.search(r"/item/(\d+)", href)

    if not id_match:
        return None

    listing_id = id_match.group(1)

    price_text = lines[0]

    digits = re.sub(r"[^\d]", "", price_text)

    price = int(digits) if digits else None

    currency = (
        "AMD" if "֏" in price_text
        else "USD" if "$" in price_text
        else "EUR" if "€" in price_text
        else "RUB" if "₽" in price_text
        else None
    )

    full_text = " ".join(lines)

    rooms_match = re.search(
        r"(\d+)\s*սեն(?:\.|յականոց)",
        full_text
    )

    area_match = re.search(
        r"([\d.,]+)\s*քմ",
        full_text
    )

    floor_match = re.search(
        r"(\d+)\s*/\s*(\d+)\s*հարկ",
        full_text
    )

    clean_url = urlunsplit(
        (*urlsplit(href)[:3], "", "")
    )

    return {
        "source": "list.am",
        "external_id": listing_id,
        "title": lines[2] if len(lines) > 2 else None,
        "price": price,
        "currency": currency,
        "rooms": (
            int(rooms_match.group(1))
            if rooms_match else None
        ),
        "area_sqm": (
            float(area_match.group(1).replace(",", "."))
            if area_match else None
        ),
        "floor": (
            int(floor_match.group(1))
            if floor_match else None
        ),
        "total_floors": (
            int(floor_match.group(2))
            if floor_match else None
        ),
        "location_text": lines[-1],
        "listing_url": clean_url,
        "raw_text": text,
    }


# ============================================================
# LOAD EXISTING CSV
# ============================================================

def load_existing_data():

    listings = {}

    if not OUTPUT_FILE.exists():
        return listings

    with OUTPUT_FILE.open(
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:

            listing_id = row.get("external_id")

            if listing_id:
                listings[listing_id] = row

    print(f"Loaded existing listings: {len(listings)}")

    return listings


# ============================================================
# SAVE CSV
# ============================================================

def save_csv(listings):

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_file = OUTPUT_FILE.with_suffix(".tmp")

    with temp_file.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=FIELDNAMES
        )

        writer.writeheader()

        writer.writerows(listings.values())

    temp_file.replace(OUTPUT_FILE)


# ============================================================
# PAGE URL
# ============================================================

def get_page_url(page_number):

    if page_number == 1:
        return CATEGORY_URL

    return f"{CATEGORY_URL}/{page_number}"


# ============================================================
# ACCESS CHALLENGE CHECK
# ============================================================

async def check_challenge(page):

    title = await page.title()

    challenge = await page.locator(
        "#challenge-error-text"
    ).count()

    if "Just a moment" in title:
        return True

    if challenge > 0:
        return True

    return False


# ============================================================
# EXTRACT LISTINGS FROM CURRENT PAGE
# ============================================================

async def extract_page_listings(page):

    links = await page.locator(
        'a[href*="/item/"]'
    ).evaluate_all("""
        elements => elements.map(a => ({
            href: a.href,
            text: a.innerText.trim()
        }))
    """)

    page_listings = {}

    for link in links:

        listing = parse_listing(
            link["href"],
            link["text"]
        )

        if listing:

            listing_id = listing["external_id"]

            page_listings[listing_id] = listing

    return page_listings


# ============================================================
# MAIN SCRAPER
# ============================================================


async def main():
    listings = load_existing_data()
    pages_visited = 0

    browser = await launch_async(headless=HEADLESS)

    try:
        context = await browser.new_context(
            locale="hy-AM"
        )

        page = await context.new_page()

        page.set_default_navigation_timeout(
            NAVIGATION_TIMEOUT_MS
        )

        for page_number in range(1, MAX_PAGES + 1):

            if len(listings) >= TARGET_LISTINGS:
                print("\nTarget reached!")
                break

            current_url = get_page_url(page_number)

            print("\n" + "=" * 55)
            print(f"Opening page {page_number}: {current_url}")

            try:
                response = await page.goto(
                    current_url,
                    wait_until="domcontentloaded"
                )

            except PlaywrightTimeoutError:
                print("Navigation timed out. Stopping.")
                break

            if response and response.status >= 400:
                print(
                    f"HTTP error: {response.status}. "
                    "Stopping collection."
                )
                break

            if await check_challenge(page):
                print("Access challenge detected. Stopping.")
                break

            await page.wait_for_timeout(PAGE_DELAY_MS)

            page_listings = await extract_page_listings(page)

            if not page_listings:
                print("No listings found. Stopping.")
                break

            pages_visited += 1
            new_count = 0

            for listing_id, listing in page_listings.items():
                if listing_id not in listings:
                    listings[listing_id] = listing
                    new_count += 1

                if len(listings) >= TARGET_LISTINGS:
                    break

            # Save after every successful page.
            save_csv(listings)

            print(f"Listings on page: {len(page_listings)}")
            print(f"New unique listings: {new_count}")
            print(f"Total unique listings: {len(listings)}")
            print(
                f"Progress: {len(listings)}/{TARGET_LISTINGS}"
            )

            if len(listings) >= TARGET_LISTINGS:
                print("\nTarget reached!")
                break

        print("\n" + "=" * 55)
        print("SCRAPING SUMMARY")
        print("=" * 55)
        print(f"Pages visited: {pages_visited}")
        print(f"Unique listings: {len(listings)}")
        print(f"Target: {TARGET_LISTINGS}")
        print(f"CSV: {OUTPUT_FILE.resolve()}")

    finally:
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())



