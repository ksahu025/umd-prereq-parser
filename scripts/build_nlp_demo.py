"""Build the static NLP demo page: app/nlp_demo/index.html.

    python scripts/build_nlp_demo.py

Reads the committed prediction files (experiments/preds), gold_v1, the catalog and the
results tables, runs the rule tokenizer and parser, scores every prediction with the same
SymPy equivalence check the report uses, finds a counterexample transcript for every wrong
prediction, and writes one self-contained HTML file (data inlined, no network, no GPU).
Open the result by double-clicking it.
"""

from __future__ import annotations

import csv
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from prereq import executor  # noqa: E402
from prereq.baseline.rules import parse_rules_debug  # noqa: E402
from prereq.baseline.textnorm import clean_text  # noqa: E402
from prereq.baseline.tokenize import tokenize  # noqa: E402
from prereq.eval._dsl import dsl  # noqa: E402
from prereq.eval.equiv import equivalent  # noqa: E402
from prereq.eval.universe import SimpleUniverse  # noqa: E402
from prereq.llm.data import Example  # noqa: E402
from prereq.llm.dsl import SPEC  # noqa: E402
from prereq.llm.prompts import LORA_INSTRUCTION, _cosine, features, select_examples  # noqa: E402

PRED = ROOT / "experiments/preds"
OUT = ROOT / "app/nlp_demo/index.html"
TEMPLATE = ROOT / "app/nlp_demo/template.html"
M = "qwen2.5-coder-1.5b"

# key -> (prediction file stem without split, display name)
SYSTEMS = {
    "rules": "regex__rules_v1__n0__s0",
    "fewshot": f"fewshot__{M}__n259__s0",
    "lora": f"lora__{M}__n259__s0",
    "lora_s1": f"lora__{M}__n259__s1",
    "lora_s2": f"lora__{M}__n259__s2",
    "lora_cd": f"lora_cd__{M}__n259__s0",
    "lora_n50": f"lora__{M}__n50__s0",
    "lora_n100": f"lora__{M}__n100__s0",
    "lora_n200": f"lora__{M}__n200__s0",
    "lora_llama": "lora__llama-3.2-1b__n259__s0",
    "lora_05b": "lora__qwen2.5-0.5b__n259__s0",
    "lora_cd_llama": "lora_cd__llama-3.2-1b__n259__s0",
    "fewshot_llama": "fewshot__llama-3.2-1b__n259__s0",
    "fewshot_05b": "fewshot__qwen2.5-0.5b__n259__s0",
}


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def valid(f):
    return isinstance(f, str) and dsl.is_valid(f)


def verdict(pred, gold, universe):
    """'eq', 'neq', 'invalid', 'missing' or 'undecided'."""
    if pred is None:
        return "missing"
    if not valid(pred):
        return "invalid"
    if dsl.canonical(pred) == dsl.canonical(gold):
        return "eq"
    r = equivalent(pred, gold, universe, 10.0)
    return {True: "eq", False: "neq", None: "undecided"}[r]


def same(a, b, universe):
    if not (valid(a) and valid(b)):
        return False
    return dsl.canonical(a) == dsl.canonical(b) or equivalent(a, b, universe, 10.0) is True


def counterexample(gold, pred, universe, seed):
    """A transcript on which gold and pred give different verdicts, or None."""
    g, p = dsl.parse(gold), dsl.parse(pred)
    atoms = dsl.atoms(g) | dsl.atoms(p)
    rng = random.Random(seed)
    best = None
    for _ in range(4000):
        t = executor.random_transcript(rng, atoms, universe)
        eg, ep = executor.evaluate(g, t, universe), executor.evaluate(p, t, universe)
        if eg != ep:
            size = len(t["courses"]) + len(t["in_progress"]) + len(t["flags"])
            if best is None or size < best[0]:
                best = (size, t, eg, ep)
                if size <= 2:
                    break
    if best is None:
        return None
    _, t, eg, ep = best
    # Greedy shrink: drop each course, enrollment or flag the disagreement does not need.
    t = {"courses": dict(t["courses"]), "in_progress": list(t["in_progress"]),
         "flags": list(t["flags"])}  # fmt: skip

    def differs(x):
        return executor.evaluate(g, x, universe) != executor.evaluate(p, x, universe)

    for c in sorted(t["courses"]):
        trial = {**t, "courses": {k: v for k, v in t["courses"].items() if k != c}}
        if differs(trial):
            t = trial
    for c in list(t["in_progress"]):
        trial = {**t, "in_progress": [k for k in t["in_progress"] if k != c]}
        if differs(trial):
            t = trial
    for f in list(t["flags"]):
        trial = {**t, "flags": [k for k in t["flags"] if k != f]}
        if differs(trial):
            t = trial
    return {"t": t, "gold": executor.evaluate(g, t, universe),
            "pred": executor.evaluate(p, t, universe)}  # fmt: skip


def token_spans(text):
    """Rule tokenizer output with character offsets in the cleaned text."""
    out, pos = [], 0
    for tok in tokenize(text):
        start = text.find(tok.text, pos)
        if start < 0:
            continue
        end = start + len(tok.text)
        out.append([tok.kind, tok.value, start, end])
        pos = end
    return out


