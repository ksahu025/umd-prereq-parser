"""Run every LLM system end to end on a tiny random model: CPU, no download, under a minute.

    python scripts/smoke_test.py            (or: make llm-smoke)

Builds a 2-layer model and tokenizer in a temp folder, trains a LoRA adapter for 3 steps on
Madhur's train-split drafts (standing in for gold), then writes few-shot, LoRA and LoRA +
grammar predictions for 3 dev sentences. The formulas are nonsense; this checks the plumbing.
Run it after `uv pip install -e ".[dev,llm]"` on a new machine, before the real runs.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from prereq.llm import config, data
from prereq.llm.run import run_split
from prereq.llm.tiny import build_tiny
from prereq.llm.train_lora import train_one


def main():
    tmp = Path(tempfile.mkdtemp(prefix="prereq-llm-smoke-"))
    model = str(build_tiny(tmp / "tiny"))
    gold = data.write_jsonl(tmp / "gold.jsonl", [
        {"id": r["id"], "gold": r["draft"]} for r in data.read_jsonl(data.DRAFTS)
    ])  # fmt: skip
    settings = config.system_config("lora")["train"] | {"epochs": 0, "min_steps": 3}
    adapter = train_one(model, 10, 0, settings, gold_path=gold, out_dir=tmp / "adapters")
    run = {"max_new_tokens": 32, "batch_size": 2, "dtype": "auto", "labels": "drafts", "k": 4}
    paths = [
        run_split("fewshot", model, "dev", limit=3, out_dir=tmp / "preds", settings=run),
        run_split("lora", model, "dev", adapter=str(adapter), limit=3, out_dir=tmp / "preds",
                  settings=run),  # fmt: skip
        run_split("lora_cd", model, "dev", adapter=str(adapter), limit=3, out_dir=tmp / "preds",
                  settings=run | {"batch_size": 1}),  # fmt: skip
    ]
    for p in paths:
        rows = [json.loads(line) for line in p.read_text().splitlines()]
        print(f"ok  {p.name}: {len(rows)} rows, {sum(r['valid'] for r in rows)} valid")
    print(f"smoke test passed ({tmp})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
