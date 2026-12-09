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
| `PREREQ_ADAPTER` | `adapters/<model>__n259__s0` | the final LoRA adapter (GitHub release `demo-adapter-v1`) |
| `PREREQ_GOLD` | unset | a JSONL to use instead of `data/gold` (the tests use this) |

Formulas come from `data/gold/gold_v1.jsonl` once it exists, and until then from every
`data/gold/labels_*.jsonl`. The Model source reads
`experiments/preds/{system}__{model}__*.jsonl` and is switched off when there is neither a
prediction file nor an adapter. It uses the final run (largest N, seed 0). Table 3 reports the mean over seeds 0, 1 and 2, and seed 0 is the best of the three (Section 8), so the demo shows the most favourable run.
Predictions exist for dev and test sentences only; a train sentence in Model mode shows the gold
label with a note. To see the rule parser instead:

```
PREREQ_SYSTEM=regex PREREQ_MODEL=rules_v1 python -m streamlit run app/demo.py
```

### Live model output (not used by the demo)

The demo reads prediction files and never loads the model. To run the model yourself:

1. Download the adapter from the GitHub release `demo-adapter-v1` and unzip it into `adapters/`.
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
3. **Where the model goes wrong, 45 s.** Open `?course=ENST453&src=model` (a test sentence).
   The model reads "MATH120 or MATH140, ENST200, GEOG306 or BIOM301" as one long list. Tick
   only MATH120: the model says eligible. Switch the source to Gold label: not yet, because
   ENST200 and one of GEOG306 or BIOM301 are also needed. One misread comma changes the answer.
4. **A department the model never saw, 45 s.** Open `?course=CHEM136&src=model` (CHEM is held
   out, and the model gets this one right). Tick In progress for CHEM135: it counts, because the
   catalog allows concurrent enrolment. The math eligibility clause is an exam condition.

Backup if asked about hallucination: `?course=CHEM403&src=model`. The sentence names no course,
and the model invents CHEM101 and PHYS101.
