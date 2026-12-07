"""Rough check of a predictions file against Madhur's drafted formulas, until gold exists.

    python -m prereq.llm.check_drafts \\
        experiments/preds/fewshot__qwen2.5-coder-1.5b__n38__s0__dev.jsonl

Scores only the sentences that have a draft (12 of the 80 dev sentences), with the real
scorer (validity, exact match, equivalence). Drafts are unreviewed, so this is a sanity check
for prompts and settings, not a result for the report.
"""

from __future__ import annotations

import argparse
import sys

from prereq.eval.score import format_table, score_rows, summarize
from prereq.llm import data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("pred", help="predictions jsonl")
    ap.add_argument("--timeout", type=float, default=10.0)
    args = ap.parse_args(argv)
    preds = {r["id"]: r for r in data.read_jsonl(args.pred)}
    labels, _ = data.load_labels("drafts")
    sentences = data.load_sentences()
    golds = [{**sentences[i], "gold": labels[i]} for i in preds if i in labels]
    if not golds:
        print("no predicted sentence has a draft", file=sys.stderr)
        return 1
    rows = score_rows(preds, golds, timeout=args.timeout)
    print(f"{args.pred}: {len(golds)} of {len(preds)} sentences have a draft")
    print(format_table(summarize(rows, ["bucket"])))
    for r, g in zip(rows, golds, strict=True):
        if not r["equiv"]:
            pred = preds[g["id"]]["pred"]
            print(f"\n{g['id']} {g['text']}\n  draft: {g['gold']}\n  pred:  {pred}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
