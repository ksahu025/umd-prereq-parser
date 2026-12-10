# NLP walkthrough demo (`app/nlp_demo/index.html`)

A single HTML file that walks through the language side of the project on real sentences and
real model outputs. Double-click it to open: no install, no server, no GPU, no network. The
Streamlit demo (`docs/demo.md`) stays as it is; this page is for explaining *how* the systems
read a sentence and *where* they differ.

## Run it

```
open app/nlp_demo/index.html        # macOS; or double-click it, or drag it into a browser
```

To rebuild it after predictions or gold change (about 25 seconds, needs the `dev` extra):

```
make nlp-demo                       # = python scripts/build_nlp_demo.py
```

The script reads `experiments/preds`, `data/gold/gold_v1.jsonl`, `data/catalog/courses.jsonl`,
`experiments/results/curve.csv` and `src/prereq/prereq.lark`, and inlines everything into
`app/nlp_demo/template.html`. It prints the test accuracies it computed as a check against
Table 3 (rules 0.850, few-shot 0.560, LoRA seed 0 0.855, LoRA + grammar seed 0 0.855,
hybrid router 0.89).

## What is on the page

Keys: left / right arrow or 0 to 7 switch chapters, `/` opens the sentence picker, `[` and `]`
step through sentences. The URL keeps the chapter and sentence (`#compare/S0117`), so a link
opens exactly that view.

| # | Chapter | What it shows |
|---|---|---|
| 0 | Problem | The task, headline numbers, how equivalence scoring works, showcase sentences. |
| 1 | Reading | The rule pipeline step by step: normalize, the real tokenizer output (hover a token), clause segmentation (R1/R2), the rules that fired, rule tree vs gold tree. |
| 2 | Four parsers | Rules, few-shot, LoRA and LoRA + grammar on one sentence: formula, tree, SymPy verdict, and for a wrong one a concrete transcript it misjudges. Few-shot shows its 8 retrieved examples with similarity scores and the full prompt; LoRA shows its 3 seeds and the same sentence at N = 50/100/200/259; plus the 0.5B and Llama runs. |
| 3 | Checker | Build a transcript and watch every system's formula decide; one click loads the transcript that breaks a given system. |
| 4 | Grammar | Replay of the constrained decoder writing its answer with the allowed next symbols at each step, the point where free decoding left the grammar, a box to type formulas against the grammar, validity bars, all 18 invalid free LoRA outputs. |
| 5 | Results | Learning curve (3-seed means, SD bands), three model families at N = 259, the Llama + grammar anomaly, training cost. |
| 6 | Hybrid | Rules vs LoRA agreement matrix (click a cell to list the sentences), the seed-agreement router, gained / lost sentences, the "both agree" confidence signal. Exploratory, not in the report tables. |
| 7 | Errors | Curated failure cases by system, each opening in chapter 2. |

## What is computed and how

- Verdicts: `prereq.eval.equiv.equivalent` against `gold_v1`, the same check the report uses.
- Counterexamples: random transcripts from `prereq.executor.random_transcript` until gold and
  prediction disagree under `prereq.executor.evaluate`, then shrunk greedily to the fewest
  courses and flags that still disagree.
- Few-shot examples: `prereq.llm.prompts.select_examples` over the train split, k = 8, as in
  `configs/fewshot.yaml`.
- Hybrid router: LoRA (N = 259) when its three seeds give equivalent formulas, else rules.
- In the page, a JavaScript port of `dsl.parse` and `executor.evaluate` drives the trees and
  the checker, and a prefix checker for `prereq.lark` drives the grammar chapter. The grammar
  replay works on grammar symbols (`COURSE(`, a course code, `, `), not on the model's
  sub-word tokens; the page says so.

Only dev and test sentences (280) are included, because those are the ones with predictions.
LoRA cards show seed 0, which is the best of the three seeds; the page labels seed-0 numbers
as such and quotes the 3-seed means where the report does.
