# Second-coder check

`sample.csv` has ten of the coded errors with the first coding removed. A second person codes them, and `error_counts` reports how many got the same category. This is the check `docs/error_taxonomy.md` asks for, and Section 9 has a TBD waiting for the number.

## The sample

The ten rows are drawn at random from the 40 protocol rows (the ones with `in_sample` = 1: ten each for `regex`, `fewshot`, `lora` and `lora_cd`). The draw is `random.Random(0).sample` over those rows sorted by `system`, then `id`, so anyone can redo it. It gives three rule-parser rows, one few-shot, three LoRA and three LoRA + grammar. It was not stratified, so few-shot has only one.

## For the second coder

1. Read the categories and rules in `docs/error_taxonomy.md`. Code with the first category that fits.
2. Do not open the other files in `docs/error_coding/`. They hold the first coding, and the point is that you do not see it.
3. For each row, read the sentence, then the gold and predicted formulas, and write a number from 1 to 9 in `category`. A line in `note` is optional.
4. Send the file back. Do not edit any other column.

## For Madhur

From the repository root, once the file is back (save it as `docs/error_coding/second_coder/second.csv`):

```bash
(head -1 docs/error_coding/regex__rules_v1.csv
 for f in regex__rules_v1 fewshot__qwen2.5-coder-1.5b lora__qwen2.5-coder-1.5b lora_cd__qwen2.5-coder-1.5b; do
   tail -n +2 docs/error_coding/$f.csv
 done) > /tmp/first_all.csv
python -m prereq.eval.error_counts --csv /tmp/first_all.csv --sample-only \
  --second docs/error_coding/second_coder/second.csv
```

The last lines say how many of the ten rows got the same category and list the ones that differ. Put those two numbers in the first paragraph of Section 9, where the TBD is, and say who the second coder was.
