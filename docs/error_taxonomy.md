# Error taxonomy

Owner: Madhur. We code at least 30 wrong predictions from the test set, spread over all four systems, and the report's error analysis (section 9) is built from this file. Do this after all predictions are in on Saturday, Dec 5, and before the draft is due on Tuesday, Dec 8.

## Getting the sample

For each system, take its best run: the largest training size, seed 0 (the one run for `regex`; N = 259 for `fewshot`, `lora` and `lora_cd`). Then list ten random errors from each:

```bash
python -m prereq.eval.errors \
  --pred experiments/preds/regex__rules_v1__n0__s0__test.jsonl \
         experiments/preds/fewshot__qwen2.5-coder-1.5b__n259__s0__test.jsonl \
         experiments/preds/lora__qwen2.5-coder-1.5b__n259__s0__test.jsonl \
         experiments/preds/lora_cd__qwen2.5-coder-1.5b__n259__s0__test.jsonl \
  --gold data/gold/gold_v1.jsonl --split test --universe data/catalog/courses.jsonl \
  --per-file 10 --seed 0 --out experiments/results/errors.csv
```

The file names above are examples. Use the real ones. If a system makes fewer than ten errors, keep all of them. The sample is fixed by `--seed 0`, so nobody picks the errors that suit the story.

The tool fills `tags` by comparing the two formulas. Open the CSV and fill `category` and `note` by hand, one row at a time, with the sentence next to the gold and predicted formulas.

## Categories

Code each error with the first category below that fits. Write any other category that also applies in `note`.

| # | Category | What it means | Tags that suggest it |
| --- | --- | --- | --- |
| 1 | Invalid output | The prediction does not parse. Note whether it is cut off, has unbalanced brackets, uses a node we do not have, or is plain text. | `invalid`, `missing` |
| 2 | Gold problem | The prediction is a fair reading and the gold label is wrong or the sentence is genuinely ambiguous. Not a model error. List the sentence for Keegan. | none, judged by hand |
| 3 | Scope | The right courses and conditions, grouped wrongly. Most often a semicolon-joined sentence where the AND/OR precedence went the wrong way. | `structure` |
| 4 | Missing or extra course | A course was dropped, added or invented. Note which, and whether an invented code exists in the catalog. | `missing_course`, `extra_course` |
| 5 | Grade | The minimum grade is missing, added or different. | `grade_dropped`, `grade_added`, `grade_changed` |
| 6 | Concurrent | Concurrent enrollment was missed or invented. | `concurrent_mismatch` |
| 7 | Count or range | The `n` in `NOF` is wrong, or a `WILD` range has the wrong department or level bounds. | `nof_count`, `wild_mismatch` |
| 8 | Non-course condition | A permission, standing, exam or program condition is missing, extra or has the wrong label. | `label_missing`, `label_extra` |
| 9 | Other | Anything else. If this passes 10% of the sample, split it. | `undecided`, none |

`undecided` means the equivalence check timed out or needed a course list. Look at those by hand and recode them into one of the categories above.

## Rules

- One primary category per error. The tags are only a head start, and a row with three tags still gets one category.
- Keegan or Monark independently codes 10 randomly chosen rows without looking at the first coding. Report how many of the 10 got the same category in `docs/agreement.md` or in the report. The ten rows are in `docs/error_coding/second_coder/sample.csv`, with instructions in the README beside it.
- If the same sentence is wrong in several systems, it counts once per system.
- Do not fix the gold file during this. Gold is frozen on Dec 1. A gold problem goes in category 2 and in a list for the report's limitations paragraph.

## Draft coding of the rule parser

`docs/error_coding/regex__rules_v1.csv` has all 30 of the rule parser's test errors coded, each with a note. It was drafted before the other systems' predictions existed. The ten rows in the protocol sample (`--per-file 10 --seed 0`, redrawn after the gold freeze) have `in_sample` set to 1; the rest are extra. Nobody has reviewed it yet, and the `coded_by` column says so. The second-coder check on ten rows is still to do.

