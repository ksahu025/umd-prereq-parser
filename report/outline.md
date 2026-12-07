# Report outline and page budget

[ASSUMED] The course has no stated page limit that I have seen, so this budgets 8 pages of body text in a two-column ACL-style layout, with references and the appendix on top of that. If the syllabus says otherwise, scale the numbers below, not the structure.

Section drafts go in `report/sections/<number>_<name>.md`, one file per section, written by the owner. Madhur merges them. Figures go in `report/figs/`, and every one has to be rebuilt by `make eval` from `experiments/preds/`, never edited by hand.

Method sections are due Sunday, Dec 6. The full draft is due Tuesday, Dec 8, and the report freezes on Thursday, Dec 10, after one peer read each.

| # | Section | Pages | Owner | What it has to say |
| --- | --- | --- | --- | --- |
| 0 | Abstract | 0.15 | Madhur | The task, the four systems, the headline number with its interval, one sentence on what failed. Written last. |
| 1 | Introduction | 0.50 | Madhur | Why prerequisite text is hard to read by machine, why a small local model, what we claim and what we do not. |
| 2 | Related work | 0.35 | Madhur | Rule-based and neural semantic parsing, constrained decoding, LoRA. Each claim has a citation. |
| 3 | Task, schema and labelling | 1.00 | Keegan | The DSL and its node types, the annotation rules, the hard cases, agreement on the 100 double-labelled sentences. |
| 4 | Data and splits | 1.00 | Kshitij | Scrape policy, 539 sentences (600 planned), buckets, template masking and the group split, the held-out departments. |
| 5 | Rule-based parser | 0.90 | Monark | The rule set, what it covers, the cases it gives up on, the failure list. |
| 6 | LLM systems | 1.30 | Dhruv | Models, few-shot prompt, LoRA settings, grammar-constrained decoding, the run matrix. |
| 7 | Evaluation | 0.50 | Madhur | Equivalence, transcript agreement, code precision and recall, intervals, and how timeouts are counted. |
| 8 | Results | 1.10 | Madhur | The main table, the learning curve, buckets, held-out departments. |
| 9 | Error analysis | 0.70 | Madhur | The error taxonomy with counts and one example each. |
| 10 | Demo | 0.20 | Kshitij | What the app does offline, with one screenshot. |
| 11 | Conclusion and limits | 0.30 | Madhur | What we showed, what we did not, what we would do next. |
| | Total | 8.00 | | |

References and the appendix do not count against the budget. The appendix holds the full prompt, the grammar, the LoRA config and the run matrix.

## Tables and figures

| Item | Owner | Source |
| --- | --- | --- |
| Table 1: dataset statistics by bucket and split | Kshitij | `data/gold/gold_v1.jsonl` |
| Table 2: schema nodes with one example each | Keegan | `docs/schema.md` |
| Table 3: main results, four systems, equivalence with intervals | Madhur | `experiments/results/` |
| Figure 1: pipeline diagram | Madhur | `report/figs/pipeline.svg` |
| Figure 2: learning curve, equivalence against training size | Madhur | `experiments/results/` |
| Table 4: results by bucket and by held-out department | Madhur | `experiments/results/` |
| Table 5: error taxonomy with counts | Madhur | `docs/error_taxonomy.md` |
| Figure 3: demo screenshot | Kshitij | `app/demo.py` |

## Rules for everyone writing a section

- Report numbers from `experiments/results/`, with the interval. Do not round a result up.
- Say what the setup was before saying what happened. A number without its split, seed count and model is not a result.
- Negative results stay in. A system that loses to the rule parser is a finding.
- Cite anything we did not write: papers, libraries, code and the catalog. Add the reference to `docs/references.md` in the same pull request.
- Plain sentences. If a paragraph reads like it could be about any project, rewrite it with the specific numbers and names.

## Deadlines

These match the checkpoints in the handoff doc.

| Date | What |
| --- | --- |
| Tue, Nov 24 | This outline posted in #general. Section owners reply with objections. |
| Tue, Dec 1 | Test set and gold labels frozen. The numbers in sections 3 and 4 can be filled in. |
| Sat, Dec 5 | All predictions in and results v1 built. Madhur starts sections 8 and 9. |
| Sun, Dec 6 | Method sections due: sections 3 to 6 and 10. |
| Tue, Dec 8 | Full draft of the report and slides. |
| Thu, Dec 10 | Report frozen after one peer read each. Slides rehearsed twice. |
| Fri, Dec 11 | Submit. [ASSUMED: confirm against the syllabus.] |
