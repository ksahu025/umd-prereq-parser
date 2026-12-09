# Run matrix (LLM systems)

Owner: Dhruv. Every run writes one predictions file to `experiments/preds/`, named
`{system}__{model}__n{N}__s{seed}__{split}.jsonl`, which `make eval` scores. Each line is
`{"id", "system", "model", "n_train", "seed", "pred", "valid", "raw", "repaired"}`.

N is the number of labelled train sentences the run learned from: the few-shot example pool, or
the adapter's training size. Training subsets are the first N of a seeded shuffle of the gold
train ids, so for one seed the 50 sit inside the 100, and so on. Dev and test are never trained
on or shown as examples. Decoding is greedy, so the seed changes only the subset (and, for LoRA,
the initialisation and batch order).

## What to run

| System | Models | N | Seeds | Files per split |
| --- | --- | --- | --- | --- |
| `fewshot` | all 3 | 259 (all labelled train sentences) | 0 | 3 |
| `fewshot` (curve) | `qwen2.5-coder-1.5b` | 50, 100, 200 | 0, 1, 2 | 9 |
| `lora` | `qwen2.5-coder-1.5b` | 50, 100, 200, 259 | 0, 1, 2 | 12 |
| `lora` | `qwen2.5-0.5b`, `llama-3.2-1b` | 259 | 0 | 2 |
| `lora_cd` | same adapters as `lora` | same | same | 14 |

That is 14 adapters (12 for the main model, 1 each for the other two; `lora_cd` reuses them
and trains nothing) and 40 prediction files per split. Training takes about 2.5 T4 hours at the
default settings. That is an estimate: section 6 has a marked TBD for the real times from each
adapter's `run_info.json`. If time runs short, cut seeds 1 and 2 at N = 50
and 100 first; never cut N = 259 for the main model, since Table 3 uses the largest N.

Runs read `data/gold/gold_v1.jsonl`. As of Dec 8 it labels 144 of the 259 train sentences, so
N = 50 and 100 can run now, but N = 200 and 259 (and so every few-shot run at N = 259 and the
other two models' adapters) wait until the remaining train labels are in and gold is frozen.
Runs made before the freeze are for checking the pipeline, not for the report.

## Commands

```bash
M=qwen2.5-coder-1.5b

# System 2: few-shot (no training)
python -m prereq.llm.run --system fewshot --model $M --split dev
python -m prereq.llm.run --system fewshot --model $M --split test
for s in 0 1 2; do for n in 50 100 200; do
  python -m prereq.llm.run --system fewshot --model $M --split test --n $n --seed $s; done; done

# System 3: train the adapters (needs data/gold/gold_v1.jsonl)
python -m prereq.llm.train_lora --model $M --matrix        # 4 sizes x 3 seeds -> adapters/
python -m prereq.llm.train_lora --model qwen2.5-0.5b --n 259 --seed 0
python -m prereq.llm.train_lora --model llama-3.2-1b --n 259 --seed 0

# Systems 3 and 4: predict with every adapter, free and under the grammar
for a in adapters/*/; do
  m=$(basename $a | cut -d_ -f1); s=$(basename $a | sed 's/.*__s//')
  for sys in lora lora_cd; do
    python -m prereq.llm.run --system $sys --model $m --split test --adapter $a --seed $s
  done
done
```

Run dev the same way first (`--split dev`) and look at the invalid and repaired rows before
running test. Change settings in `configs/*.yaml`, not in the code, and say so in the report.

## Settings

| Setting | Value | Where |
| --- | --- | --- |
| Few-shot examples per prompt | 8, most similar last | `configs/fewshot.yaml` |
| Max new tokens | 256 (160 cut off long course lists on dev) | all three configs |
| LoRA rank, alpha, dropout | 16, 32, 0.05 | `configs/lora.yaml` |
| LoRA target modules | q, k, v, o, gate, up, down projections | `configs/lora.yaml` |
| Learning rate, schedule | 2e-4, cosine, 5% warmup | `configs/lora.yaml` |
| Epochs, minimum steps | 5, 60 (so N = 50 still trains) | `configs/lora.yaml` |
| Batch | 2 x 4 accumulation, gradient checkpointing (4 x 2 ran out of memory on a T4) | `configs/lora.yaml` |
| Grammar | `src/prereq/prereq.lark` (Keegan's, schema v1) | `src/prereq/llm/dsl.py` |

## Status

| Run | Status |
| --- | --- |
| Pipeline on a tiny model (`make llm-smoke`) | Passes on CPU. |
| Pipeline against the real DSL and grammar | Passes (`make smoke`, `make llm-smoke`), Dec 8. |
| Few-shot, dev, main model | Ran on Colab T4 on Dec 6 with draft labels: 73 of 80 valid. Pipeline check only. |
| N = 50 and 100 (all systems, main model) | Can run now on Colab; gold covers 144 of 259 train sentences. |
| N = 200 and 259, other two models | Wait for the remaining train labels and the gold freeze. |
