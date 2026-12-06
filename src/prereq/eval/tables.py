"""Write the report's results tables as markdown from the CSVs that curve.py produced.

    python -m prereq.eval.tables --results experiments/results

Table 3 (table3_main.md): one row per system and model, at its largest training size.
Table 4 (table4_groups.md): equivalence by bucket and by held-out department, same runs.

The interval in Table 3 is a 95% Wilson interval around the seed-averaged equivalence, treating
it as a share of the test sentences. The sd column is the spread over seeds, a different kind of
uncertainty, and it is blank when there is one seed.
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

from prereq.eval.score import wilson

SYSTEM_ORDER = ["regex", "fewshot", "lora", "lora_cd"]
SYSTEM_NAME = {
    "regex": "Rule parser",
    "fewshot": "Few-shot",
    "lora": "LoRA",
    "lora_cd": "LoRA + grammar",
}
NUMERIC = ["n_train", "n_seeds", "n", "valid", "exact", "equiv", "equiv_sd", "agree"]


def read_rows(path):
    rows = []
    with Path(path).open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            row = dict(r)
            for k in NUMERIC:
                if k in r:
                    row[k] = float(r[k]) if r[k] != "" else math.nan
            rows.append(row)
    return rows


def _order(system):
    return (SYSTEM_ORDER.index(system) if system in SYSTEM_ORDER else len(SYSTEM_ORDER), system)


def largest(rows):
    """Keep the largest training size for each (system, model)."""
    best = {}
    for r in rows:
        key = (r["system"], r["model"])
        if key not in best or r["n_train"] > best[key]:
            best[key] = r["n_train"]
    return [r for r in rows if r["n_train"] == best[(r["system"], r["model"])]]


def _pct(x, digits=1):
    return "" if x is None or math.isnan(x) else f"{100 * x:.{digits}f}"


def _md(header, body):
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(row) + " |" for row in body]
    return "\n".join(lines) + "\n"


def main_table(curve):
    rows = sorted(largest(curve), key=lambda r: (*_order(r["system"]), r["model"]))
    body = []
    for r in rows:
        lo, hi = wilson(round(r["equiv"] * r["n"]), int(r["n"]))
        body.append([
            SYSTEM_NAME.get(r["system"], r["system"]), r["model"], str(int(r["n_train"])),
            str(int(r["n_seeds"])), _pct(r["valid"]), _pct(r["exact"]),
            f"{_pct(r['equiv'])} ({_pct(lo)}, {_pct(hi)})", _pct(r["equiv_sd"]), _pct(r["agree"]),
        ])  # fmt: skip
    header = ["System", "Model", "Train n", "Seeds", "Valid %", "Exact %",
              "Equivalent % (95% CI)", "SD over seeds", "Agreement %"]  # fmt: skip
    return _md(header, body)


def group_table(groups, curve, which=("bucket", "heldout")):
    keep = {(r["system"], r["model"], r["n_train"]) for r in largest(curve)}
    rows = [r for r in groups if r["group"] in which
            and (r["system"], r["model"], r["n_train"]) in keep]  # fmt: skip
    cols = sorted({(r["system"], r["model"]) for r in rows}, key=lambda c: (*_order(c[0]), c[1]))
    cells = {}
    for r in rows:
        cells[(r["group"], r["value"], r["system"], r["model"])] = r
    keys = sorted({(r["group"], r["value"]) for r in rows},
                  key=lambda k: (which.index(k[0]), k[1]))  # fmt: skip
    header = ["Group", "Value", "n", *(f"{SYSTEM_NAME.get(s, s)} ({m})" for s, m in cols)]
    body = []
    for g, v in keys:
        n = next(int(cells[(g, v, s, m)]["n"]) for s, m in cols if (g, v, s, m) in cells)
        body.append([g, v, str(n),
                     *(_pct(cells[(g, v, s, m)]["equiv"]) if (g, v, s, m) in cells else ""
                       for s, m in cols)])  # fmt: skip
    return _md(header, body)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--results", default="experiments/results")
    ap.add_argument("--groups", nargs="*", default=["bucket", "heldout"],
                    choices=["bucket", "dept", "heldout"])  # fmt: skip
    args = ap.parse_args(argv)

    res = Path(args.results)
    curve = read_rows(res / "curve.csv")
    (res / "table3_main.md").write_text(main_table(curve), encoding="utf-8")
    print(f"wrote {res / 'table3_main.md'}")
    by_group = res / "by_group.csv"
    if by_group.exists():
        table = group_table(read_rows(by_group), curve, tuple(args.groups))
        (res / "table4_groups.md").write_text(table, encoding="utf-8")
        print(f"wrote {res / 'table4_groups.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
