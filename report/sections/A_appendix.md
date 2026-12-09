## Appendix

The code that produced every number in this report is in the repository. This appendix prints the pieces the body refers to, copied from the files they live in: the run matrix (Section 6), the few-shot prompt (Section 6), the grammar (Section 6) and the model and training settings (Section 6).

### A1 Run matrix

| System | Models | Training sizes N | Seeds | Runs |
| --- | --- | --- | --- | ---: |
| Few-shot | all three | 259 (every gold train sentence) | 0 | 3 |
| Few-shot, curve | Qwen2.5-Coder-1.5B | 50, 100, 200 | 0, 1, 2 | 9 |
| LoRA | Qwen2.5-Coder-1.5B | 50, 100, 200, 259 | 0, 1, 2 | 12 |
| LoRA | Qwen2.5-0.5B, Llama-3.2-1B | 259 | 0 | 2 |
| LoRA + grammar | same adapters as LoRA | same | same | 14 |

*Table A1. Runs for the LLM systems (Section 6). Each run writes test predictions; dev predictions are written for checking only.*

### A2 Prompts

**Few-shot (system 2).** The prompt is chat messages. The system message is the text below, copied from `SPEC` in `src/prereq/llm/dsl.py` (15 lines, not counting blanks). Then come k = 8 worked examples, each a user turn `Prerequisite: <sentence>` followed by an assistant turn holding the gold formula, with the most similar train sentence last. The final user turn is `Prerequisite: <test sentence>`. The examples are chosen by `select_examples` in `src/prereq/llm/prompts.py`.

```
Translate a university course prerequisite into a formula. Output only the formula, on one line.

Formula syntax:
  COURSE(CMSC330)            completed the course (any passing grade)
  COURSE(CMSC330,C-)         completed with at least that grade
                             (grades: D-, D, D+, C-, C, C+, B-, B, B+, A-, A, A+)
  COURSE(MATH140,CONC)       completed or taking it at the same time ("concurrent", "corequisite")
  COURSE(MATH140,C-,CONC)    grade first, then CONC
  AND(a, b, ...)             all of them (two or more arguments)
  OR(a, b, ...)              any of them (two or more arguments)
  NOF(2, a, b, ...)          at least 2 different courses from the arguments ("2 courses from")
  WILD(MATH,400,499)         any MATH course numbered 400 to 499 ("any 400-level MATH course")
  PERMISSION(DEPT) or PERMISSION(INSTR)                department or instructor permission
  STANDING(FRESH|SOPH|JUNIOR|SENIOR|GRAD)               class standing, e.g. STANDING(JUNIOR)
  OTHER(PROGRAM|EXAM|MISC)   admission to a program or major, a placement exam, anything else

Course codes are four capital letters and three digits, with an optional letter suffix (BSCI330L).
```

**LoRA, with and without the grammar (systems 3 and 4).** The system message is one line, `Translate this course prerequisite into a prerequisite formula.`, and the user turn is `Prerequisite: <sentence>`. There is no specification and there are no examples, so the adapter has to learn the format. During training the assistant turn holds the gold formula and the loss covers only that turn.

### A3 Grammar

The Lark grammar used to constrain decoding in system 4, copied from `src/prereq/prereq.lark`. It accepts exactly the printed form the DSL writes, with `", "` between arguments and no spaces inside `COURSE` or `WILD`.

