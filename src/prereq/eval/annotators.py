"""How often do two annotators write formulas that mean the same thing?

This is the annotator-agreement report for docs/agreement.md. The transcript-based metric
for scoring systems is in agreement.py.

    python -m prereq.eval.annotators --a data/gold/labels_keegan.jsonl \\
        --b data/gold/labels_madhur.jsonl --universe data/catalog/courses.jsonl \\
        --out docs/agreement_rows.csv

Both files hold one record per line with an `id` and a `gold` formula, as in gold_v1.jsonl.
Only ids present in both files are compared. The agreement rate is the share of those ids
whose two formulas are logically equivalent, with a 95% Wilson interval. Exact match after
canonicalization is reported next to it, because the gap between the two is the part of the
disagreement that is only notation.

The CSV lists every pair that is not equivalent, with the sentence, for the settling round.
Rows where either annotator set `ambiguous` are counted but not excluded.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from prereq.eval._dsl import USING_STUB, dsl
from prereq.eval.equiv import equivalent
from prereq.eval.score import read_jsonl, wilson
from prereq.eval.universe import SimpleUniverse

OUT_FIELDS = ["id", "text", "a", "b", "status", "ambiguous"]


def _index(path):
    rows = {}
    for r in read_jsonl(path):
        if r["id"] in rows:
            raise ValueError(f"{path}: duplicate id {r['id']}")
        rows[r["id"]] = r
    return rows


def compare(a_rows, b_rows, universe=None, timeout=10.0, field="gold"):
    """One dict per shared id: status is exact, equivalent, different, undecided or invalid."""
    out = []
    for i in sorted(set(a_rows) & set(b_rows)):
        a, b = a_rows[i].get(field), b_rows[i].get(field)
        if not (dsl.is_valid(a) and dsl.is_valid(b)):
            status = "invalid"
        elif dsl.canonical(a) == dsl.canonical(b):
            status = "exact"
        else:
            eq = equivalent(a, b, universe, timeout)
            status = "undecided" if eq is None else "equivalent" if eq else "different"
        out.append({
            "id": i,
            "text": a_rows[i].get("text") or b_rows[i].get("text", ""),
            "a": a,
            "b": b,
            "status": status,
            "ambiguous": bool(a_rows[i].get("ambiguous") or b_rows[i].get("ambiguous")),
        })  # fmt: skip
    return out


def summarize(rows):
    n = len(rows)
    count = {s: sum(r["status"] == s for r in rows) for s in
             ("exact", "equivalent", "different", "undecided", "invalid")}  # fmt: skip
    agreed = count["exact"] + count["equivalent"]
    lo, hi = wilson(agreed, n)
    return {
        "n": n,
        "agree": agreed / n if n else float("nan"),
        "agree_lo": lo,
        "agree_hi": hi,
        "exact": count["exact"] / n if n else float("nan"),
        **{f"n_{k}": v for k, v in count.items()},
        "n_ambiguous": sum(r["ambiguous"] for r in rows),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--a", required=True, help="first annotator's jsonl")
    ap.add_argument("--b", required=True, help="second annotator's jsonl")
    ap.add_argument("--universe", help="courses jsonl, needed to expand WILD")
    ap.add_argument("--field", default="gold", help="field holding the formula")
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--out", help="write the pairs that are not exact matches to this CSV")
    args = ap.parse_args(argv)

    if USING_STUB:
        print("note: using src/prereq/eval/dsl_stub.py, since src/prereq/dsl.py is not merged yet",
              file=sys.stderr)  # fmt: skip
    uni = SimpleUniverse.from_jsonl(args.universe) if args.universe else None
    rows = compare(_index(args.a), _index(args.b), uni, args.timeout, args.field)
    if not rows:
        print("no ids in common", file=sys.stderr)
        return 1
    s = summarize(rows)
    print(f"compared {s['n']} sentences: {args.a} vs {args.b}")
    print(f"agree (equivalent): {100 * s['agree']:.1f}%  "
          f"95% CI {100 * s['agree_lo']:.0f}-{100 * s['agree_hi']:.0f}%")  # fmt: skip
    print(f"exact after canonicalization: {100 * s['exact']:.1f}%")
    print(f"exact {s['n_exact']}, equivalent {s['n_equivalent']}, different {s['n_different']}, "
          f"undecided {s['n_undecided']}, invalid {s['n_invalid']}, ambiguous {s['n_ambiguous']}")
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=OUT_FIELDS)
            w.writeheader()
            w.writerows(r for r in rows if r["status"] != "exact")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
