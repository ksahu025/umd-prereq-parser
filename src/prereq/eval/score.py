"""Score one predictions file against the gold file.

    python -m prereq.eval.score --pred experiments/preds/regex__rules_v0__n0__s0__test.jsonl \\
        --gold data/gold/gold_v1.jsonl --split test --universe data/catalog/courses.jsonl \\
        --by bucket dept --out experiments/results/regex_rules_v0.csv

Per gold row it records whether the prediction is a valid formula, whether it matches the gold
after canonicalization (exact), whether it means the same thing as the gold (equiv), and which
course codes it got right. The summary reports each rate with a Wilson 95% interval for equiv.

A gold row with no prediction counts as invalid and wrong. With --transcripts N it also
reports transcript agreement (agreement.py): the share of N random students on whom the
predicted and gold formulas give the same answer.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

from prereq.eval._dsl import USING_STUB, dsl
from prereq.eval.agreement import transcript_agreement
from prereq.eval.equiv import equivalent
from prereq.eval.universe import SimpleUniverse

ROW_FIELDS = [
    "id", "split", "bucket", "dept", "heldout", "system", "model", "n_train", "seed",
    "has_pred", "valid", "exact", "equiv", "undecided", "agree", "code_tp", "code_fp", "code_fn",
]  # fmt: skip
SUMMARY_FIELDS = [
    "group", "value", "n", "has_pred", "valid", "exact", "equiv", "equiv_lo", "equiv_hi",
    "undecided", "agree", "code_precision", "code_recall",
]  # fmt: skip


def read_jsonl(path):
    rows = []
    with Path(path).open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{lineno}: not valid JSON ({e})") from e
    return rows


def wilson(k, n, z=1.96):
    """95% Wilson score interval for k successes out of n. (nan, nan) when n is 0."""
    if n == 0:
        return math.nan, math.nan
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def course_codes(node):
    """Every course code named in a tree, including those inside NOF."""
    if node["op"] == "COURSE":
        return {node["code"]}
    out = set()
    for arg in node.get("args", ()):
        out |= course_codes(arg)
    return out


def _codes(formula):
    try:
        return course_codes(dsl.parse(formula))
    except Exception:
        return set()


def _heldout_label(gold_row, heldout):
    if heldout is None:
        return ""
    return "heldout" if gold_row.get("dept") in heldout else "seen"


def score_rows(preds, golds, universe=None, timeout=10.0, use_equiv=True, heldout=None,
               transcripts=0, always_sample=False):  # fmt: skip
    """One result dict per gold row. `preds` maps id -> prediction record.

    `heldout` is a set of departments the model never trained on, or None.
    `transcripts` is how many random transcripts to draw per sentence for the agreement score,
    0 for none. Predictions already proved equivalent score 1 without sampling, unless
    `always_sample` is set, which the tests use to cross-check the two metrics.
    """
    out = []
    for g in golds:
        p = preds.get(g["id"])
        pred = p.get("pred") if p else None
        has_pred = isinstance(pred, str)
        valid = has_pred and dsl.is_valid(pred)
        exact = valid and dsl.canonical(pred) == dsl.canonical(g["gold"])
        equiv, undecided = None, False
        if use_equiv and valid:
            equiv = exact or equivalent(pred, g["gold"], universe, timeout)
            undecided = equiv is None
        elif use_equiv:
            equiv = False
        agree = None
        if transcripts:
            if not valid:
                agree = 0.0
            elif equiv is True and not always_sample:
                agree = 1.0
            else:
                result = transcript_agreement(g["gold"], pred, universe, transcripts, g["id"])
                agree = result["agree"]
        gold_codes = _codes(g["gold"])
        pred_codes = _codes(pred) if valid else set()
        meta = p or {}
        out.append({
            "id": g["id"],
            "split": g.get("split", ""),
            "bucket": g.get("bucket", ""),
            "dept": g.get("dept", ""),
            "heldout": _heldout_label(g, heldout),
            "system": meta.get("system", ""),
            "model": meta.get("model", ""),
            "n_train": meta.get("n_train", ""),
            "seed": meta.get("seed", ""),
            "has_pred": has_pred,
            "valid": bool(valid),
            "exact": bool(exact),
            "equiv": equiv,
            "undecided": undecided,
            "agree": agree,
            "code_tp": len(gold_codes & pred_codes),
            "code_fp": len(pred_codes - gold_codes),
            "code_fn": len(gold_codes - pred_codes),
        })  # fmt: skip
    return out


def _rate(num, den):
    return num / den if den else math.nan


def summarize_group(rows, group, value):
    n = len(rows)
    equiv_hits = sum(1 for r in rows if r["equiv"] is True)
    lo, hi = wilson(equiv_hits, n)
    tp = sum(r["code_tp"] for r in rows)
    fp = sum(r["code_fp"] for r in rows)
    fn = sum(r["code_fn"] for r in rows)
    scored = any(r["equiv"] is not None for r in rows)
    agrees = [r["agree"] for r in rows if r["agree"] is not None]
    return {
        "group": group,
        "value": value,
        "n": n,
        "has_pred": _rate(sum(r["has_pred"] for r in rows), n),
        "valid": _rate(sum(r["valid"] for r in rows), n),
        "exact": _rate(sum(r["exact"] for r in rows), n),
        "equiv": _rate(equiv_hits, n) if scored else math.nan,
        "equiv_lo": lo if scored else math.nan,
        "equiv_hi": hi if scored else math.nan,
        "undecided": sum(r["undecided"] for r in rows),
        "agree": sum(agrees) / len(agrees) if agrees else math.nan,
        "code_precision": _rate(tp, tp + fp),
        "code_recall": _rate(tp, tp + fn),
    }


def summarize(rows, by=()):
    out = [summarize_group(rows, "all", "all")]
    for key in by:
        for value in sorted({r[key] for r in rows}, key=str):
            out.append(summarize_group([r for r in rows if r[key] == value], key, value))
    return out


def _fmt(x):
    if isinstance(x, float):
        return "-" if math.isnan(x) else f"{100 * x:.1f}%"
    return str(x)


def format_table(summary):
    header = [
        "group", "value", "n", "valid", "exact", "equiv", "95% CI", "undecided", "agree",
        "code P", "code R",
    ]  # fmt: skip
    lines = [header]
    for s in summary:
        if math.isnan(s["equiv_lo"]):
            ci = "-"
        else:
            ci = f"{100 * s['equiv_lo']:.0f}-{100 * s['equiv_hi']:.0f}%"
        lines.append([
            s["group"], str(s["value"]), str(s["n"]), _fmt(s["valid"]), _fmt(s["exact"]),
            _fmt(s["equiv"]), ci, str(s["undecided"]), _fmt(s["agree"]), _fmt(s["code_precision"]),
            _fmt(s["code_recall"]),
        ])  # fmt: skip
    widths = [max(len(row[i]) for row in lines) for i in range(len(header))]
    rendered = ("  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)) for row in lines)
    return "\n".join(line.rstrip() for line in rendered)


def _write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({
                k: ("" if r[k] is None else round(r[k], 4) if isinstance(r[k], float) else r[k])
                for k in fields
            })  # fmt: skip


def run(pred, gold, split=None, universe=None, by=(), use_equiv=True, timeout=10.0, out=None,
        heldout=None, transcripts=0, always_sample=False):  # fmt: skip
    """Score and return (per-row results, summary rows). Writes CSVs when `out` is given."""
    pred_rows = read_jsonl(pred)
    seen = {}
    for p in pred_rows:
        if p["id"] in seen:
            raise ValueError(f"{pred}: duplicate prediction for id {p['id']}")
        seen[p["id"]] = p
    golds = read_jsonl(gold)
    if split:
        golds = [g for g in golds if g.get("split") == split]
    if not golds:
        raise ValueError(f"no gold rows to score (split={split!r})")
    uni = SimpleUniverse.from_jsonl(universe) if universe else None
    rows = score_rows(seen, golds, uni, timeout, use_equiv, heldout, transcripts, always_sample)
    summary = summarize(rows, by)
    if out:
        out = Path(out)
        _write_csv(out, ROW_FIELDS, rows)
        _write_csv(out.with_suffix(".summary.csv"), SUMMARY_FIELDS, summary)
    return rows, summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--pred", required=True, help="predictions jsonl")
    ap.add_argument("--gold", required=True, help="gold jsonl")
    ap.add_argument("--split", help="score only gold rows with this split (train, dev, test)")
    ap.add_argument("--universe", help="courses jsonl with a `code` field, needed to expand WILD")
    ap.add_argument("--out", help="write per-row results here; the summary goes next to it")
    ap.add_argument("--splits", help="splits.json; its heldout_depts feed `--by heldout`")
    ap.add_argument("--by", nargs="*", default=[], choices=["bucket", "dept", "heldout"],
                    help="add a summary row per value of each field")  # fmt: skip
    ap.add_argument("--no-equiv", action="store_true", help="skip the equivalence check")
    ap.add_argument("--timeout", type=float, default=10.0, help="seconds per equivalence check")
    ap.add_argument("--transcripts", type=int, default=0,
                    help="random transcripts per sentence for agreement, 0 to skip")  # fmt: skip
    ap.add_argument("--sample-equivalent", action="store_true",
                    help="sample transcripts even where equivalence is already proved")  # fmt: skip
    args = ap.parse_args(argv)

    heldout = None
    if args.splits:
        heldout = set(json.loads(Path(args.splits).read_text(encoding="utf-8"))["heldout_depts"])
    if "heldout" in args.by and heldout is None:
        ap.error("--by heldout needs --splits")
    if USING_STUB:
        print("note: using src/prereq/eval/dsl_stub.py, since src/prereq/dsl.py is not merged yet",
              file=sys.stderr)  # fmt: skip
    rows, summary = run(
        args.pred, args.gold, args.split, args.universe, args.by,
        not args.no_equiv, args.timeout, args.out, heldout, args.transcripts,
        args.sample_equivalent,
    )  # fmt: skip
    first = next((r for r in rows if r["system"]), {})
    label = " ".join(f"{k}={first.get(k, '')}" for k in ("system", "model", "n_train", "seed"))
    print(f"{args.pred}  ({label.strip()})  split={args.split or 'all'}")
    print(format_table(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
