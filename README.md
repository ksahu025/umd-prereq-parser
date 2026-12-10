# umd-prereq-parser

Reads a UMD course prerequisite sentence, such as "Minimum grade of C- in CMSC330 and CMSC351; and permission of CMNS-Computer Science department.", and writes a formula a program can check against a transcript. A small local model does the parsing. We compare it with a rule-based parser on one locked test set.

This is the project for MSML 641 (NLP). Everything runs locally, with models of 1.5B parameters or less and no API calls. The repo is private and the full codebase stays off the public internet, as the course requires.

## Links

Pinned in #general. Fill these in once the places exist.

| What | Link |
| --- | --- |
| Repo | https://github.com/madhur2003/umd-prereq-parser |
| Live demo | https://umd-prereq-parser-pfmtdpwbmnutuftrsdurfv.streamlit.app/?src=model |
| Shared Drive folder `umd-prereq-shared` (`raw/`, `adapters/`, `report/`) | https://drive.google.com/drive/folders/1PmsPnoOjQ6JJHtBnX9Hv1RzA5bdDD6VV |
| Discord | `<invite URL>` |
| Handoff doc | `<Docs URL>` |

## Set up

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/madhur2003/umd-prereq-parser.git
cd umd-prereq-parser
uv venv --python 3.12
source .venv/bin/activate          # Windows: .venv\Scripts\activate
uv pip install -e ".[dev]"
make smoke
```

`make smoke` runs the linter, the tests, the test-set hash check and the scorer on a five-row fixture. It should end with a small table and no errors. If you have no `make` (Windows), run the commands inside it one by one; they are in the `Makefile`.

Only the LLM runs need the model libraries: `uv pip install -e ".[dev,llm]"`. Nobody else needs them. They are large, and only `src/prereq/llm/` imports them; the demo reads saved predictions and loads no model.

## Working in the repo

- `main` is protected. Work on a branch named `<yourname>/<topic>`, open a pull request, and wait for one approval and a green CI run. Squash-merge, then delete the branch.
- Commit messages start with `data:`, `dsl:`, `rules:`, `llm:`, `eval:` or `docs:`.
- Each directory has one owner, listed in `.github/CODEOWNERS`. Edit someone else's files only through a pull request they approve.
- Run `make smoke` before you push.
- The test set is read-only after Tuesday, Dec 1. `data/gold/splits.json` carries a hash of the test ids, and CI fails if it stops matching.
- Raw scraped pages, model adapters and wandb runs never go in git. They live in the Drive folder.
- Anything copied or adapted from somewhere else gets a line in `docs/references.md` in the same pull request: what it is, where it came from, and which file uses it.

## Make targets

| Target | What it does |
| --- | --- |
| `make smoke` | Lint, tests, test-set hash check, and the scorer on the fixture. |
| `make test` | `pytest -q`. |
| `make lint` | `ruff check .`. |
| `make fmt` | `ruff format .`. |
| `make check-splits` | Fails if the test ids in `data/gold/splits.json` no longer match their hash. |
| `make eval` | Scores every file in `experiments/preds/` on the test split with 500 random transcripts per sentence. Writes `runs.csv`, `curve.csv`, `by_group.csv`, `table3_main.md` and `table4_groups.md` to `experiments/results/`, and `learning_curve.png` and `.svg` to `report/figs/`. Skips itself until `gold_v1.jsonl` exists. |
| `make data` | Rebuilds `courses.jsonl`, the sentence files and `splits.json` from the raw pages (Drive folder, `data/raw/catalog/`). Same pages, same splits. |
| `make baseline` | Writes the rule parser's dev and test predictions for `rules_v1` and `rules_v2` to `experiments/preds/`. |
| `make llm` | Writes the few-shot dev and test predictions with the main model. Needs the `llm` extra; LoRA runs are in `docs/run_matrix.md`. |
| `make demo` | Opens the demo (`docs/demo.md`). |
| `make all` | Runs `data`, `baseline`, `llm` and then `eval`. |

## Layout

```text
src/prereq/
  dsl.py, prereq.lark     the formula language and its parser          Keegan
  data/, executor.py      scraping, sampling, formula executor         Kshitij
  baseline/               rule-based parser                            Monark
  llm/                    few-shot, LoRA, constrained decoding         Dhruv
  eval/                   equivalence check, scorer                    Madhur
