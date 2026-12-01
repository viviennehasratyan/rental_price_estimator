import json
import requests
from bs4 import BeautifulSoup
from pathlib import Path
from datetime import datetime, timezone

# Replace with a listing URL from a source that permits scraping.
URL = "https://www.list.am/item/995391281?ld_src=4&ld_pos=3&ld_layout=2&ld_pv=5d3cb9e34cb9a75e"

HEADERS = {
    "User-Agent": "EducationalRentalResearch/1.0"
}

def scrape_sample(url):
    response = requests.get(
        url,
        headers=HEADERS,
        timeout=15
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    # These selectors are examples.
    # They must be adapted to the website's HTML.
    sample = {
        "source": url.split("/")[2],
        "listing_url": url,
        "title": (
            soup.select_one("h1").get_text(" ", strip=True)
            if soup.select_one("h1") else None
        ),
        "price": None,
        "area_sqm": None,
        "rooms": None,
        "address": None,
        "description": None,
        "scraped_at": datetime.now(timezone.utc).isoformat()
    }

    # Save the original page text for inspection.
    description = soup.select_one(".description")
    if description:
        sample["description"] = description.get_text(" ", strip=True)

    output_dir = Path("samples")
    output_dir.mkdir(exist_ok=True)

    output_file = output_dir / "sample_listing.json"

    with output_file.open("w", encoding="utf-8") as file:
        json.dump(sample, file, ensure_ascii=False, indent=4)

    print(json.dumps(sample, ensure_ascii=False, indent=4))
    print(f"\nSaved to {output_file}")


if __name__ == "__main__":
    scrape_sample(URL)

