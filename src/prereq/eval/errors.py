"""List the wrong predictions with automatic tags, ready for hand coding.

    python -m prereq.eval.errors --pred experiments/preds/*__test.jsonl \\
        --gold data/gold/gold_v1.jsonl --split test --universe data/catalog/courses.jsonl \\
        --per-file 10 --out experiments/results/errors.csv

Every prediction that is not equivalent to its gold formula becomes one row, with the
sentence, both formulas and a `tags` column filled in by comparing the two trees. The
`category` and `note` columns are left empty for the person coding the errors. The tags
are a head start, not the taxonomy: docs/error_taxonomy.md says how to turn them into
the final categories.

Tags: invalid, missing, undecided, missing_course, extra_course, grade_dropped, grade_added,
grade_changed, concurrent_mismatch, label_missing, label_extra, wild_mismatch, nof_count,
structure. `structure` means both formulas name the same courses, grades and labels and still
differ, which is almost always a wrong AND/OR grouping.
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
from collections import Counter
from pathlib import Path

from prereq.eval._dsl import USING_STUB, dsl
from prereq.eval.equiv import equivalent
from prereq.eval.score import read_jsonl
from prereq.eval.universe import SimpleUniverse

FIELDS = ["file", "id", "system", "model", "n_train", "seed", "bucket", "dept", "text", "gold",
          "pred", "status", "tags", "category", "note"]  # fmt: skip


def _facts(node, out=None):
    """Courses with their (grade, concurrent) uses, label atoms, WILD ranges and NOF sizes."""
    if out is None:
        out = {"courses": {}, "labels": set(), "wilds": set(), "nofs": []}
    op = node["op"]
    if op == "COURSE":
        uses = out["courses"].setdefault(node["code"], set())
        uses.add((node.get("min_grade"), bool(node.get("concurrent"))))
    elif op == "WILD":
        out["wilds"].add((node["dept"], node["min_level"], node["max_level"]))
    elif op in ("PERMISSION", "STANDING", "OTHER"):
        out["labels"].add(f"{op}:{node['label']}")
    else:
        if op == "NOF":
            out["nofs"].append(node["n"])
        for arg in node["args"]:
            _facts(arg, out)
    return out


def tag_pair(gold, pred):
    """Tags for two valid formulas that are known not to be equivalent."""
    g, p = _facts(dsl.parse(gold)), _facts(dsl.parse(pred))
    tags = []
    if set(g["courses"]) - set(p["courses"]):
        tags.append("missing_course")
    if set(p["courses"]) - set(g["courses"]):
        tags.append("extra_course")
    for code in sorted(set(g["courses"]) & set(p["courses"])):
        gu, pu = g["courses"][code], p["courses"][code]
        if gu == pu:
            continue
        gg, pg = {x for x, _ in gu}, {x for x, _ in pu}
        if gg != pg:
            if gg != {None} and pg == {None}:
                tags.append("grade_dropped")
            elif gg == {None} and pg != {None}:
                tags.append("grade_added")
            else:
                tags.append("grade_changed")
        if {c for _, c in gu} != {c for _, c in pu}:
            tags.append("concurrent_mismatch")
    if g["labels"] - p["labels"]:
        tags.append("label_missing")
    if p["labels"] - g["labels"]:
        tags.append("label_extra")
    if g["wilds"] != p["wilds"]:
        tags.append("wild_mismatch")
    if sorted(g["nofs"]) != sorted(p["nofs"]):
        tags.append("nof_count")
    return list(dict.fromkeys(tags)) or ["structure"]


def collect(pred_path, gold_rows, universe=None, timeout=10.0):
    """Error rows for one predictions file."""
    preds = {r["id"]: r for r in read_jsonl(pred_path)}
    out = []
    for g in gold_rows:
        p = preds.get(g["id"], {})
        pred = p.get("pred")
        if not isinstance(pred, str):
            status, tags = "missing", ["missing"]
        elif not dsl.is_valid(pred):
            status, tags = "invalid", ["invalid"]
        else:
            eq = equivalent(pred, g["gold"], universe, timeout)
            if eq is True:
                continue
            status, tags = ("undecided", ["undecided"]) if eq is None else ("wrong", None)
            if tags is None:
                tags = tag_pair(g["gold"], pred)
        out.append({
            "file": Path(pred_path).name,
            "id": g["id"],
            "system": p.get("system", ""),
            "model": p.get("model", ""),
            "n_train": p.get("n_train", ""),
            "seed": p.get("seed", ""),
            "bucket": g.get("bucket", ""),
            "dept": g.get("dept", ""),
            "text": g.get("text", ""),
            "gold": g["gold"],
            "pred": pred if isinstance(pred, str) else "",
            "status": status,
            "tags": ";".join(tags),
            "category": "",
            "note": "",
        })  # fmt: skip
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--pred", nargs="+", required=True, help="predictions files")
    ap.add_argument("--gold", required=True)
    ap.add_argument("--split", help="only gold rows with this split")
    ap.add_argument("--universe", help="courses jsonl, needed to expand WILD")
    ap.add_argument("--per-file", type=int, default=0,
                    help="random sample of errors to keep per file, 0 for all")  # fmt: skip
    ap.add_argument("--seed", type=int, default=0, help="seed for the sample")
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--out", help="write the rows to this CSV")
    args = ap.parse_args(argv)

    if USING_STUB:
        print("note: using src/prereq/eval/dsl_stub.py, since src/prereq/dsl.py is not merged yet",
              file=sys.stderr)  # fmt: skip
    gold_rows = read_jsonl(args.gold)
    if args.split:
        gold_rows = [g for g in gold_rows if g.get("split") == args.split]
    uni = SimpleUniverse.from_jsonl(args.universe) if args.universe else None
    rows = []
    for path in args.pred:
        errs = collect(path, gold_rows, uni, args.timeout)
        if args.per_file and len(errs) > args.per_file:
            errs = random.Random(f"{args.seed}:{path}").sample(errs, args.per_file)
        rows += errs
    counts = Counter(t for r in rows for t in r["tags"].split(";"))
    print(f"{len(rows)} errors from {len(args.pred)} file(s)")
    for tag, n in counts.most_common():
        print(f"  {tag:<20} {n}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
