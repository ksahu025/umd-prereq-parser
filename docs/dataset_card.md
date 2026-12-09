# Dataset card: UMD prerequisite formulas

Counts are for the frozen `gold_v1.jsonl` (December 9, 2026): 539 of 539 sentences labelled.

## Summary

Prerequisite sentences from the University of Maryland undergraduate catalog, each paired with
a formula in our DSL (Section 3 of the report, `src/prereq/prereq.lark`) that a program can check
against a student's transcript. Built for MSML 641 to compare a rule parser with small language
models on turning catalog text into checkable logic.

## Files

| File | Rows | What |
| --- | ---: | --- |
| `data/catalog/courses.jsonl` | 1,447 | every course on 26 department pages: code, dept, title, credits, prereq_text |
| `data/interim/sentences_v0.jsonl` | 1,047 | every prerequisite text, one row per course that has one |
| `data/interim/sentences_v1.jsonl` | 539 | the sampled sentences: id, course, dept, text, bucket, split, annotator, agreement |
| `data/gold/splits.json` | | ids per split, the 4 held out departments, SHA256 of the test ids |
| `data/gold/labels_<name>.jsonl` | | each annotator's accepted labels, with provenance |
| `data/gold/gold_v1.jsonl` | 539 | the merged gold set: sentence fields plus gold, ambiguous, annotator and provenance |
| `data/raw/scrape_log.csv` | 26 | url, status, time and SHA256 of each page fetched |

Raw HTML is in the team Drive folder, not in git.

## Source and collection

All text comes from the approved courses pages of the UMD Academic Catalog
(https://academiccatalog.umd.edu/undergraduate/approved-courses/). On December 6, 2026 we fetched
26 department pages, one request each, at least 2 seconds apart, after checking each URL against
the live `robots.txt`, with a User-Agent naming the project and a contact address. We followed no
links: course code links point into `/search/`, which `robots.txt` disallows. The rules are in
`docs/scrape_policy.md`. No student data, logins or forms were involved; the texts describe
courses, not people.

Departments: CMSC, MATH, STAT, ENEE, PHYS, BMGT, INST, AMSC, BSCI, CHEM, ECON, PSYC, ENES, ENME,
ENAE, ENCE, CHBE, BIOE, ENMA, BCHM, ASTR, AOSC, GEOL, NFSC, KNES and ENST. This is a snapshot of one
day's catalog; prerequisites change between years.

## Composition

A sentence is one distinct prerequisite text, which can hold several grammatical sentences and be
shared by several courses. A shared text is kept once, under its first course in code order.

| Split | Sentences | Easy | Medium | Hard | Departments |
| --- | ---: | ---: | ---: | ---: | ---: |
| Train | 259 | 23 | 108 | 128 | 22 |
| Dev | 80 | 11 | 29 | 40 | 19 |
| Test, seen departments | 120 | 12 | 71 | 37 | 15 |
| Test, held out departments | 80 | 10 | 33 | 37 | 4 |
| Total | 539 | 56 | 241 | 242 | 26 |

The held out departments are CHEM, BIOE, ENAE and ECON, 20 test sentences each and none in train
or dev. Buckets come from keywords, not from reading each sentence (report Section 4), so treat
them as rough.

## Sampling and splits

Each course code is masked to make a template, and at most 5 sentences per template are kept. A
template sits in one split only. Test excludes every template from the five departments the rule
parser was developed on (CMSC, MATH, STAT, ENEE, PHYS) and from its hard case list. With seed 0 and the raw
pages downloaded from Drive, `make data` rebuilds the catalog, the sentence files and the splits exactly from the raw pages,
and CI checks the test ids against the hash in `splits.json`. Report Section 4 has the details and
the leakage checks.

## Labels

Formulas follow the labelling conventions in `docs/schema.md` and report Section 3, and parse
with `prereq.dsl`. Every sentence is labelled: train 259, dev 80, test 200. Labelled by Madhur
(150), Keegan (150), Dhruv (100), Kshitij (89) and Monark (50); 52 rows are flagged ambiguous,
meaning the text supports more than one reading and the formula records one of them.

How they were made: 389 rows started as a draft written by an LLM (Claude): Madhur's 150,
Dhruv's 100, Kshitij's 89 and 50 of Keegan's (`draft_by` is `claude`). One of them, S0078, was
changed after review; the other 388 were accepted as drafted. For Madhur's 150 the review was also
done by Claude (`reviewed_by`); the other drafted rows record no reviewer. The remaining 150 rows,
Keegan's 100 agreement sentences and Monark's 50, were labelled from scratch with no draft.

Agreement: Monark labelled Keegan's 100 agreement sentences a second time, blind and from scratch.
The two labels are logically equivalent on 90 of 100 (95% CI 83 to 94%), 89 of them as identical
strings; the 11 pairs that differ in text are in `docs/agreement_rows.csv`. This measures how
hard the task is for people on sentences no model drafted; it does not recheck the drafted rows.
Monark's second labels are kept apart and never become gold.

## Intended use

Training and evaluating parsers from prerequisite text to formulas, and the course demo
(`app/demo.py`). The formulas are a research artefact, not an eligibility record: a student
should check Testudo or an advisor.

## Known limitations

* 539 sentences from 26 departments of one catalog year, not 600 as planned.
* The DSL drops what it cannot express: grades on "X or higher" ranges, conditions such as "in
  the preceding semester", and the content of free text conditions, which all become one
  `OTHER(MISC)`.
* The 389 drafted labels inherit the drafting model's reading of hard sentences, especially
  semicolon lists, which are folded left to right by rule.
* Some test sentences are one word away from a training sentence after masking (report
  Section 4, Leakage).

## Terms

The sentence text belongs to the University of Maryland. We collected it under the catalog's
`robots.txt` for a non commercial course project and include it so results can be reproduced. We
know of no licence from UMD for redistribution; check UMD's terms before any other use. Our
formulas, code and splits are the team's work.

## Contact

Kshitij Sahu (ksahu@umd.edu), data pipeline; the MSML 641 team, Fall 2026.