def main():
    universe = SimpleUniverse.from_jsonl(ROOT / "data/catalog/courses.jsonl")
    catalog = {r["code"]: r["title"] for r in read_jsonl(ROOT / "data/catalog/courses.jsonl")}
    gold_rows = read_jsonl(ROOT / "data/gold/gold_v1.jsonl")
    train_pool = [
        Example(r["id"], r["text"], r["gold"]) for r in gold_rows if r["split"] == "train"
    ]
    train_by_id = {e.id: e for e in train_pool}

    preds = {}
    for key, stem in SYSTEMS.items():
        preds[key] = {}
        for split in ("dev", "test"):
            path = PRED / f"{stem}__{split}.jsonl"
            if path.exists():
                for r in read_jsonl(path):
                    preds[key][r["id"]] = r

    rows, used_train, codes = [], set(), set()
    held = [r for r in gold_rows if r["split"] in ("dev", "test")]
    for i, g in enumerate(held):
        text = clean_text(g["text"])
        gold = g["gold"]
        rules_out, fired = parse_rules_debug(g["text"])
        row = {
            "id": g["id"], "course": g["course"], "dept": g["dept"], "split": g["split"],
            "bucket": g.get("bucket", ""), "amb": bool(g.get("ambiguous")),
            "text": text, "gold": gold, "tokens": token_spans(text), "fired": fired,
            "sys": {},
        }  # fmt: skip
        codes |= dsl.course_codes(dsl.parse(gold))
        for key in SYSTEMS:
            p = preds[key].get(g["id"])
            if p is None:
                continue
            pred = p.get("pred")
            v = verdict(pred, gold, universe)
            entry = {"pred": pred, "v": v}
            if v == "eq" and dsl.canonical(pred) != dsl.canonical(gold):
                entry["rew"] = True  # equivalent, but written differently
            raw = p.get("raw")
            if isinstance(raw, str) and raw.strip() != (pred or "").strip():
                entry["raw"] = raw[:600]
            if p.get("repaired"):
                entry["rep"] = True
            if v == "neq" and key in ("rules", "fewshot", "lora", "lora_cd"):
                ce = counterexample(gold, pred, universe, int(g["id"][1:]))
                if ce:
                    entry["ce"] = ce
            if valid(pred):
                codes |= dsl.course_codes(dsl.parse(pred))
            row["sys"][key] = entry
        # few-shot: the 8 retrieved train examples, most similar last (as in the prompt)
        shots = select_examples(g["text"], train_pool, 8)
        q = features(g["text"])
        row["shots"] = [[e.id, round(_cosine(q, features(e.text)), 3)] for e in shots]
        used_train |= {e.id for e in shots}
        # hybrid router: LoRA if its 3 seeds agree, else rules
        s = row["sys"]
        lp = [s.get(k, {}).get("pred") for k in ("lora", "lora_s1", "lora_s2")]
        seeds_agree = same(lp[0], lp[1], universe) and same(lp[0], lp[2], universe)
        rules_lora = same(s["rules"]["pred"], lp[0], universe)
        pick = "lora" if seeds_agree else "rules"
        row["hyb"] = {"agree3": seeds_agree, "rl": rules_lora, "pick": pick,
                      "ok": s[pick]["v"] == "eq"}  # fmt: skip
        rows.append(row)
        if i % 40 == 0:
            print(f"{i}/{len(held)}", file=sys.stderr)

    train = {i: {"text": train_by_id[i].text, "gold": train_by_id[i].formula} for i in used_train}
    curve = list(csv.DictReader(open(ROOT / "experiments/results/curve.csv", encoding="utf-8")))
    titles = {c: catalog[c] for c in sorted(codes) if c in catalog}
    grammar = (ROOT / "src/prereq/prereq.lark").read_text(encoding="utf-8")

    # sanity: headline numbers on test must match Table 3 (seed 0 / single runs)
    test = [r for r in rows if r["split"] == "test"]
    for key in ("rules", "fewshot", "lora", "lora_cd", "lora_llama", "lora_05b", "lora_cd_llama"):
        acc = sum(r["sys"][key]["v"] == "eq" for r in test) / len(test)
        print(f"test {key}: {acc:.3f}", file=sys.stderr)
    print("hybrid test:", sum(r["hyb"]["ok"] for r in test) / len(test), file=sys.stderr)

    rule_doc = {}
    for line in (ROOT / "src/prereq/baseline/rules.py").read_text(encoding="utf-8").splitlines():
        m = re.match(r"(R\d+): (.*)", line)
        if m:
            rule_doc[m.group(1)] = m.group(2).replace("``", '"')
    data = {
        "rows": rows, "rules": rule_doc, "spec": SPEC, "lora_instr": LORA_INSTRUCTION,
        "train": train, "curve": curve, "titles": titles, "grammar": grammar,
    }  # fmt: skip
    blob = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8").replace("/*__DATA__*/null", blob)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(html) / 1e6:.1f} MB)", file=sys.stderr)


if __name__ == "__main__":
    main()
