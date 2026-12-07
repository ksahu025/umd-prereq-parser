# Demo: "Can I take this course?"

## Run it

```
python -m pip install -e ".[dev]"
python -m streamlit run app/demo.py
```

It opens at http://localhost:8501. Everything it loads is local: the course data, the
stylesheet and Streamlit's bundled fonts. Run it once before the talk, because Streamlit asks
for an email in the terminal the first time it starts on a machine (press Enter to skip).

Settings are environment variables, read at the top of `app/demo.py`:

| Variable | Default | What it does |
|---|---|---|
| `PREREQ_SYSTEM` | `lora_cd` | which prediction files the Model source reads |
| `PREREQ_MODEL` | `qwen2.5-coder-1.5b` | a key in `configs/models.yaml` |
| `PREREQ_ADAPTER` | `adapters/<system>__<model>` | the LoRA adapter folder |
| `PREREQ_GOLD` | unset | a JSONL to use instead of `data/gold` (the tests use this) |

Formulas come from `data/gold/gold_v1.jsonl` once it exists, and until then from every
`data/gold/labels_*.jsonl`. The Model source reads
`experiments/preds/{system}__{model}__*.jsonl` and is switched off when there is neither a
prediction file nor an adapter. To try it today with Monark's rules:

```
PREREQ_SYSTEM=regex PREREQ_MODEL=rules_v1 python -m streamlit run app/demo.py
```

### Before going offline (only for live model output)

1. Download the adapter folder from our Drive (`adapters/`) into `adapters/` at the repo root.
2. Install the extra once with `python -m pip install -e ".[llm]"`.
3. Load the base model once while online so it lands in the Hugging Face cache:
   `python -c "from transformers import AutoModelForCausalLM as M; M.from_pretrained('Qwen/Qwen2.5-Coder-1.5B-Instruct')"`.

The app sets `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` itself. On stage we use the
prediction files, which need none of this.

## How it decides

The verdict is `prereq.executor.evaluate`, and the blockers are `prereq.executor.explain`.
The app only builds the transcript and colours the tree, calling `evaluate` on each subtree.
Three things follow from the executor and are worth saying out loud if asked:

- Class standing counts upward: picking Senior also gives Junior, Sophomore and Freshman.
- One tick covers every copy of a flag, so one "Exam condition met" satisfies all three
  OTHER(EXAM) clauses in CMSC132.
- WILD clauses take any passing grade and count completed courses only.

## Presenter script (3 minutes)

1. **The problem, 30 s.** Open `http://localhost:8501/?course=CMSC431&src=gold`. Read the
   sentence. Tick CMSC330 and CMSC351: "Not yet, 1 thing is missing", department permission.
   Tick it: eligible. Set CMSC351 to D: the verdict says exactly which grade is short.
2. **Precedence, 60 s.** Open `?course=CMSC132&src=gold`. The semicolons make this sentence
   ambiguous, and it is flagged. Tick only MATH140: the "Any one of these" group lists its
   options in amber. Any one of them fixes it.
3. **Ranges, 45 s.** Open `?course=CMSC125&src=gold`. "MATH115 or higher" becomes a WILD
   clause. Add MATH140 under Other courses: eligible.
4. **A department the model never saw, 45 s.** Open `?course=CHEM136&src=gold` (CHEM is
   held out). Tick In progress for CHEM135: it counts, because the catalog allows concurrent
   enrolment. The math eligibility clause is an exam condition.

When the adapter lands, switch the source to Model on any of these to compare.
