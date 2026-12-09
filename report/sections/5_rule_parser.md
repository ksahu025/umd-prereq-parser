## 5 Rule-based parser

The rule-based parser is system 1 in our comparison. It reads a prerequisite sentence and writes a formula in the same DSL the models produce, so all four systems are scored the same way. It is written by hand in Python, uses no learned components, and never raises: it returns a formula that passes the DSL's validity check, or nothing.

**Development data.** We developed the rules on 232 prerequisite sentences from the undergraduate approved-courses pages of the UMD Academic Catalog for CMSC, MATH, STAT, ENEE and PHYS (270 courses). Our collector fetched each page once, after checking `robots.txt`, with a two-second delay between requests. The data pipeline in Section 4 fetched these departments again for the main sample. The rules were written before the splits existed. The sampler then kept all five development departments, and every template in our development data, out of the test set, so no test sentence was seen while we wrote `rules_v1`. The dev split is not clean in the same way: 55 of its 80 sentences share a template with our development data, so the rule parser's dev scores are optimistic. Only test scores should be compared across systems.

**Normalization and tokens.** Course codes are separate links on the catalog page, so extracted text reads "( MATH240 , MATH341 )". A normalization step restores catalog spacing. The tokenizer then labels each piece of the sentence: course codes, grades, counts, levels, connectives and brackets. It also recognizes whole phrases as single tokens, such as "permission of CMNS-Computer Science department", "must have completed or be concurrently enrolled in", and exam and program conditions. It tolerates catalog typos such as "a minimum grade C- from", with no "of".

**Rules.** Twenty-four rules turn tokens into a formula. They fall into five groups.

| Group | Rules | What they do |
| --- | --- | --- |
| Structure | R1 to R6 | Split clauses at semicolons and sentence breaks and combine them left to right; resolve comma lists; let OR bind loosest; treat "either X or Y" and brackets as single operands |
| Context | R7 to R9 | Carry a minimum grade or a concurrent-enrollment phrase onto the courses that follow it, or a trailing "with a C- or better" back onto the courses before it |
| Counts and ranges | R10 to R13, R22 | "1 course ... from (...)" lists, "one of the following", level wildcards such as "two 400-level MATH courses", "MATH115 or higher", and "any one of these courses", which refers back to the last list |
| Non-course conditions | R14 to R18 | Department or instructor permission, standing, program membership, exam scores and math placement |
| Free text | R19 to R21, R23, R24 | Unrecognized stretches become OTHER(MISC); "students who ... may contact" clauses become alternatives, not requirements; exclusion brackets are skipped; "or equivalent" attaches only to the course before it |

Clauses separated by semicolons are combined left to right, following the labelling guideline in Section 3, so "A; or B; and C" means (A or B) and C.

**Coverage on development data.** No gold labels existed when the rules were written, so these are coverage figures, not accuracy. All 232 sentences produce a valid formula, and so do all 80 dev and 200 test sentences in the official splits. 46 of the 232 development sentences (19.8%) contain OTHER(MISC) for some part. A full run takes about 0.03 seconds on a laptop. The parser took about 3 hours to build and has 48 unit tests.

**What it gives up on.** We read every output containing OTHER(MISC) and all 40 hard cases, and logged 24 failures in four groups.

1. *Conditions the DSL cannot express.* "Completion of all lower-division technical courses in the EE curriculum" appears in 15 ENEE sentences and becomes OTHER(MISC). So do "familiarity with MATLAB" and "one year of college preparatory algebra".
2. *Pattern gaps.* "Admission to M.A. or M.Ed." should be a program condition, and "should contact the instructors to request permission" should be instructor permission. Both fall through to OTHER(MISC). No development sentence states a class standing, so that rule is untested on real text.
3. *Clause scope.* The left-to-right reading is wrong for some sentences. For ENEE301, "C- in MATH140; and ... ENEE140 or CMSC131; or a score of 5 on the A Java AP exam" becomes (MATH140 and ENEE140 or CMSC131) or exam, so an AP score alone satisfies it. The department most likely means the exam to replace the programming course only. ENEE150 has the same problem with department permission.
4. *Information the DSL drops.* "Two 400-level MATH courses (not including MATH461 ...)" becomes a plain 400-level range, which also accepts MATH461, and the grade on a range is lost.

**One later fix.** `rules_v1` is the version we scored first, and Table 3 reports it as the baseline. After the test results existed, reading its errors (Section 9) showed one bug: an article in front of the grade letter, as in "minimum grade of a C-" or "minimum of a C-", was read as the letter A. `rules_v2` skips the article in those two patterns and is otherwise identical. Of the 539 labelled sentences it changes four. It has its own row in Table 3, because we made it after the test errors had been read.

The full rule table and failure list are in `docs/baseline_notes.md`.
