# Rules + LoRA hybrid (exploratory, not in the report tables)

`python -m prereq.eval.hybrid` rebuilds everything here from `experiments/preds` and `gold_v1`.
No GPU and no retraining. Model: Qwen2.5-Coder-1.5B LoRA, N=259, seeds 0/1/2. Rules: `rules_v1`.
Routers were picked on dev (80) and are reported on test (200).

## Agreement on test (seed 0 / 1 / 2)

| | s0 | s1 | s2 |
|---|---|---|---|
| both right | 151 | 144 | 146 |
| only rules right | 19 | 26 | 24 |
| only LoRA right | 20 | 17 | 15 |
| both wrong | 10 | 13 | 15 |

Oracle (pick the right one per sentence): 93.7% mean over seeds, 95.5% if any seed counts.
Rules alone 85.0%, LoRA alone 82.2%.

## Routers (equivalence, mean of 3 seeds)

| router (gold-free signal) | dev | test | test share sent to LoRA |
|---|---|---|---|
| rules only | 86.3 | 85.0 | 0% |
| LoRA only | 82.1 | 82.2 | 100% |
| LoRA if rules output has OTHER(MISC) | 86.2 | 86.7 | 28% |
| LoRA if rules OTHER(MISC) and 3 seeds agree | 88.7 | 88.5 | 16% |
| **LoRA if 3 seeds agree, else rules** | **88.7** | **89.0** | 76% |
| same, LoRA + grammar | 87.5 | 89.5 | 76% |
| rules if list phrasing, else LoRA | 83.3 | 81.7 | 98% |
| length-based (>40 or <=12 words) | 85-87 | 84-85 | 2-46% |

Seed-agreement router vs rules on test: 11 sentences gained, 3 lost (exact McNemar p = 0.057;
LoRA + grammar version 11 gained, 2 lost, p = 0.022). On dev it is 3 gained, 1 lost. Cost: three
adapters per sentence.

Confidence signal: when rules and LoRA s0 give equivalent formulas (151/200 test, 61/80 dev),
the answer is right 100% of the time on test and 98.4% on dev. The other 25% is where both
systems' errors live.

## Error taxonomy (test, seed 0)

Rules right, LoRA wrong (19): scope of `; or` / `. And` chains (S0088, S0168, S0251, S0001),
the CHEM template "A and B; or C. And a grade of C-..." read as OR(A,B) AND C (S0117, S0405,
S0461), invented attributes (CONC on "Must have completed", PREV, PRINC, dept KINES), dropped
or invented OTHER clauses for vague text (S0268, S0423, S0288).

LoRA right, rules wrong (20): permission/program phrases outside the rule lexicon become
OTHER(MISC) (S0002, S0080, S0124, S0147, S0383, S0520, S0189, S0219); "completed with C- or be
concurrently enrolled in X" leaves a spurious OTHER(MISC) (S0011, S0177, S0284, S0465, S0480,
S0513); grade scope bugs where C- becomes A (S0261, S0524); and/or precedence (S0456).

Caveat: some gold labels were drafted with the rule output in view, which can favour rules and
make rules/LoRA agreement look more reliable than it is. Test is only 200 sentences.
