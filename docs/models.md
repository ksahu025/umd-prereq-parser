# Models (LLM systems 2 to 4)

Owner: Dhruv. Code in `src/prereq/llm/`, settings in `configs/`.

## The three systems

| System | Name in files | What it is | Needs |
| --- | --- | --- | --- |
| 2 | `fewshot` | The DSL spec plus the k = 8 most similar labelled **train** sentences as worked examples, then the sentence. No training. | Labels for some train sentences: `gold_v1.jsonl`, or Madhur's drafts until then (38 train sentences). |
| 3 | `lora` | A LoRA adapter trained on N gold train sentences; the prompt is one instruction and the sentence. Free greedy decoding. | `data/gold/gold_v1.jsonl` |
| 4 | `lora_cd` | The same adapter as system 3, decoded under the DSL grammar, so every token keeps the output inside the grammar. | Same as 3. |

All three decode greedily, so a run is deterministic given the model, the examples or adapter, and the hardware. Every output goes through `prereq.llm.postprocess.clean`: take the formula out of any extra text, close unbalanced parentheses, unwrap one-argument AND/OR, map label synonyms (INSTRUCTOR to INSTR). It is then checked with the scorer's own DSL module. The predictions file keeps the raw generation (`raw`) and whether it was repaired (`repaired`), so the error analysis can tell the model's output from the repair.

Few-shot examples come from the train split only. `data.train_examples` filters every label source to the train ids in `splits.json`, and a test checks that no dev or test sentence ever appears in a prompt.

## Models

| Key (`configs/models.yaml`) | Hugging Face id | Params | Licence | Role |
| --- | --- | --- | --- | --- |
| `qwen2.5-coder-1.5b` | `Qwen/Qwen2.5-Coder-1.5B-Instruct` | 1.54B | Apache 2.0 | Main |
| `qwen2.5-0.5b` | `Qwen/Qwen2.5-0.5B-Instruct` | 0.49B | Apache 2.0 | Fallback, and the size comparison |
| `llama-3.2-1b` | `unsloth/Llama-3.2-1B-Instruct` (ungated copy of `meta-llama/Llama-3.2-1B-Instruct`) | 1.24B | Llama 3.2 Community License (accepted on the Meta page) | A second model family |

Why these. The course limits models to about 1.5 billion parameters or fewer, run locally. The output is code-like (nested function calls with fixed names), which is what a code model is trained on, so the 1.5B Qwen coder is the main model. The 0.5B Qwen is the fallback if the 1.5B is too slow or too big on a T4, and it shows the effect of size within one family. Llama 3.2 1B checks whether the results hold for another family. All three are instruct models with chat templates, which the prompts use. The Llama runs load the weights from `unsloth/Llama-3.2-1B-Instruct`, an ungated copy of Meta's repository: its `model.safetensors` has the same SHA-256 as Meta's (`1ff795ff…8538f`), so no Hugging Face token is needed on Colab.

## Hardware

The real runs are on a Colab T4 (16 GB). Inference loads the model in float16 (1.5B is about 3.1 GB). LoRA training keeps the base weights in float32 with fp16 mixed precision (about 6 GB for the 1.5B, plus activations at batch 4 and 384 tokens), so it fits without quantization. Everything also runs on CPU: the unit tests and `make llm-smoke` use a tiny random model built on the spot and never download anything.

## Setup (once, online)

```bash
git clone https://github.com/madhur2003/umd-prereq-parser.git && cd umd-prereq-parser
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[dev,llm]"
make llm-smoke                 # whole pipeline on a tiny model, under a minute
python -c "from huggingface_hub import snapshot_download as d; [d(m) for m in ['Qwen/Qwen2.5-Coder-1.5B-Instruct', 'Qwen/Qwen2.5-0.5B-Instruct', 'unsloth/Llama-3.2-1B-Instruct']]"
```

To keep the weights somewhere else (a Drive folder, a USB disk), download with `local_dir=...` and add `local_dir: /path` under the model's key in `configs/models.yaml`; the code then loads from that folder.

## Colab

```python
# Runtime > Change runtime type > T4 GPU
!git clone https://github.com/madhur2003/umd-prereq-parser.git   # private repo: use a token URL
%cd umd-prereq-parser
!pip install -q -e ".[dev,llm]"
!make llm-smoke
!python -m prereq.llm.run --system fewshot --model qwen2.5-coder-1.5b --split dev
```

Copy `experiments/preds/*.jsonl` back into the repo (commit them on a branch) and the adapters in `adapters/` to the Drive `adapters/` folder; adapters are git-ignored.

## Running offline

After the downloads, nothing needs the network. In the shell that runs the models:

```bash
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 WANDB_MODE=offline
python -m prereq.llm.run --system fewshot --model qwen2.5-coder-1.5b --split test --limit 20
python -m prereq.llm.run --system lora    --model qwen2.5-coder-1.5b --split test --limit 20 --adapter adapters/qwen2.5-coder-1.5b__n259__s0
python -m prereq.llm.run --system lora_cd --model qwen2.5-coder-1.5b --split test --limit 20 --adapter adapters/qwen2.5-coder-1.5b__n259__s0
```

These are steps 3 to 5 of `docs/offline_run.md`. `--limit 20` writes `..._test-first20.jsonl`, which the results tables skip.

## Loading the final adapter (for the demo)

```python
from prereq.llm.run import predict
predict(["Minimum grade of C- in CMSC216 and CMSC250."], system="lora_cd",
        model="qwen2.5-coder-1.5b", adapter="adapters/qwen2.5-coder-1.5b__n259__s0")
# -> ["AND(COURSE(CMSC216,C-), COURSE(CMSC250,C-))"]   (one string per sentence)
```

The model is loaded once and cached, so later calls in the same process are fast.

## Keegan's DSL (merged)

- `src/prereq/dsl.py`: nothing to do. `prereq.llm.dsl` uses whatever the scorer uses (`prereq.eval._dsl`), so outputs are checked against the real parser from then on.
- `src/prereq/prereq.lark`: done. `GRAMMAR_PATH` in `src/prereq/llm/dsl.py` points at it, and `make llm-smoke` passes with it under llguidance. `grammars/prereq_stub.lark` is kept only for reference.
- If the text syntax changes (not just the parser), update `SPEC` in `src/prereq/llm/dsl.py` and the renderer in `postprocess.py`, then rerun the tests.
