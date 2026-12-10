PY ?= python

.PHONY: smoke test lint fmt check-splits data baseline llm llm-smoke eval demo nlp-demo all

# Run this before every pull request.
smoke: lint test check-splits
	$(PY) -m prereq.eval.score --pred tests/fixtures/mini_pred.jsonl \
		--gold tests/fixtures/mini_gold.jsonl \
		--universe tests/fixtures/mini_courses.jsonl --by bucket

test:
	pytest -q

lint:
	ruff check .

fmt:
	ruff format .

# Fails if data/gold/splits.json exists and its test-set hash does not match the test ids.
check-splits:
	$(PY) -m prereq.eval.splits_hash data/gold/splits.json

# Rebuilds courses.jsonl, sentences_v0/v1 and splits.json from the raw pages in data/raw/catalog/
# (Drive). The seed is fixed, so the same pages give the same splits and the same test hash.
data:
	$(PY) -m prereq.data.extract
	$(PY) -m prereq.data.sample --heldout CHEM,BIOE,ENAE,ECON

# LLM systems (Dhruv). Needs the llm extra and the model downloaded once; see docs/models.md.
# `make llm` writes the few-shot dev and test predictions with the main model. LoRA runs need
# data/gold/gold_v1.jsonl first; docs/run_matrix.md has every command.
LLM_MODEL ?= qwen2.5-coder-1.5b
llm:
	$(PY) -m prereq.llm.run --system fewshot --model $(LLM_MODEL) --split dev
	$(PY) -m prereq.llm.run --system fewshot --model $(LLM_MODEL) --split test

# The whole LLM pipeline on a tiny random model, CPU, no download, under a minute.
llm-smoke:
	$(PY) scripts/smoke_test.py

# Rule parser predictions (Monark): dev and test for rules_v1 and rules_v2. See docs/baseline_notes.md.
BASELINE = $(PY) -m prereq.baseline.run --data data/interim/sentences_v1.jsonl --splits data/gold/splits.json
baseline:
	$(BASELINE) --split dev --version rules_v1
	$(BASELINE) --split test --version rules_v1
	$(BASELINE) --split dev --version rules_v2
	$(BASELINE) --split test --version rules_v2

# The demo (Kshitij). Reads saved predictions, loads no model. See docs/demo.md.
demo:
	$(PY) -m streamlit run app/demo.py

# The NLP walkthrough (Dhruv): one static page, open app/nlp_demo/index.html in a browser.
# This rebuilds it from experiments/preds and gold_v1. See docs/nlp_demo.md.
nlp-demo:
	$(PY) scripts/build_nlp_demo.py

# Scores every file in experiments/preds/ (runs.csv, curve.csv, by_group.csv), then writes the
# results tables (table3_main.md, table4_groups.md) and report/figs/learning_curve.{png,svg}.
# The figure leaves out rules_v2 (the post-hoc fix of one bug, see report Section 9): two dashed
# lines 1.5 points apart cannot be told apart. Table 3 and curve.csv keep both rows.
eval:
	@test -f data/gold/gold_v1.jsonl || { echo "data/gold/gold_v1.jsonl does not exist yet, skipping eval"; exit 0; }; \
	$(PY) -m prereq.eval.curve --preds experiments/preds --gold data/gold/gold_v1.jsonl \
		--split test --universe data/catalog/courses.jsonl --splits data/gold/splits.json \
		--by bucket dept heldout --transcripts 500 --out experiments/results && \
	$(PY) -m prereq.eval.tables --results experiments/results && \
	$(PY) -m prereq.eval.figs --curve experiments/results/curve.csv --out report/figs --hide rules_v2

all: data baseline llm eval
