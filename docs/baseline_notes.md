# Rule-based baseline: notes

Owner: Monark. System 1 in the comparison (`system = regex`, `model = rules_v1`).

## What it is

A hand-written parser that turns a UMD prerequisite sentence into a formula in our DSL. It has three parts, all in `src/prereq/baseline/`:

| File | Job |
| --- | --- |
| `collect.py` | Fetches catalog pages once and extracts the `Prerequisite:` sentences |
| `tokenize.py` | Labels the pieces of a sentence: course codes, grades, counts, connectives, and whole phrases such as "permission of ... department" |
| `rules.py` | Applies rules R1 to R24 to the tokens and writes a canonical formula |
| `run.py` | Writes a predictions file in the format the scorer reads |

`parse_rules(text)` never raises on any text. It returns `None` only if nothing parses, and every output is checked with `dsl.is_valid` before it is returned. The optional `version` argument (`rules_v1`, the default, or `rules_v2`) is the one thing it refuses: an unknown version raises `ValueError`.

## Development data

- Source: the UMD Academic Catalog, undergraduate approved-courses pages for CMSC, MATH, STAT, ENEE and PHYS.
- Fetched once by this collector on Dec 5, 2026 (Kshitij's pipeline fetched the same five departments again on Dec 6 for the main sample). The collector reads `robots.txt` first, waits 2 seconds between requests, sends a User-Agent naming the project, and caches the raw HTML so no page is downloaded twice. Raw pages live in `data/raw/` and are not in git.
- 270 courses, 232 prerequisite sentences.
- `data/interim/hard_cases.jsonl`: 40 hard sentences (nesting, count lists, level wildcards, exams, free text). Cross-listed courses repeat the same sentence (ENEE456, CMSC456 and MATH456 are identical), so there are fewer than 40 distinct texts.

### Fairness check

The handoff says the baseline may be tuned on the training pool and must never see the test set. The rules were written before `splits.json` existed, on the catalog sentences above. Kshitij's sampler then kept all five departments, and every template in this development data, out of the test set (splits-v1, test hash `d52a0747a54a`). So the overlap between development data and test is zero.

The dev split is not clean in the same way: 55 of its 80 sentences share a template with the development data. Rule-parser scores on dev will be optimistic. Compare systems on test only.

## Rules

Fire counts are the number of the 232 dev sentences where the rule fired.

| Id | What it does | Example | Fires |
| --- | --- | --- | --- |
| R1 | Split on top-level semicolons and fold clauses left to right, using each clause's leading "and" or "or" (default AND) | "A; or B; and C" gives AND(OR(A, B), C) | 137 |
| R2 | A period before a capital letter starts a new clause | "...department. Or must be in..." | 15 |
| R3 | A bare comma takes the type of the next "and"/"or" in the clause | "A, B, or C" gives OR(A, B, C) | 78 |
| R4 | When "and" and "or" mix without commas, OR binds loosest | "A and B or C" gives OR(AND(A, B), C) | 4 |
| R5 | "either X or Y" is one OR operand | "BSCI180 or (BSCI161 and BSCI171)" | 2 |
| R6 | A parenthesized group is parsed as a full sentence | "(MATH131 or MATH136)" | 19 |
| R7 | "Minimum grade of C- in ..." applies to every later course in the clause | "Minimum grade of C- in CMSC330 and CMSC351" | 92 |
| R8 | A trailing "with a C- or better" applies to the ungraded courses before it | "MATH107, MATH113, or MATH115 with a C- or better" | 1 |
| R9 | "must have completed or be concurrently enrolled in" marks later courses CONC | "...concurrently enrolled in STAT401 or STAT420" | 11 |
| R10 | Count lists: "1 course with a minimum grade of C- from (...)" | gives OR(...) for 1, NOF(n, ...) for more | 58 |
| R11 | Count lists without parentheses, introduced by "one of the following" | "one of the following: PHYS360, ..., or ENEE491" | 5 |
| R12 | Level wildcards | "two 400-level MATH courses" gives NOF(2, WILD(MATH,400,499)) | 6 |
| R13 | "COURSE or higher" | "MATH115 or higher" gives WILD(MATH,115,999) | 1 |
| R14 | Department or instructor permission | "permission of CMNS-Computer Science department" | 71 |
| R15 | Class standing | "junior standing" | 0 |
| R16 | Program membership | "must be in the (Computer Science (Doctoral), ...) program" | 15 |
| R17 | Exam scores and placement exams | "a score of 5 on the A Java AP exam" | 5 |
| R18 | "math eligibility" clauses are placement conditions | "Must have math eligibility of MATH115 or higher" | 8 |
| R19 | A stretch with no recognized pieces becomes OTHER(MISC) | "or equivalent programming experience" | 23 |
| R20 | "all ... courses" conditions become one OTHER(MISC) | "completion of all lower-division technical courses" | 20 |
| R21 | Advisory clauses ("students who ... may contact ...") join with OR and contribute only permission or OTHER(MISC) | STAT430, STAT426, STAT400 | 9 |
| R22 | "one of these courses" refers back to the last count list | ENEE456 | 3 |
| R23 | Exclusion groups such as "(not to include MATH461 ...)" are skipped | MATH436 | 2 |
| R24 | "or equivalent" binds only to the operand on its left | "MATH141 and MATH240 or equivalent" | 5 |

## Results on the dev sentences

No gold labels exist yet, so these are coverage numbers, not accuracy.

- Valid formula on all 232 of 232 sentences. No `None` outputs.
- 46 of 232 outputs (19.8%) contain `OTHER(MISC)`. Most are conditions the DSL cannot express (see causes 1 and 4 below).
- A full run takes about 0.03 seconds on a laptop.
- 48 tests pass across `tests/test_tokenize.py`, `tests/test_rules.py` and `tests/test_run.py`.

### Official predictions

Run on splits-v1 with `run.py`, no changes to the rules after the splits existed:

| File | Rows | Valid | None |
| --- | --- | --- | --- |
| `experiments/preds/regex__rules_v1__n0__s0__dev.jsonl` | 80 | 80 | 0 |
| `experiments/preds/regex__rules_v1__n0__s0__test.jsonl` | 200 | 200 | 0 |

## Known failures, by cause

Found by reading every output that contains `OTHER(MISC)` and all 40 hard cases by hand.

### 1. Conditions the DSL cannot express (kept as OTHER(MISC) by design)

| # | Sentence (excerpt) | Output for that part |
| --- | --- | --- |
| 1 | ENEE420 and 14 other ENEE sentences: "completion of all lower-division technical courses in the EE curriculum" | OTHER(MISC) |
| 2 | ENEE486 and four other ENEE sentences: "a minimum grade of regular (letter) C- in all required 200-level ENEE courses" | OTHER(MISC) |
| 3 | ENEE488: "all lower-division EE or CP tech electives" | OTHER(MISC) |
| 4 | "familiarity with basic programming, languages (e.g., Python)" | OTHER(MISC) |
| 5 | "familiarity with MATLAB is required" | OTHER(MISC) |
| 6 | "Must have completed one year of college preparatory algebra" | OTHER(MISC) |
| 7 | Two MATH courses: "Must have learning proposal approved by the CMNS Mathematics Department" | OTHER(MISC) |
| 8 | PHYS375: "or another acceptable computer programming course with approval from the Physics Department" | OTHER(MISC) inside the OR |
| 9 | PHYS273, PHYS313, PHYS467 and one ENEE sentence: "or equivalent" | OR(course, OTHER(MISC)) |

### 2. Pattern gaps (fixable with more rules)

| # | Sentence (excerpt) | Output | Better output |
| --- | --- | --- | --- |
| 10 | "Must have admission to M.A. or M.Ed. with concentration in Mathematics Education" | OTHER(MISC) | OTHER(PROGRAM). R16 only knows "must be in ... program" |
| 11 | "permission will be granted only to incoming freshmen" | OTHER(MISC), ANDed as a requirement | STANDING(FRESH), or dropped as a restriction |
| 12 | "permission will be granted only to current freshmen" | same as 11 | same as 11 |
| 13 | PHYS476: "should contact the instructors to request permission" | OTHER(MISC) | PERMISSION(INSTR). R14 needs "permission of" |
| 14 | No dev sentence says "junior standing" or similar | R15 never fires | untested on real text |

### 3. Clause scope under the left-to-right reading

R1 follows the agreed guideline: semicolon clauses combine left to right. On some sentences that reading is probably not what the department meant.

| # | Sentence (excerpt) | Output | Likely intended |
| --- | --- | --- | --- |
| 15 | ENEE301: "C- in MATH140; and ... ENEE140 or CMSC131; or a score of 5 on the A Java AP exam; or ..." | OR(AND(MATH140, ...), OTHER(EXAM)): an exam alone satisfies it | AND(MATH140, OR(ENEE140, CMSC131, exams)) |
| 16 | ENEE150: "Permission of ... department. And ENEE140 or CMSC131; or score of 5 on the A Java AP exam; ..." | OR(AND(PERMISSION(DEPT), ...), OTHER(EXAM)): an exam skips the permission | AND(PERMISSION(DEPT), OR(ENEE140, CMSC131, exams)) |
| 17 | CMSC132: "C- in CMSC131; or ... AP exam; or ... placement exam; and C- in MATH140" | AND(MATH140, OR(CMSC131, exams)) | correct under the guideline; should be flagged `ambiguous` in gold |

### 4. Information the DSL drops

| # | Sentence (excerpt) | What is lost |
| --- | --- | --- |
| 18 | MATH436: "two 400-level MATH courses ... (not including MATH461, and 480's)" | The exclusion. WILD(MATH,400,499) also accepts MATH461 |
| 19 | A MATH course: "one 400-level MATH course (not to include MATH461, 478, and 480's)" | Same as 18 |
| 20 | MATH436: "two 400-level MATH courses with a minimum grade of C-" | The grade. WILD has no grade field |
| 21 | STAT430: "students who ... have taken a statistics course may contact the math department" | The advisory clause becomes OTHER(MISC). Courses named inside advisory clauses are not requirements, so R21 ignores them on purpose |

### 5. Text quality

| # | Sentence (excerpt) | Note |
| --- | --- | --- |
| 22 | MATH420: "1 course with a minimum grade C- from ..." | Catalog typo (no "of"). The tokenizer accepts it |
| 23 | Course codes are separate links on the page, so raw text reads "( MATH240 , MATH341 )" | `textnorm.clean_text` fixes the spacing before tokenizing |
| 24 | ENEE456, CMSC456, MATH456 share one sentence | Cross-listing creates exact duplicates. The template rule in `sample.py` should keep them in one split |

## rules_v2: one bug fixed after the test errors were read

`rules_v1` above is the version scored first and reported as the baseline. While coding its test errors (Section 9 of the report) we found that an article in front of the grade letter was read as the letter A: "minimum grade of a C-" gave grade A, and so did "minimum of a C-". `rules_v2` makes the two grade patterns in `tokenize.py` skip a lowercase "a" or "an" there (`_GRADE_RE_V2`, `_LEADING_MINIMUM_RE_V2`). Nothing else differs. A capital A is still a grade, so "grade of A" parses as before.

| Check | Result |
| --- | --- |
| Labelled sentences (train, dev, test) whose output changes | 4 of 539: S0029, S0261, S0524 (test) and S0142 (train) |
| Sentences with "grade of" or "minimum of" followed by "a" or "an" and a grade letter | the same four |
| Test equivalence | 173 of 200 = 86.5% (81.1, 90.6), against 170 = 85.0% for `rules_v1` |
| Test sentences that change from right to wrong | none |
| Dev predictions that change | none |

`tests/test_rules.py` pins both behaviours: `rules_v1` keeps the bug, so its predictions stay reproducible, and each committed prediction file must match a fresh parse. `rules_v2` adds 37 tests (85 across `test_tokenize.py`, `test_rules.py` and `test_run.py`, up from 48).

| File | Rows | Valid | None |
| --- | --- | --- | --- |
| `experiments/preds/regex__rules_v2__n0__s0__dev.jsonl` | 80 | 80 | 0 |
| `experiments/preds/regex__rules_v2__n0__s0__test.jsonl` | 200 | 200 | 0 |

It is reported in its own row of Table 3 because it was made after the test errors had been read, so its extra 1.5 points are not an estimate for new text. The other gaps listed below were left alone for the same reason. `make eval` leaves `rules_v2` out of the learning-curve figure (`--hide rules_v2`) because the two dashed lines would sit 1.5 points apart.

## How to run

Predictions for a split, once `sentences_v1.jsonl` and `splits.json` exist:

```
python -m prereq.baseline.run --data data/interim/sentences_v1.jsonl --splits data/gold/splits.json --split test
```

This writes `experiments/preds/regex__rules_v1__n0__s0__test.jsonl`. Use `--split dev` for the dev file. Add `--version rules_v2` for the fixed parser; it writes `regex__rules_v2__...` and leaves the `rules_v1` files alone. The script prints counts only, never sentence text.

Inspect the rules on any sentence file:

```
python -m prereq.baseline.rules --file data/interim/hard_cases.jsonl --n 10
python -m prereq.baseline.rules --file PATH --quiet
python -m prereq.baseline.rules --file PATH --show misc
```

## Hours log

| Date | Hours | Work |
| --- | --- | --- |
| Dec 5, 2026 | 3.0 | Catalog collector, tokenizer, rules R1 to R24, run script, tests, these notes |
| Total | 3.0 | |

## Still open

- `rules-v1` tag on the commit that produced the official predictions.
- My 50 gold labels (39 train, 11 dev) and the blind second labelling of Keegan's 100 agreement rows (76 train, 24 dev). Both will be written from scratch, with no drafts, so the baseline is never used to make gold.
