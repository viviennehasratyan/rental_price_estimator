# Bnakaran.com: site assessment

**Date:** December 2, 2026
**Status:** ONE-TIME collection completed on December 2, 2026 (written permission, see `docs/permissions/bnakaran.md`)

## Access

| Check | Finding |
|---|---|
| robots.txt | Two `User-agent: *` groups (Cloudflare-managed `Allow: /` with `Content-Signal: search=yes, ai-train=no, use=reference`, and the site's own group). Disallowed: `/ajax/`, `/listing/items`, `/listing/sidebar`, `/home/relevant`, `/home/latest`, `/home/popular`, `/request/`, `/changelang`, `/error`, `/assets/`, `/test/`. The groups are merged as RFC 9309 requires (`RobotsRules`) |
| Terms of Service | Not published. Covered by the written permission |
| Operator | Same platform as Estate.am (links to reg.estate.am, info@estate.am, images on pic.estate.am; listing IDs are the same) |
| Login / CAPTCHA | None |

## Structure (verified on saved pages in `tests/fixtures/bnakaran/`)

| Item | Selector / rule |
|---|---|
| Start URL | `/hy/listing?ctype=apartment&deal=lease&city=1` (`lease` = long-term rent; `vacation` = daily rent; `rent` gives an error page), redirects to "Վարձով բնակարաններ Երևանում" |
| Listing cards | `.listings-container .listing-item`, 18 per page; `a.price` shows the LEASE price |
| Pagination | `#infinite-scroll-state` (`data-current-page`, `data-total-pages`); server-rendered pages via `?page=N`. The JavaScript endpoint `/listing/items` is disallowed and not used |
| Size on 2026-12-02 | 5 pages, 58 rental listings; 54 of them have the same ID as a listing in the Estate.am run of the same day |
| Listing ID | URL ends with `-d<ID>` |
| Category, city, district | `#breadcrumbs li`: site > category ("Բնակարան վարձակալություն") > rooms > city > district |
| Rooms, area, floor | `ul.prop-grid li` with icons `ph-door`, `ph-arrows-out`, `ph-buildings` |
| Price on the listing page | `.estate-price-main` is the price of the listing's own category; a flat for sale and rent shows the SALE price there and unlabelled other prices in a popover. The lease price is therefore taken from the search card |
| Personal data | `.agent-widget`, `.cmodal-overlay` and the JSON-LD block (broker name and phone): removed before parsing, never stored |
| Not collected (outside the permission) | title, description, address, bedrooms, bathrooms, amenities, images, coordinates |
| Not available | publication date |
