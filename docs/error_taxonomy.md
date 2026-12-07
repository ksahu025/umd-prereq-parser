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
- Keegan or Monark independently codes 10 randomly chosen rows without looking at the first coding. Report how many of the 10 got the same category in `docs/agreement.md` or in the report.
- If the same sentence is wrong in several systems, it counts once per system.
- Do not fix the gold file during this. Gold is frozen on Dec 1. A gold problem goes in category 2 and in a list for the report's limitations paragraph.

## Counts

Fill this in from the coded CSV. The report's error table is this one, with the examples.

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