data/                     catalog, sentences, gold labels, splits
experiments/              predictions and result tables
configs/  docs/  report/  scripts/  tools/  app/  tests/
```

Predictions go in `experiments/preds/{system}__{model}__n{N}__s{seed}__{split}.jsonl`, where `system` is `regex`, `fewshot`, `lora` or `lora_cd`. One line looks like this:

```json
{"id": "S0042", "system": "lora_cd", "model": "qwen2.5-coder-1.5b", "n_train": 259, "seed": 0, "pred": "AND(COURSE(CMSC330,C-), COURSE(CMSC351,C-), PERMISSION(DEPT))", "valid": true}
```

## Scoring a run

```bash
python -m prereq.eval.score \
  --pred experiments/preds/regex__rules_v0__n0__s0__test.jsonl \
  --gold data/gold/gold_v1.jsonl --split test \
  --universe data/catalog/courses.jsonl \
  --by bucket dept --out experiments/results/regex_rules_v0.csv
```

It prints the valid-formula rate, exact match after canonicalization, logical equivalence with a 95% interval, and course-code precision and recall. Add `--transcripts 500` for transcript agreement: the share of random student transcripts on which the predicted and gold formulas give the same answer. Add `--splits data/gold/splits.json --by heldout` to split the results into seen and held-out departments. Equivalence is the headline number: `OR(A, B)` and `OR(B, A)` count as the same formula, and `AND(A, B)` and `OR(A, B)` do not. `src/prereq/eval/equiv.py` explains how it decides.

## Results tables and annotator agreement

`make eval` runs `python -m prereq.eval.curve`. It scores every predictions file for the test split, then averages over seeds for each system, model and training size. `curve.csv` is the learning curve, `by_group.csv` breaks it out by bucket, department and held-out departments, and `runs.csv` has every single run with its own 95% interval. The seed spread and the interval measure different things, so report both. Files for other splits and files with names that do not fit the pattern are skipped, and listed on stderr.

`python -m prereq.eval.tables` turns those CSVs into the report's two results tables (`table3_main.md`, `table4_groups.md`), using each system's largest training size. The interval in Table 3 is a Wilson interval around the seed-averaged equivalence, and the sd column is the spread over seeds. `python -m prereq.eval.figs` draws the learning curve, one panel per model: the LoRA systems as lines over training size with bars for the seed spread, and the rule parser and few-shot prompt as flat reference lines. Both run from `make eval`. Nothing in `report/figs/` is edited by hand.

To list the wrong predictions for hand coding, run `python -m prereq.eval.errors` (the exact command is in `docs/error_taxonomy.md`). It tags each error with what differs from the gold formula, such as a dropped grade or a missing course, and leaves the category column for the person coding.

To compare two annotators, run `python -m prereq.eval.annotators --a data/gold/labels_<one>.jsonl --b data/gold/labels_<other>.jsonl --universe data/catalog/courses.jsonl --out docs/agreement_rows.csv`. It gives the share of sentences where the two formulas are equivalent, the share that match exactly, and a CSV of the pairs to settle.

## Reviewing drafted labels

`streamlit run scripts/label_review.py -- --annotator <yourname>` opens a page that shows one sentence at a time with a drafted formula, the formula read back in English, and warnings from simple checks (a course code in the sentence but not the formula, a grade or permission that does not match, and so on). You edit the formula if it is wrong, tick "ambiguous" if the sentence has two fair readings, and press Accept. Accepted rows go to `data/gold/labels_<yourname>.jsonl` in the gold format, with extra fields: `draft_by`, `draft`, `edited` and `reviewed_at`. Those show which labels were drafted by a model and which of them the reviewer changed. If someone other than the annotator presses Accept, pass `--reviewer <who>` and each row also gets `reviewed_by`. Say so in the method section when a label file was made this way. The drafts file is `data/interim/drafts_<yourname>.jsonl`, one `{"id": ..., "draft": ...}` object per line. The checks live in `src/prereq/eval/label_checks.py`.

## Temporary parts

- `src/prereq/eval/dsl_stub.py` was the stand-in for `src/prereq/dsl.py` before Keegan's parser merged, and the scorer now uses the real one. The stub stays for two reasons: the scorer falls back to it if `dsl.py` is missing, and `tests/test_dsl.py` checks that the real parser gives the same trees as the stub on every formula in the repo.
- The fixture sentences in `tests/fixtures/` are invented in catalog style. They are not real catalog text.
- Transcript agreement runs on Kshitij's `src/prereq/executor.py` with the real `dsl.py`. `src/prereq/eval/executor_stub.py` is the fallback if either is missing, and `tests/test_executor.py` checks that the real executor gives the same verdicts as the stub on a few formulas. The two draw different random transcripts, so agreement numbers made while the stub was in use are not comparable with current ones. Quote agreement only from a run on current `main`.
- The version pins in `pyproject.toml` were picked on Nov 19, 2026, and resolve together. If an install fails, say so in #general before changing a pin.