```lark
// Grammar for the prerequisite formula language (src/prereq/dsl.py), used to constrain decoding.
// It accepts exactly the printed form dsl.to_dsl writes: ", " between nodes and no spaces
// inside COURSE or WILD, so the model cannot pad its output. dsl.parse is looser about
// whitespace; tests/test_dsl.py checks that both accept the same formulas otherwise.
// To use it: GRAMMAR_PATH in src/prereq/llm/dsl.py points here.

?start: node

?node: course | and_ | or_ | nof | wild | permission | standing | other

// "," and "CONC" are separate tokens on purpose. A combined ",CONC" token makes llguidance
// refuse a grade that starts with C (C-, C, C+) once it has read ",C".
course: "COURSE(" CODE ("," GRADE)? ("," "CONC")? ")"
and_: "AND(" node (SEP node)+ ")"
or_: "OR(" node (SEP node)+ ")"
nof: "NOF(" INT SEP node (SEP node)* ")"
wild: "WILD(" DEPT "," LEVEL "," LEVEL ")"
permission: "PERMISSION(" PERM ")"
standing: "STANDING(" STAND ")"
other: "OTHER(" OTHERL ")"

SEP: ", "
CODE: /[A-Z]{4}[0-9]{3}[A-Z]?/
DEPT: /[A-Z]{4}/
GRADE: "A+" | "A-" | "A" | "B+" | "B-" | "B" | "C+" | "C-" | "C" | "D+" | "D-" | "D"
INT: /[1-9][0-9]{0,2}/
LEVEL: /[1-9][0-9]{2}/
PERM: "DEPT" | "INSTR"
STAND: "FRESH" | "SOPH" | "JUNIOR" | "SENIOR" | "GRAD"
OTHERL: "PROGRAM" | "EXAM" | "MISC"
```

### A4 Configuration

The settings below are copied from `configs/`. Nothing was tuned on dev or test (Section 6).

**`configs/lora.yaml`** (system 3, training and free decoding)

```yaml
# System 3: LoRA fine-tune, free generation. Train with prereq.llm.train_lora, predict with
# prereq.llm.run --system lora --adapter adapters/{model}__n{N}__s{seed}
system: lora
labels: gold
max_new_tokens: 256
batch_size: 8
dtype: auto

train:
  sizes: [50, 100, 200, 259]
  seeds: [0, 1, 2]
  epochs: 5
  min_steps: 60              # small sizes still get this many optimizer steps
  lr: 2.0e-4
  batch_size: 2              # 2 x 4 = 8 per step; 4 x 2 ran out of memory on a 16 GB T4
  grad_accum: 4
  gradient_checkpointing: true  # trades about 30% speed for activation memory on the T4
  max_len: 384
  warmup_ratio: 0.05
  weight_decay: 0.0
  lora_r: 16
  lora_alpha: 32
  lora_dropout: 0.05
  target_modules: [q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj]
  out_dir: adapters
```

**`configs/lora_cd.yaml`** (system 4, the same adapters decoded under the grammar)

```yaml
# System 4: the same LoRA adapters as system 3, decoded under the DSL grammar
# (prereq.llm.constrained, grammar file set in prereq.llm.dsl.GRAMMAR_PATH).
system: lora_cd
labels: gold
constrained: true
max_new_tokens: 256
batch_size: 1          # Outlines decodes one prompt at a time
dtype: auto
```

**`configs/fewshot.yaml`** (system 2)

```yaml
# System 2: few-shot prompting. No training; the examples come from the train split only.
system: fewshot
labels: auto          # gold if data/gold/gold_v1.jsonl exists, else Madhur's drafts (train rows only)
k: 8                  # examples per prompt, the k most similar train sentences
n_train: null         # size of the example pool; null = every labelled train sentence
max_new_tokens: 256
batch_size: 8
dtype: auto           # float16 on a T4, float32 on CPU
```

**`configs/models.yaml`** (the three models)

```yaml
# Models for the LLM systems. The key is the name used in predictions filenames
# ({system}__{model}__n{N}__s{seed}__{split}.jsonl), so it must not contain "__".
# hf_id is downloaded once (online), then everything runs offline from the HF cache, or from
# local_dir if you set it. See docs/models.md.

qwen2.5-coder-1.5b:
  hf_id: Qwen/Qwen2.5-Coder-1.5B-Instruct
  licence: Apache-2.0
  params: 1.54B
  role: main

qwen2.5-0.5b:
  hf_id: Qwen/Qwen2.5-0.5B-Instruct
  licence: Apache-2.0
  params: 0.49B
  role: fallback

llama-3.2-1b:
  hf_id: unsloth/Llama-3.2-1B-Instruct  # ungated copy of meta-llama/Llama-3.2-1B-Instruct, same model.safetensors sha256
  licence: Llama 3.2 Community License (gated on Hugging Face, accept it once)
  params: 1.24B
  role: comparison
```
