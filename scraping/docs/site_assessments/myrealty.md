# MyRealty.am: site assessment

**Date:** December 2, 2026
**Status:** Blocked. The Terms of Use prohibit automated access; written permission has been requested.

## Access

| Check | Finding |
|---|---|
| robots.txt | `User-agent: *` allows `/`; disallows `/admin/`, `/api/`, `/class/`, `/config/`; no Crawl-delay |
| Terms of Use (`/hy/conditions`) | Users undertake not to access the site with automated programs. Content is declared the site's property; copying or storing it for commercial purposes is prohibited. Data provided by other users may be used only to make a transaction with that user. Placing disproportionate load on the site is prohibited. |
| Official API or feed | None published. `/api/` is disallowed in robots.txt. |
| Login | Not needed to view listings |

## Structure (verified on the homepage only)

- Server-rendered HTML (jQuery and Bootstrap). Listing cards are present in the initial HTML, so `requests` and BeautifulSoup are enough. Playwright is not needed.
- Rental categories: `/hy/vardzakalel/bnakaranner`, `/hy/vardzakalel/norakaruyc`, `/hy/vardzakalel/arandznatun`, `/hy/vardzakalel/komercion-taratsq`
- Listing URL example: `/hy/varcov-bnakaran-norakaruycum/1-senyakanoc/Margaryan+St/Ajapnyak/Yerevan/162595`. The ID is the last path segment.
- Normal pages contain a commented-out reCAPTCHA script, so keyword-based CAPTCHA detection would give false alarms.

## Listing card fields (homepage card, 30 cards checked)

| Guideline column | Card element | Note |
|---|---|---|
| `external_id` | `.item-heart[data-id]`, also `.item-list-id span` ("ID 162595") | |
| `listing_url` | `a.image[href]` | |
| `published_at` | `.item-date` with label `Ավելացված է:` | e.g. `25.11.2026`; `Թարմացված է:` (updated) goes to `source_specific` |
| `transaction_type` | `.item-type span` | `Վարձ` / `Վաճառք` |
| `rental_period` | `.item-price span.show-on-list` | `Ամսական`; other periods not seen |
| `property_type` | `.item-property-type` | `Բնակարան`, `Առանձնատուն`, `Կոմերցիոն` |
| `address` | `.item-address` | One string, e.g. `Մարգարյան փող, Աջափնյակ, Երևան` |
| `district` | Not separate on the card | Inside the address string and the URL (`Ajapnyak`) |
| `rooms` | `.item-rooms span` | Missing on 1 of 30 cards |
| `area_value`, `area_unit` | `.item-sqm span`, `.item-sqm label` | `41`, `Ք.Մ.` |
| `floor`, `total_floors` | `.item-floor span` | `10/10` |
| `price_amount` | `.item-price` text | e.g. `700` |
| `currency` | `.item-price i` class `icon-usd-syb` | Icon only, no text; only USD seen |
| `description` | `.item-short-text-info` | Shortened on the card |
| `image_urls` | `img.thumb-img[data-src]`, `.thumb-gallery__image[data-src]` | Lazy-loaded: `src` is a placeholder |
| Not on the card | `status`, `title`, `bedrooms`, `bathrooms`, `construction_type`, `year_built`, `latitude`, `longitude`, `amenities` | Detail page not inspected |

`.item-who-owns` shows an agency name on the homepage; for private listings it may be a person's name, so it is not collected.

## Not verified

- Category-page layout and pagination
- Listing detail page layout
- Other currency icons, daily rental wording, "price by agreement" wording
