# Permissions

Guideline section 2: a website may be scraped only when its Terms of Service allow
automated collection, or when the site operator has given written permission.

For each source that needs permission, add `<source>.md` here with:

- who gave the permission (name, role, organisation) and the date
- the exact conditions (pages, request rate, hours, allowed use of the data)
- a copy of the email or a link to where it is stored

Only after that file exists may the adapter's `access_approved` be set to `True`,
with `access_reference` pointing to the file.

## One-time permissions

A one-time permission allows ONE automated collection, never a recurring or scheduled one.

- Set `one_time_permission = True` in the adapter. The runner then refuses a run as soon as output
  from an earlier run of that source exists.
- After the collection, set `one_time_collection_done_on` to its date. The runner then refuses
  every run, even with the output folder emptied.
- Never add a one-time source to cron or another scheduler.
- A new collection needs renewed written permission, added to `<source>.md` (the old permission
  stays in the file), before those fields are changed.
- A permission covers only the website it names.

| Source | Status |
|---|---|
| estate | One-time permission granted 2026-12-02; **used** 2026-12-02. Renewed permission needed for any new run (`estate.md`) |
| bnakaran | One-time permission granted 2026-12-02 (Yerevan rentals; rent, district, area, rooms, floor); **used** 2026-12-02 (`bnakaran.md`) |
| myrealty | Permission requested on 2026-12-02. Waiting for an answer. |
