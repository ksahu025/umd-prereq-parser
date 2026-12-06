# Scrape policy

Source: https://academiccatalog.umd.edu, undergraduate approved course pages, one page per department:
`https://academiccatalog.umd.edu/undergraduate/approved-courses/<dept>/`

## What robots.txt says

* One group, `User-agent: *`, so the rules apply to us.
* No `Allow` lines and no `Crawl-delay`.
* About 30 `Disallow` paths, including `/search/`, `/archive/`, `/admin/`, `/tmp/`, `/css/`, `/js/`, `/images/`.
* `Sitemap: https://academiccatalog.umd.edu/sitemap.xml`.

`/search/` is disallowed, and every course code link on a department page points there (`/search/?P=CMSC131`).
We never follow those links. Each department page already holds every course's title, credits and
prerequisite text, so we only fetch those pages.

## Rules scrape.py enforces

1. Department pages only, one request per department.
2. `urllib.robotparser` checks every URL against the live robots.txt before fetching. A disallowed URL stops the run.
3. At least 2 seconds between requests.
4. User-Agent: `umd-prereq-parser/0.1 (MSML 641 course project; ksahu@umd.edu)`.
5. Each page is saved once to `data/raw/catalog/<dept>.html`. A page already on disk is never fetched again.
6. Every request is logged to `data/raw/scrape_log.csv` with url, status, time and sha256 of the body.
7. No logins, no forms, no student records.

Raw HTML lives in the shared Drive folder, not in git. The scrape log is committed.

If the catalog ever disallows these pages, stop and use the umd.io API instead.

## What was fetched

Dec 6, 2026, 26 departments, one request each (log: `data/raw/scrape_log.csv`):

* The 12 candidates from the handoff: CMSC, MATH, STAT, ENEE, PHYS, BMGT, INST, AMSC, BSCI, CHEM, ECON, PSYC.
* 14 more: ENES, ENME, ENAE, ENCE, CHBE, BIOE, ENMA, BCHM, ASTR, AOSC, GEOL, NFSC, KNES, ENST.

Why 14 more: the 12 candidates gave 602 sentences, only 373 usable after removing duplicates and
capping each template at 5. The rule baseline was developed on every sentence of CMSC, MATH,
STAT, ENEE and PHYS, so none of their templates may enter test, which left about 177 test
eligible sentences. The extra departments, which the baseline never saw, bring the usable total
to 606 and make a clean 200 sentence test set possible.
