"""Train LoRA adapters for systems 3 and 4 (lora, lora_cd).

    python -m prereq.llm.train_lora --model qwen2.5-coder-1.5b --n 259 --seed 0
    python -m prereq.llm.train_lora --model qwen2.5-coder-1.5b --matrix   # every size x seed

Trains on the first N of a seeded shuffle of the gold-labelled train split (nested: for one
seed, the 50 are inside the 100, and so on), with the loss on the formula tokens only. Dev and
test are never read. The adapter goes to adapters/{model}__n{N}__s{seed}/ with run_info.json
(model, n_train, seed, the train ids, settings, loss), which prereq.llm.run reads for the
predictions filename. adapters/ is git-ignored; copy the folders to the Drive adapters/ folder.

Needs data/gold/gold_v1.jsonl. While it is missing this prints what is missing and exits with
status 2. --gold points at another file with the same format, for a smoke test only.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import time
from pathlib import Path

from prereq.llm import config as cfg
from prereq.llm import data, prompts


def adapter_dir(out_dir, model, n, seed):
    return Path(out_dir) / f"{cfg.model_name(model)}__n{n}__s{seed}"


def training_examples(n, seed, gold_path=data.GOLD):
    labels, _ = data.load_labels("gold", gold_path=gold_path)
    from prereq.llm.dsl import is_valid

    bad = [i for i, f in labels.items() if not is_valid(f)]
    if bad:
        print(f"warning: {len(bad)} gold formulas do not parse and are skipped: {bad[:5]}",
              file=sys.stderr)  # fmt: skip
        labels = {i: f for i, f in labels.items() if i not in bad}
    examples = data.train_examples(labels, n, seed)
    if n is not None and len(examples) < n:
        raise data.MissingGold(f"asked for {n} training sentences, but only {len(examples)} "
                               "train-split sentences have gold labels")  # fmt: skip
    return examples


def encode(tokenizer, example, max_len):
    """input_ids and labels, with the prompt tokens masked out of the loss."""
    from prereq.llm.models import render

    prompt = render(tokenizer, prompts.lora_messages(example.text))
    p_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    c_ids = tokenizer(example.formula, add_special_tokens=False)["input_ids"]
    c_ids = c_ids + [tokenizer.eos_token_id]
    ids = (p_ids + c_ids)[:max_len]
    labels = ([-100] * len(p_ids) + c_ids)[:max_len]
    return {"input_ids": ids, "labels": labels}


def _collate(pad_id):
    import torch

    def fn(batch):
        width = max(len(b["input_ids"]) for b in batch)
        ids = [b["input_ids"] + [pad_id] * (width - len(b["input_ids"])) for b in batch]
        lab = [b["labels"] + [-100] * (width - len(b["labels"])) for b in batch]
        att = [[1] * len(b["input_ids"]) + [0] * (width - len(b["input_ids"])) for b in batch]
        return {"input_ids": torch.tensor(ids), "labels": torch.tensor(lab),
                "attention_mask": torch.tensor(att)}  # fmt: skip

    return fn


def train_one(model, n, seed, settings, gold_path=data.GOLD, out_dir=None):
    examples = training_examples(n, seed, gold_path)  # fails before any model loading
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        Trainer,
        TrainingArguments,
        set_seed,
    )

    set_seed(seed)
    out = adapter_dir(out_dir or data.ROOT / settings.get("out_dir", "adapters"), model,
                      len(examples), seed)
    path = cfg.resolve_model(model)
    tok = AutoTokenizer.from_pretrained(path)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    cuda = torch.cuda.is_available()
    base = AutoModelForCausalLM.from_pretrained(path, dtype=torch.float32)
    lora = LoraConfig(
        r=settings["lora_r"], lora_alpha=settings["lora_alpha"],
        lora_dropout=settings["lora_dropout"], target_modules=settings["target_modules"],
        task_type="CAUSAL_LM",
    )  # fmt: skip
    checkpointing = bool(settings.get("gradient_checkpointing", False))
    if checkpointing:
        base.enable_input_require_grads()  # lets gradients reach the adapters through checkpoints
    peft_model = get_peft_model(base, lora)
    rows = [encode(tok, e, settings["max_len"]) for e in examples]
    per_step = settings["batch_size"] * settings["grad_accum"]
    steps_per_epoch = math.ceil(len(rows) / per_step)
    max_steps = max(settings["epochs"] * steps_per_epoch, settings.get("min_steps", 0))
    args = TrainingArguments(
        output_dir=str(out / "_trainer"), per_device_train_batch_size=settings["batch_size"],
        gradient_accumulation_steps=settings["grad_accum"], learning_rate=settings["lr"],
        max_steps=max_steps, warmup_steps=int(settings.get("warmup_ratio", 0.0) * max_steps),
        weight_decay=settings.get("weight_decay", 0.0), lr_scheduler_type="cosine",
        logging_steps=10, save_strategy="no", report_to=[], seed=seed, data_seed=seed,
        fp16=cuda, use_cpu=not cuda, remove_unused_columns=False,
        gradient_checkpointing=checkpointing,
        gradient_checkpointing_kwargs={"use_reentrant": False} if checkpointing else None,
    )  # fmt: skip
    t0 = time.perf_counter()
    trainer = Trainer(model=peft_model, args=args, train_dataset=rows,
                      data_collator=_collate(tok.pad_token_id))  # fmt: skip
    result = trainer.train()
    peft_model.save_pretrained(out)
    shutil.rmtree(out / "_trainer", ignore_errors=True)
    info = {
        "model": cfg.model_name(model), "base": str(path), "n_train": len(examples),
        "seed": seed, "train_ids": [e.id for e in examples], "max_steps": max_steps,
        "train_loss": result.training_loss, "seconds": round(time.perf_counter() - t0, 1),
        "settings": settings, "gold": str(gold_path),
    }  # fmt: skip
    (out / "run_info.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    print(f"saved {out} (n={len(examples)}, seed={seed}, steps={max_steps}, "
          f"loss={result.training_loss:.4f})", file=sys.stderr)  # fmt: skip
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--n", type=int, nargs="*", help="training sizes (default: configs/lora.yaml)")
    ap.add_argument("--seed", type=int, nargs="*", help="seeds (default: configs/lora.yaml)")
    ap.add_argument("--matrix", action="store_true", help="every size x seed in the config")
    ap.add_argument("--gold", default=str(data.GOLD), help="gold jsonl (smoke tests only)")
    ap.add_argument("--out-dir", help="where adapters go (default: adapters/)")
    ap.add_argument("--max-steps", type=int, help="override the step count (smoke tests)")
    args = ap.parse_args(argv)
    if not Path(args.gold).exists():
        print(f"error: {args.gold} does not exist yet, so there is nothing to train on.\n"
              "LoRA needs Keegan's gold labels (data/gold/gold_v1.jsonl, one row per sentence "
              "with `id` and `gold`). The few-shot system runs without them:\n"
              "  python -m prereq.llm.run --system fewshot --model qwen2.5-coder-1.5b "
              "--split dev", file=sys.stderr)  # fmt: skip
        return 2
    settings = cfg.system_config("lora")["train"]
    if args.max_steps is not None:
        settings.update(epochs=0, min_steps=args.max_steps)
    sizes = args.n or (settings["sizes"] if args.matrix else [max(settings["sizes"])])
    seeds = args.seed if args.seed is not None else (settings["seeds"] if args.matrix else [0])
    try:
        for n in sizes:
            for seed in seeds:
                train_one(args.model, n, seed, settings, args.gold, args.out_dir)
    except data.MissingGold as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
