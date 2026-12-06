"""Predict DSL formulas with a local LLM: few-shot, LoRA, or LoRA + grammar.

Python:

    from prereq.llm.run import predict
    predict(["Minimum grade of C- in CMSC216."], system="fewshot", model="qwen2.5-coder-1.5b")

Command line (writes experiments/preds/{system}__{model}__n{N}__s{seed}__{split}.jsonl):

    python -m prereq.llm.run --system fewshot --model qwen2.5-coder-1.5b --split dev
    python -m prereq.llm.run --system lora --model qwen2.5-coder-1.5b --split test \\
        --adapter adapters/qwen2.5-coder-1.5b__n259__s0
    python -m prereq.llm.run --system lora_cd --model qwen2.5-coder-1.5b --split test \\
        --adapter adapters/qwen2.5-coder-1.5b__n259__s0

N in the filename is the number of labelled train sentences the system learned from: the
few-shot example pool, or the adapter's training size (read from its run_info.json).
--limit 20 runs the first 20 sentences only, for a quick check; the file name then ends in
__{split}-first20 so it is never mistaken for a full run (the scorer skips it).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from prereq.llm import config as cfg
from prereq.llm import data, prompts
from prereq.llm.dsl import USING_STUB
from prereq.llm.postprocess import clean

PREDS_DIR = data.ROOT / "experiments/preds"


def preds_filename(system, model, n_train, seed, split):
    """{system}__{model}__n{N}__s{seed}__{split}.jsonl, the name prereq.eval.curve expects."""
    if system not in cfg.SYSTEMS:
        raise ValueError(f"unknown system {system!r}")
    return f"{system}__{cfg.model_name(model)}__n{int(n_train)}__s{int(seed)}__{split}.jsonl"


def adapter_info(adapter):
    """run_info.json written next to an adapter by train_lora, or {}."""
    if not adapter:
        return {}
    p = Path(adapter) / "run_info.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


class Backend:
    """Model calls behind one seam, so tests can swap in a fake without torch."""

    def __init__(self, model, adapter=None, dtype="auto"):
        from prereq.llm import models

        self._m = models
        self.model, self.tok = models.load(cfg.resolve_model(model), adapter, dtype)

    def render(self, messages):
        return self._m.render(self.tok, messages)

    def generate(self, prompts_, max_new_tokens, batch_size, constrained):
        if constrained:
            from prereq.llm import constrained as cd

            return cd.generate(self.model, self.tok, prompts_, max_new_tokens)
        return self._m.generate(self.model, self.tok, prompts_, max_new_tokens, batch_size)


def build_messages(texts, system, examples=None, k=8):
    if system == "fewshot":
        return [prompts.fewshot_messages(t, prompts.select_examples(t, examples or [], k))
                for t in texts]  # fmt: skip
    return [prompts.lora_messages(t) for t in texts]


def predict_records(texts, system, model, adapter=None, constrained=False, seed=0, *,
                    examples=None, settings=None, backend=None):  # fmt: skip
    """Like predict(), but returns dicts with the raw generation and the repair outcome."""
    if system not in cfg.SYSTEMS:
        raise ValueError(f"unknown system {system!r}, expected one of {cfg.SYSTEMS}")
    if system in ("lora", "lora_cd") and not adapter:
        raise ValueError(f"system {system!r} needs an adapter (see prereq.llm.train_lora)")
    if adapter and backend is None and not (Path(adapter) / "adapter_config.json").exists():
        raise FileNotFoundError(f"no LoRA adapter at {adapter} (adapter_config.json is missing)")
    constrained = constrained or system == "lora_cd"
    settings = settings if settings is not None else cfg.system_config(system)
    if system == "fewshot" and examples is None:
        labels, _ = data.load_labels(settings.get("labels", "auto"))
        examples = data.train_examples(labels, settings.get("n_train"), seed)

    from prereq.llm.models import seed_everything

    seed_everything(seed)
    backend = backend or Backend(model, adapter, settings.get("dtype", "auto"))
    msgs = build_messages(texts, system, examples, settings.get("k", 8))
    rendered = [backend.render(m) for m in msgs]
    raws = backend.generate(rendered, settings.get("max_new_tokens", 160),
                            settings.get("batch_size", 8), constrained)  # fmt: skip
    out = []
    for raw in raws:
        pred, valid = clean(raw)
        out.append({"pred": pred, "valid": valid, "raw": raw, "repaired": pred != raw.strip()})
    return out


def predict(texts, system, model, adapter=None, constrained=False, seed=0) -> list[str]:
    """One formula string per text. Invalid outputs are returned as cleaned strings; the
    scorer counts them as invalid. system: fewshot, lora or lora_cd (lora_cd implies
    constrained=True). model: a key in configs/models.yaml, a local path or an HF id."""
    return [r["pred"] for r in predict_records(texts, system, model, adapter, constrained, seed)]


def run_split(system, model, split, adapter=None, seed=0, n_train=None, limit=None,
              out_dir=PREDS_DIR, settings=None, backend=None, constrained=False):  # fmt: skip
    settings = dict(settings if settings is not None else cfg.system_config(system))
    rows = data.split_rows(split, limit=limit)
    examples = None
    if system == "fewshot":
        if n_train is not None:
            settings["n_train"] = n_train
        labels, source = data.load_labels(settings.get("labels", "auto"))
        examples = data.train_examples(labels, settings.get("n_train"), seed)
        n = len(examples)
        print(f"few-shot pool: {n} labelled train sentences from {source}", file=sys.stderr)
    else:
        info = adapter_info(adapter)
        n = info.get("n_train", n_train)
        if n is None:
            raise ValueError("cannot tell the adapter's training size: no run_info.json in "
                             f"{adapter}; pass --n")  # fmt: skip
    t0 = time.perf_counter()
    recs = predict_records([r["text"] for r in rows], system, model, adapter, constrained, seed,
                           examples=examples, settings=settings, backend=backend)  # fmt: skip
    name = preds_filename(system, model, n, seed, split)
    if limit:
        name = name.replace(f"__{split}.jsonl", f"__{split}-first{limit}.jsonl")
    out_rows = [{
        "id": r["id"], "system": system, "model": cfg.model_name(model), "n_train": n,
        "seed": seed, "pred": rec["pred"], "valid": rec["valid"], "raw": rec["raw"],
        "repaired": rec["repaired"],
    } for r, rec in zip(rows, recs, strict=True)]  # fmt: skip
    path = data.write_jsonl(Path(out_dir) / name, out_rows)
    valid = sum(r["valid"] for r in out_rows)
    print(f"{path}: {len(out_rows)} rows, {valid} valid, "
          f"{sum(r['repaired'] for r in out_rows)} repaired, "
          f"{time.perf_counter() - t0:.0f}s", file=sys.stderr)  # fmt: skip
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--system", required=True, choices=cfg.SYSTEMS)
    ap.add_argument("--model", required=True,
                    help="key in configs/models.yaml, a local folder or an HF id")  # fmt: skip
    ap.add_argument("--split", required=True, choices=data.SPLIT_NAMES)
    ap.add_argument("--adapter", help="LoRA adapter folder (lora, lora_cd)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n", type=int, help="few-shot: size of the example pool (default: all)")
    ap.add_argument("--k", type=int, help="few-shot: examples per prompt")
    ap.add_argument("--labels", choices=["auto", "gold", "drafts"], help="few-shot label source")
    ap.add_argument("--limit", type=int, help="only the first N sentences of the split")
    ap.add_argument("--batch-size", type=int)
    ap.add_argument("--max-new-tokens", type=int)
    ap.add_argument("--out-dir", default=str(PREDS_DIR))
    args = ap.parse_args(argv)
    settings = cfg.system_config(args.system)
    for key, val in (("k", args.k), ("labels", args.labels), ("batch_size", args.batch_size),
                     ("max_new_tokens", args.max_new_tokens)):  # fmt: skip
        if val is not None:
            settings[key] = val
    if USING_STUB:
        print("note: checking outputs with dsl_stub.py, since src/prereq/dsl.py is not merged yet",
              file=sys.stderr)  # fmt: skip
    try:
        run_split(args.system, args.model, args.split, args.adapter, args.seed, args.n,
                  args.limit, args.out_dir, settings)  # fmt: skip
    except data.MissingGold as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
