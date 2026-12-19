# Estate.am: site assessment

**Date:** December 2, 2026
**Status:** ONE-TIME collection completed on December 2, 2026. Further runs need renewed written permission (see `docs/permissions/estate.md`)

## Access

| Check | Finding |
|---|---|
| robots.txt | Cloudflare-managed; `User-agent: *` allows `/`; `Content-Signal: search=yes, ai-train=no, use=reference` |
| Terms of Service | Not linked publicly. Listing pages carry a copyright notice. Covered by the written permission. |
| Operator | «ԿԵՏ ԷՅ ԷՄ» ՍՊԸ, which also runs Bnakaran.com (not covered by the permission) |
| Login / CAPTCHA | None on listing pages. Normal pages load Cloudflare's `challenge-platform` script; this is not a challenge. |

## Structure (verified on saved pages in `tests/fixtures/estate/`)

| Item | Selector / rule |
|---|---|
| Start URL | `/am/listing/link?contract=rent&type=1&cities=1`, redirects to "Վարձով բնակարաններ Երևանում" |
| Listing cards | `#listing .body.list .item a.img[href]`, 20 per page |
| Sale listings mixed in | About 3 per page; skipped (slug without `վարձ`) |
| Pagination | `.paging a.next`; stop when the current page equals `.paging a.last` (the last page still links to a next page) |
| Size on 2026-12-02 | 4 pages, about 65 to 70 rental listings |
| Listing ID | URL ends with `-d<ID>`; page shows `Կոդ` `<ID>` |
| Title, date | `h1`, `.date` (relative "Այսօր" or "01 Դեկտեմբեր 2026", kept as displayed) |
| Address, rooms, area, floor | `.details .addr`, `.rooms`, `.ruler`, `.floor` |
| Price | `.price-w`: "Վարձակալություն - 340,000 Դ/ամիս" (transaction type, amount, currency mark, period), or "Վարձակալություն - պայման." (price by agreement, no amount; 5 of 67 listings) |
| District, city, category | Breadcrumb `div.w.cfix a.bullet`: category > city > district |
| Attributes | `.body.features` "Label: value" items; "-" means not provided |
| Amenities | Ticked items (`li.active`) in "Ծառայություններ" and "Կոմունալ հարմարություններ" |
| Images | `.hs-gallery a.photo img[src]` (thumbnails) |
| Personal data | `.contacts` (owner name and phones): removed before parsing, never stored |
| Not available | `status`, `latitude`, `longitude` |
