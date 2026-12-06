"""Score every predictions file in a folder and build the results tables.

    python -m prereq.eval.curve --preds experiments/preds --gold data/gold/gold_v1.jsonl \\
        --split test --universe data/catalog/courses.jsonl --splits data/gold/splits.json \\
        --by bucket dept heldout --out experiments/results

Predictions files must be named {system}__{model}__n{N}__s{seed}__{split}.jsonl. Files for
another split, or with a name that does not fit, are skipped and listed on stderr.

It writes three CSVs to --out:
    runs.csv      one row per run and group: the numbers straight from the scorer
    curve.csv     overall results averaged over seeds, per system, model and training size
    by_group.csv  the same average, for each bucket, department or held-out group

The spread over seeds is a sample standard deviation, so it needs at least two seeds.
The Wilson interval in runs.csv comes from the test sentences of one run, and is a different
kind of uncertainty. Report both.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
from pathlib import Path

from prereq.eval.score import run

NAME = re.compile(
    r"^(?P<system>[a-z_]+)__(?P<model>.+)__n(?P<n_train>\d+)__s(?P<seed>\d+)__(?P<split>[a-z]+)$"
)
METRICS = ["valid", "exact", "equiv", "agree", "code_precision", "code_recall"]
RUN_FIELDS = [
    "system", "model", "n_train", "seed", "split", "group", "value", "n", "has_pred", "valid",
    "exact", "equiv", "equiv_lo", "equiv_hi", "undecided", "agree", "code_precision",
    "code_recall",
]  # fmt: skip
KEY = ["system", "model", "n_train"]
AGG_FIELDS = [
    "n_seeds", "n", "valid", "exact", "equiv", "equiv_sd", "agree", "code_precision",
    "code_recall",
]  # fmt: skip


def parse_name(path):
    m = NAME.match(Path(path).stem)
    if not m:
        return None
    meta = m.groupdict()
    meta["n_train"] = int(meta["n_train"])
    meta["seed"] = int(meta["seed"])
    return meta


def _mean(values):
    vals = [v for v in values if not math.isnan(v)]
    return sum(vals) / len(vals) if vals else math.nan


def _sd(values):
    vals = [v for v in values if not math.isnan(v)]
    return statistics.stdev(vals) if len(vals) > 1 else math.nan


def score_runs(preds_dir, gold, split="test", universe=None, by=(), timeout=10.0,
               heldout=None, use_equiv=True, transcripts=0):  # fmt: skip
    """Score each matching file. Returns (run rows, skipped file names)."""
    out, skipped = [], []
    for path in sorted(Path(preds_dir).glob("*.jsonl")):
        meta = parse_name(path)
        if meta is None or meta["split"] != split:
            skipped.append(path.name)
            continue
        _, summary = run(path, gold, split, universe, by, use_equiv, timeout, heldout=heldout,
                         transcripts=transcripts)  # fmt: skip
        for s in summary:
            row = {k: meta[k] for k in ("system", "model", "n_train", "seed", "split")}
            row.update({k: s[k] for k in RUN_FIELDS if k in s})
            out.append(row)
    return out, skipped


def aggregate(runs):
    """Average over seeds, per system, model, training size, group and value."""
    cells = {}
    for r in runs:
        cells.setdefault(tuple(r[k] for k in (*KEY, "group", "value")), []).append(r)
    out = []
    for key in sorted(cells, key=lambda k: tuple(str(x) for x in k)):
        rs = cells[key]
        row = dict(zip((*KEY, "group", "value"), key, strict=True))
        row["n_seeds"] = len({r["seed"] for r in rs})
        row["n"] = rs[0]["n"]
        for m in METRICS:
            row[m] = _mean([r[m] for r in rs])
        row["equiv_sd"] = _sd([r["equiv"] for r in rs])
        out.append(row)
    return out


def _cell(x):
    if isinstance(x, float):
        return "" if math.isnan(x) else round(x, 4)
    return x


def _write(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: _cell(r.get(k, "")) for k in fields})


def build(preds_dir, gold, out_dir, split="test", universe=None, by=(), timeout=10.0,
          heldout=None, use_equiv=True, transcripts=0):  # fmt: skip
    runs, skipped = score_runs(preds_dir, gold, split, universe, by, timeout, heldout, use_equiv,
                               transcripts)  # fmt: skip
    if not runs:
        raise ValueError(f"no predictions files for split {split!r} in {preds_dir}")
    agg = aggregate(runs)
    curve = [r for r in agg if r["group"] == "all"]
    groups = [r for r in agg if r["group"] != "all"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    _write(out_dir / "runs.csv", RUN_FIELDS, runs)
    _write(out_dir / "curve.csv", [*KEY, *AGG_FIELDS], curve)
    _write(out_dir / "by_group.csv", [*KEY, "group", "value", *AGG_FIELDS], groups)
    return runs, curve, groups, skipped


def _pct(x):
    return "-" if math.isnan(x) else f"{100 * x:.1f}"


def format_curve(curve):
    lines = [["system", "model", "n_train", "seeds", "valid %", "exact %", "equiv %", "sd",
              "agree %"]]  # fmt: skip
    for r in curve:
        lines.append([
            r["system"], r["model"], str(r["n_train"]), str(r["n_seeds"]), _pct(r["valid"]),
            _pct(r["exact"]), _pct(r["equiv"]), _pct(r["equiv_sd"]), _pct(r["agree"]),
        ])  # fmt: skip
    widths = [max(len(row[i]) for row in lines) for i in range(len(lines[0]))]
    rendered = ("  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)) for row in lines)
    return "\n".join(line.rstrip() for line in rendered)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--preds", default="experiments/preds")
    ap.add_argument("--gold", default="data/gold/gold_v1.jsonl")
    ap.add_argument("--split", default="test")
    ap.add_argument("--universe", help="courses jsonl, needed to expand WILD")
    ap.add_argument("--splits", help="splits.json, for `--by heldout`")
    ap.add_argument("--by", nargs="*", default=[], choices=["bucket", "dept", "heldout"])
    ap.add_argument("--out", default="experiments/results")
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--no-equiv", action="store_true")
    ap.add_argument("--transcripts", type=int, default=0,
                    help="transcripts per sentence, 0 to skip")  # fmt: skip
    args = ap.parse_args(argv)

    heldout = None
    if args.splits:
        heldout = set(json.loads(Path(args.splits).read_text(encoding="utf-8"))["heldout_depts"])
    if "heldout" in args.by and heldout is None:
        ap.error("--by heldout needs --splits")
    _, curve, _, skipped = build(
        args.preds, args.gold, args.out, args.split, args.universe, args.by, args.timeout,
        heldout, not args.no_equiv, args.transcripts,
    )  # fmt: skip
    if skipped:
        print(f"skipped {len(skipped)} file(s): {', '.join(skipped)}", file=sys.stderr)
    print(format_curve(curve))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
