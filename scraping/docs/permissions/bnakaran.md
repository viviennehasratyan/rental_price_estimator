# Permission: bnakaran.com

**Granted by:** Bnakaran.com team ("bnakarancom team"), by email to Mikayel
**Date received:** December 2, 2026
**Scope:** bnakaran.com only; rental apartments in Yerevan (long-term rent, `deal=lease`). Daily rent
(`deal=vacation`), sales, other property types and other cities are not covered. Estate.am has its own,
separate permission (`estate.md`).
**Status:** USED. The one-time collection was completed on December 2, 2026. No further automated
collection is allowed without renewed written permission (see `README.md` in this folder).

## Conditions

- One-time automated collection of the published Yerevan rental-apartment listings
- Use of rent, district, area, number of rooms and floor, for the university project: analysis of the
  Yerevan rental market and a rent-estimation model
- A request rate that does not disturb the normal operation of the site
- Do not collect the names or contact details of the people who posted the listings

## How the code follows them

- Only these fields are collected: `source`, `external_id`, `listing_url`, `scraped_at`,
  `transaction_type` / `property_type` (category as displayed), `rental_period`, `district`, `rooms`,
  `area_value`, `area_unit`, `floor`, `total_floors` and the price fields; `source_specific` holds the
  city and the price source. Titles, descriptions, addresses, bedrooms, bathrooms, images, amenities and
  coordinates are not collected.
- The owner/agent widget, the call and write modals and the JSON-LD block (which names the broker and
  their phone) are removed from each page before anything is read.
- At least 3 s between requests (plus up to 1 s jitter), one request at a time; robots.txt is respected
  (the JavaScript endpoint `/listing/items` is disallowed there, so only the server-rendered `?page=N`
  pages are used).
- One-time: `BnakaranScraper.one_time_permission = True`; after the collection,
  `one_time_collection_done_on` is set and every further run is refused (see `README.md` in this folder).

## Original text

> Հարգելի՛ Միքայել,
> Թույլ ենք տալիս Ձեզ և Ձեր ուսանողական թիմին մեկ անգամ ավտոմատ եղանակով հավաքել Bnakaran.com-ում հրապարակված՝ Երևանում վարձով տրվող բնակարանների հայտարարությունների տվյալները։ Կարող եք օգտագործել վարձավճարը, թաղամասը, մակերեսը, սենյակների քանակը և հարկը՝ Ձեր համալսարանական նախագծի շրջանակում Երևանի վարձակալության շուկան վերլուծելու և վարձավճարի գնահատման մոդել մշակելու համար։
> Խնդրում ենք հավաքագրումը կատարել կայքի բնականոն աշխատանքը չխաթարող հաճախականությամբ և բաց թողնել հայտարարություն տեղադրողների անուններն ու կոնտակտային տվյալները։
> Հարգանքով՝
> bnakarancom team

Keep the original email (with headers) in the team's shared storage as well.

## Requests before the run (page inspection, 2026-12-02)

To build the adapter, 8 pages were fetched by hand, at least 4 s apart: robots.txt (twice), the home
page, one wrong search URL (`deal=rent`, answered with the site's own 503 page), search pages 1 and 2,
and listings 73132 and 122596. Saved copies, with personal data removed, are in
`tests/fixtures/bnakaran/`.

## Run of 2026-12-02: compliance record

From `run_summary_bnakaran_2026-12-02.md` and the developer log.

| Condition | What the run did |
|---|---|
| One-time | One run, 2026-12-02 20:51:54 to 20:55:40 Asia/Yerevan (225 s). The adapter now refuses every further run |
| Scope | Yerevan rental apartments only: 58 listings from the 5 pages of the `deal=lease` search for Yerevan; all 58 rows have city Երևան. 54 have the page category `Բնակարան վարձակալություն`; 4 have `Բնակարան վաճառք` but are listed in the lease search, and their price is the lease price from that search (recorded as a `note:` in `parse_warnings`) |
| Request rate | 64 requests: robots.txt once, 5 search pages, 58 listing pages. Gaps between requests: minimum 3.1 s, average 3.6 s (about 17 per minute), one at a time. No errors, no retries, no blocks |
| Fields | Rent (price fields), district, area, rooms, floor and total floors, plus identity and the category as displayed. Nothing else |
| Personal data | None: no names, no phone numbers (`tel:`, `+374`) and no "անհատ" owner labels anywhere in the output |
