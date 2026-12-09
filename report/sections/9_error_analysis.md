## 9 Error analysis

This section covers the rule parser on the 200 test sentences. It gets 170 right (85.0%, 95% interval 79.4 to 89.3), which leaves 30 errors. We coded all 30, not the ten per system the protocol asks for, giving each one category: the first in Table 5 that fits. The first coding was drafted by an LLM (Claude) before any learned system had predictions. [TBD: who reviewed it, how many rows changed, and how many of ten rows a second coder put in the same category.] [TBD after the runs: the same coding for few-shot prompting, LoRA and LoRA with a grammar, ten errors each from the N = 259, seed 0 run, drawn with `prereq.eval.errors --seed 0` so nobody picks the sentences.]

**Table 5.** Errors of the rule parser on the test set by category, with one sentence each. Columns for the learned systems are added after the runs.

| Category | Errors | Example |
| --- | --- | --- |
| 1 Invalid output | 0 | None. Every output parses. |
| 2 Gold problem | 1 | S0456, "... and CHEM237 or both CHEM231 and CHEM232": gold gives the "or both" part its own OR. |
| 3 Scope | 4 | S0427, "MATH120 or MATH140, ENST200, GEOG306 or BIOM301": read as one flat OR. |
| 4 Missing or extra course | 3 | S0472, "completed or be concurrently enrolled in CHEM135 and ... math eligibility of MATH120 or higher": CHEM135 is lost. |
| 5 Grade | 3 | S0261, "minimum grade of a C- in either BSCI160 or BSCI170": the grade comes out as A. |
| 6 Concurrent | 1 | S0317, "completed with a minimum grade of C-, or be concurrently enrolled, in INST341 or INST380": CONC is lost. |
| 7 Count or range | 1 | S0159, "1 course in BCHM": the WILD(BCHM,100,999) is missing. |
| 8 Non-course condition | 17 | S0002, "Permission of CMNS-Entomology (AGNR)": OTHER(MISC), not PERMISSION(DEPT). |
| 9 Other | 0 | None. |

**Where the errors come from.** Finding the courses is not what fails. Over the whole test set the parser's code precision is 99.85% and its recall 99.7%, and in 27 of the 30 errors its course codes match the gold exactly. The trouble is the wording around them. Three patterns cover 23 errors.

Eleven are permission or program clauses no rule recognises. The permission rule wants the word "department" or "instructor", so "permission of BMGT-Robert H. Smith School of Business" and "permission of student's advisor" become OTHER(MISC), and the program rule knows "must be in" but not "accepted into".

Nine come from one phrase, "completed with a minimum grade of C- or be concurrently enrolled in". In seven the courses, grades and CONC flags are right and the only damage is an extra OTHER(MISC). That still counts as an error, since an OR with a free OTHER(MISC) branch admits a student who never took the course. In the other two the parser drops the grade (S0513) or the CONC flag (S0317).

Three are one bug: the grade pattern reads the article in "minimum grade of a C-" as the letter A (S0029, S0261, S0524). One training sentence, S0142, has it too.

The other seven share no cause. In S0460 and S0472 a course next to a math-eligibility clause is dropped and only OTHER(EXAM) is left. S0406 turns "ECON400-499 course range" into the single course ECON400, which is not in the catalog.

**What we did not change.** We did not edit the rules after seeing the test errors. `rules_v1` is the version scored in Table 3, and the "a C-" bug is still in it. [TBD if a fixed parser is run: report it as its own row next to `rules_v1`.]

**Labels.** One test label changed after we had seen the parser's output. S0078, "Minimum grade of C- in either BSCI330 or BSCI331 and BSCI332", was relabelled when gold was frozen to (BSCI330 or BSCI331) and BSCI332, which is what the parser writes. Under the old label it was an error and the score was 84.5% (78.8 to 88.9). The sentence is flagged ambiguous, and the change helps the baseline by one sentence. The other gold problem, S0456, we checked and kept, consistent with S0349. People trip on the same constructions: of the 10 disagreements among the 100 sentences labelled twice, 6 are about how far an alternative reaches (`docs/agreement_rows.csv`, Section 3).
