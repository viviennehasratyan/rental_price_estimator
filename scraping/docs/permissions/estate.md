# Permission: estate.am

**Granted by:** Estate.am team («ԿԵՏ ԷՅ ԷՄ» ՍՊԸ), by email to Mikayel
**Date received:** December 2, 2026
**Scope:** estate.am only (Bnakaran.com is not mentioned, so it is not covered; neither is any other website)
**Status:** USED. The one-time collection was completed on December 2, 2026. No further automated
collection is allowed without renewed written permission (see "Renewal" below).

## Conditions

- One-time automated collection of public listing data
- Under the conditions stated in our request email (volume, date, fields, request rate, use in the price model, no raw-data publication, deletion after the project)
- Academic, non-commercial purposes only
- Do not disrupt the normal operation of the site
- Do not collect personal data
- Credit Estate.am as the data source in the project
- They would like to see the final results

## Original text

> Հարգելի՛ Միքայել,
> Շնորհակալություն ենք հայտնում մեզ դիմելու և Estate.am հարթակը Ձեր ուսումնական նախագծում որպես տվյալների աղբյուր դիտարկելու համար։
> Մենք ողջունում ենք ուսանողական և հետազոտական նախաձեռնությունները և համաձայնություն ենք տալիս հրապարակային հայտարարությունների տվյալների մեկանգամյա ավտոմատ հավաքագրմանը՝ Ձեր նամակում նշված պայմանների պահպանմամբ և բացառապես ակադեմիական, ոչ առևտրային նպատակներով։
> Խնդրում ենք ապահովել կայքի բնականոն աշխատանքը, չհավաքագրել անձնական տվյալներ և նախագծում նշել Estate.am-ը որպես տվյալների աղբյուր։
> Ուրախ կլինենք նաև ծանոթանալ Ձեր հետազոտության վերջնական արդյունքներին։
> Մաղթում ենք հաջողություն Ձեր ուսումնական նախագծում։
> Հարգանքով՝
> Estate.am-ի թիմ

Keep the original email (with headers) in the team's shared storage as well.

## How the code enforces "one-time"

- `EstateScraper.one_time_permission = True` and `one_time_collection_done_on = "2026-12-02"`.
- The runner refuses every Estate.am run before any request is sent (exit code 4), whether it is
  started by hand, by cron or by any other scheduler. `python main.py --list-sources` shows
  `NOT APPROVED (one-time permission already used)`.
- For any one-time source, the runner also refuses a run when output from an earlier run exists in
  `output/<source>/`, so a scheduled job can never repeat a one-time collection on a later day.
- Parser fixes are tested offline with the saved pages in `tests/fixtures/estate/`.
  Do not start a live run to verify a fix.

## Renewal

Before any new automated collection from Estate.am:

1. Ask the Estate.am team for renewed written permission, stating the new volume, date, fields and
   request rate.
2. Add the reply below this file's original text (keep this permission and its conditions).
3. Only then update `one_time_collection_done_on` (or `one_time_permission`) in
   `scraper/adapters/estate.py`, in a reviewed commit that names the renewal date.

## Obligations that continue after the run

- Credit Estate.am as the data source in the project. Every exported row carries `source = estate.am`.
- No personal data: the owner block (`.contacts`) is removed before parsing; phone numbers and email
  addresses in titles and descriptions are replaced with `[PHONE]` and `[EMAIL]`.
- Academic, non-commercial use only; no raw-data publication; delete the data after the project.
- Share the final results with the Estate.am team.

## Run of 2026-12-02: compliance record

Taken from `run_summary_estate_2026-12-02.md` and the run's JSONL. The request email that states the
agreed volume, date, fields and request rate is not stored in this repository; compare these facts with
it and keep the email next to the original reply.

| Condition | What the run did |
|---|---|
| Date | 2026-12-02, 12:51:42 to 12:55:56 Asia/Yerevan (254 s), the day the permission was received |
| Volume | 4 search pages and 67 listing pages, plus 1 robots.txt request (robots.txt read once, cached); limits were 500 listings and 5 search pages; pagination ended on its own (`completed`) |
| Scope | Rental listings in Yerevan only: all 67 rows are `Վարձակալություն` / `Վարձով բնակարաններ`; sale listings on the search pages were skipped before any request |
| Request rate | At least 3 s between requests (3 s delay plus up to 1 s jitter). Gaps between listing pages: minimum 3 s, average 3.6 s, so at most about 17 requests per minute. No retries, no failures, no 403/429/CAPTCHA |
| Fields | Public listing data only (35 columns at the time); images kept as URLs, never downloaded |
| Personal data | None stored: no owner names or `tel:` links; no phone numbers or email addresses in titles or descriptions (0 redactions needed). The only phone-like digit runs are inside image-file hashes |
| Repeat runs | None. The code now refuses any further run (see above) |
