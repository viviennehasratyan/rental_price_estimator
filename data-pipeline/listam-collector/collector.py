
import asyncio
import csv
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from playwright.async_api import async_playwright


OUTPUT_FILE = Path("output/listam_apartments.csv")
CATEGORY_URL = "https://www.list.am/category/56"


def parse_listing(href, text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]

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
        "rooms": int(rooms_match.group(1)) if rooms_match else None,
        "area_sqm": (
            float(area_match.group(1).replace(",", "."))
            if area_match else None
        ),
        "floor": int(floor_match.group(1)) if floor_match else None,
        "total_floors": int(floor_match.group(2)) if floor_match else None,
        "location_text": lines[-1],
        "listing_url": clean_url,
        "raw_text": text,
    }


async def main():
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=False)
        page = await browser.new_page()

        print("Opening List.am...")

        await page.goto(
            CATEGORY_URL,
            wait_until="domcontentloaded",
            timeout=60000,
        )

        title = await page.title()

        challenge = await page.locator(
            "#challenge-error-text"
        ).count()

        if "Just a moment" in title or challenge > 0:
            print("Access challenge detected. Stopping.")
            await browser.close()
            return

        print("Page:", title)

        links = await page.locator(
            'a[href*="/item/"]'
        ).evaluate_all("""
            elements => elements.map(a => ({
                href: a.href,
                text: a.innerText.trim()
            }))
        """)

        listings = {}

        for link in links:
            listing = parse_listing(
                link["href"],
                link["text"]
            )

            if listing:
                listings[listing["external_id"]] = listing

        OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

        if listings:
            with OUTPUT_FILE.open(
                "w",
                newline="",
                encoding="utf-8-sig"
            ) as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=list(next(iter(listings.values())).keys())
                )
                writer.writeheader()
                writer.writerows(listings.values())

        print(f"Extracted unique listing IDs: {len(listings)}")
        print(f"CSV saved to: {OUTPUT_FILE}")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