The 30 split as 17 in category 8, 4 in scope, 3 each in course and grade, 1 gold problem, and 1 each in concurrent and range. Three patterns are behind most of them.

- Eleven are permission or program clauses that no pattern matches. The permission pattern needs the word "department" or "instructor" in the clause, and the program pattern covers only "must be in" and "must have admission into".
- Nine come from one phrase family, "completed with a minimum grade of C- or be concurrently enrolled in". It leaves a stray OTHER(MISC) or loses CONC (S0011, S0069, S0177, S0275, S0284, S0317, S0465, S0480, S0513).
- Three come from one bug in two patterns: the article in "minimum grade of a C-" (S0029, S0261) and in "minimum of a C-" (S0524) is read as the letter A, so the grade becomes A. `parse_rules("Minimum grade of a C- in MATH140")` gives `COURSE(MATH140,A)`. One labelled train sentence has both (S0142). Because it was found by reading test errors, the fix is a separate version, `rules_v2`, reported next to `rules_v1` and not in its place (see `docs/baseline_notes.md` and Section 9). Section 5 says no test sentence guided `rules_v1`.

The one gold problem is S0456, where the gold groups "CHEM237 or both CHEM231 and CHEM232" against the "OR binds loosest" convention and is not flagged. Keegan checked it and kept it, consistent with S0349. S0078 was the second one: when gold was frozen it was relabelled as (BSCI330 or BSCI331) and BSCI332, which is what the rule parser outputs, so the parser's test score went from 84.5% to 85.0% (169 to 170 of 200) and it is no longer an error. That relabel was made after seeing the parser's output, so Section 9 should say so.

## Draft coding of the learned systems

`docs/error_coding/fewshot__qwen2.5-coder-1.5b.csv`, `lora__qwen2.5-coder-1.5b.csv` and `lora_cd__qwen2.5-coder-1.5b.csv` hold the ten protocol rows for each learned system, all with `in_sample` set to 1. They come from the main model's N = 259, seed 0 runs (88, 29 and 29 errors in all) and were drawn with the four-file command above, which gives the same rows as drawing each file alone. Claude drafted the coding, so `coded_by` says nobody has reviewed it. Where a row fits two categories it has the first one, as the rules say: a dropped course puts a row in 4 even when the grouping is also wrong, because scope means the right courses and conditions, and a row with an extra OTHER(MISC) and an added grade is 5, not 3. The report's Table 5 is built from these files and the rule parser's with `error_counts`. Seed 0 is the best of the three seeds for LoRA and the grammar, so these rows describe the most favourable run.

## Counts

Fill this in from the coded CSV with `python -m prereq.eval.error_counts --csv <coded csv> --sample-only`, which prints this table's rows and columns. The report's error table is this one, with the examples. To check a second coder against the first, add `--second <their csv>`; it reports how many rows got the same category.

| Category | regex | fewshot | lora | lora_cd | Total |
| --- | --- | --- | --- | --- | --- |
| 1 Invalid output | | | | | |
| 2 Gold problem | | | | | |
| 3 Scope | | | | | |
| 4 Missing or extra course | | | | | |
| 5 Grade | | | | | |
| 6 Concurrent | | | | | |
| 7 Count or range | | | | | |
| 8 Non-course condition | | | | | |
| 9 Other | | | | | |
| Total coded | | | | | |

## Examples for the report

For each category with at least two errors, pick one that is clear and short. Copy the sentence, the gold formula and the prediction exactly, and say which system made it.

| Category | Sentence | Gold | Prediction | System |
| --- | --- | --- | --- | --- |
| | | | | |

## What to say about it

Three questions the section has to answer, with the counts. Which categories does the rule parser fail on that the model does not, and the reverse? Does grammar-constrained decoding remove the invalid outputs, and does it change anything else? Which errors do all four systems make on the same sentences, and what does that say about the sentences?
