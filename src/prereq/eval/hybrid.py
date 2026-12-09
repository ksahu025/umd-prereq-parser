# ruff: noqa: E501
"""Rules + LoRA hybrid analysis (exploratory, not part of the report tables).

    python -m prereq.eval.hybrid --out experiments/hybrid

Reads the committed prediction files, scores rules and the Qwen2.5-Coder-1.5B N=259 LoRA
(3 seeds, free and grammar-constrained) against gold_v1, then:
  1. agreement table (both right / only rules / only LoRA / both wrong) and the oracle ceiling,
  2. simple routers that only use signals available without gold, chosen on dev, reported on test,
  3. a per-row CSV for error analysis.
No GPU, no retraining: everything comes from experiments/preds.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from prereq.eval._dsl import dsl
from prereq.eval.equiv import equivalent
from prereq.eval.score import read_jsonl
from prereq.eval.universe import SimpleUniverse

PRED = Path("experiments/preds")
RULES = "regex__rules_v1__n0__s0__{split}.jsonl"
LORA = "{sys}__qwen2.5-coder-1.5b__n259__s{seed}__{split}.jsonl"
SEEDS = (0, 1, 2)


def load(name):
    return {r["id"]: r for r in read_jsonl(PRED / name)}


def valid(f):
    return isinstance(f, str) and dsl.is_valid(f)


def same(a, b, universe):
    """Gold-free agreement between two predictions (True only if proved equivalent)."""
    if not (valid(a) and valid(b)):
        return False
    if dsl.canonical(a) == dsl.canonical(b):
        return True
    return equivalent(a, b, universe, 10.0) is True


def correct(pred, gold, universe):
    if not valid(pred):
        return False
    if dsl.canonical(pred) == dsl.canonical(gold):
        return True
    return equivalent(pred, gold, universe, 10.0) is True


def build_rows(split, golds, universe, system):
    rules = load(RULES.format(split=split))
    loras = [load(LORA.format(sys=system, seed=s, split=split)) for s in SEEDS]
    rows = []
    for g in golds:
        if g["split"] != split:
            continue
        r = rules.get(g["id"], {}).get("pred")
        ls = [m.get(g["id"], {}).get("pred") for m in loras]
        text = g["text"]
        row = {
            "id": g["id"], "split": split, "dept": g["dept"], "bucket": g.get("bucket", ""),
            "text": text, "gold": g["gold"], "rules": r,
            "rules_ok": correct(r, g["gold"], universe),
            "rules_valid": valid(r),
            "rules_other": isinstance(r, str) and "OTHER" in r,
            "rules_misc": isinstance(r, str) and "OTHER(MISC)" in r,
            "n_words": len(text.split()),
            "has_list": bool(re.search(r"\b(one|two|three|four) of\b|\bany of\b|\bfollowing\b", text, re.I)),
        }  # fmt: skip
        for s, p in zip(SEEDS, ls, strict=True):
            row[f"lora{s}"] = p
            row[f"lora{s}_ok"] = correct(p, g["gold"], universe)
        row["lora_valid"] = valid(ls[0])
        row["seeds_agree"] = same(ls[0], ls[1], universe) and same(ls[0], ls[2], universe)
        row["rules_eq_lora"] = [same(r, p, universe) for p in ls]
        rows.append(row)
    return rows


# A router sees one row and a seed and returns "rules" or "lora". Only gold-free signals.
ROUTERS = {
    "rules only": lambda r, s: "rules",
    "LoRA only": lambda r, s: "lora",
    "LoRA if rules invalid": lambda r, s: "lora" if not r["rules_valid"] else "rules",
    "LoRA if rules has OTHER(MISC)": lambda r, s: "lora" if r["rules_misc"] or not r["rules_valid"] else "rules",
    "LoRA if rules has any OTHER": lambda r, s: "lora" if r["rules_other"] or not r["rules_valid"] else "rules",
    "LoRA if rules OTHER(MISC) and seeds agree": lambda r, s: "lora" if (r["rules_misc"] or not r["rules_valid"]) and r["seeds_agree"] else "rules",
    "LoRA if seeds agree, else rules": lambda r, s: "lora" if r["seeds_agree"] else "rules",
    "rules if list phrasing, else LoRA": lambda r, s: "rules" if r["has_list"] else "lora",
    "LoRA if >40 words": lambda r, s: "lora" if r["n_words"] > 40 else "rules",
    "LoRA if <=12 words": lambda r, s: "lora" if r["n_words"] <= 12 else "rules",
}  # fmt: skip


def acc(rows, router):
    """Mean accuracy over the 3 LoRA seeds (rules is deterministic)."""
    per_seed = []
    for s in SEEDS:
        hits = sum(r["rules_ok"] if router(r, s) == "rules" else r[f"lora{s}_ok"] for r in rows)
        per_seed.append(hits / len(rows))
    frac_lora = sum(router(r, 0) == "lora" for r in rows) / len(rows)
    return sum(per_seed) / len(per_seed), per_seed, frac_lora


def agreement(rows):
    out = []
    for s in SEEDS:
        a = sum(r["rules_ok"] and r[f"lora{s}_ok"] for r in rows)
        ro = sum(r["rules_ok"] and not r[f"lora{s}_ok"] for r in rows)
        lo = sum(not r["rules_ok"] and r[f"lora{s}_ok"] for r in rows)
        w = sum(not r["rules_ok"] and not r[f"lora{s}_ok"] for r in rows)
        out.append((a, ro, lo, w))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default="data/gold/gold_v1.jsonl")
    ap.add_argument("--universe", default="data/catalog/courses.jsonl")
    ap.add_argument("--out", default="experiments/hybrid")
    args = ap.parse_args(argv)
    golds = read_jsonl(args.gold)
    universe = SimpleUniverse.from_jsonl(args.universe)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {}
    for system in ("lora", "lora_cd"):
        for split in ("dev", "test"):
            rows = build_rows(split, golds, universe, system)
            key = f"{system}/{split}"
            report[key] = {
                "n": len(rows),
                "agreement_per_seed": agreement(rows),
                "routers": {name: acc(rows, fn) for name, fn in ROUTERS.items()},
                "oracle": sum(
                    sum(r["rules_ok"] or r[f"lora{s}_ok"] for r in rows) / len(rows) for s in SEEDS
                ) / len(SEEDS),
                "oracle_any_seed": sum(
                    r["rules_ok"] or any(r[f"lora{s}_ok"] for s in SEEDS) for r in rows
                ) / len(rows),
            }  # fmt: skip
            with (out / f"rows_{system}_{split}.jsonl").open("w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n")
    (out / "summary.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    for key, rep in report.items():
        print(f"\n== {key} (n={rep['n']}) ==")
        print(
            "agreement per seed (both right, rules only, LoRA only, both wrong):",
            rep["agreement_per_seed"],
        )
        print(
            f"oracle (per seed mean) {100 * rep['oracle']:.1f}%  oracle any seed {100 * rep['oracle_any_seed']:.1f}%"
        )
        for name, (m, ps, fl) in rep["routers"].items():
            print(
                f"  {name:45s} {100 * m:5.1f}%  seeds {[round(100 * p, 1) for p in ps]}  to LoRA {100 * fl:.0f}%"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
