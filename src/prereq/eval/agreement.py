"""Transcript agreement: on random students, do two formulas give the same answer?

    transcript_agreement(gold, pred, universe, n=5000, seed="S0042") -> dict

For one sentence it draws n random transcripts that mention every course and flag in either
formula, runs both formulas through the executor, and reports the share of transcripts where
the two answers match. It is a graded score. A formula that is wrong on one grade threshold
agrees on most students and scores high, and a formula that is equivalent scores exactly 1.

How to read it. A formula that is almost never satisfiable agrees with an almost-never-true
gold formula without being right, so the report also gives `gold_true`, the share of
transcripts the gold formula accepts. Report both. Logical equivalence (equiv.py) stays the
headline number, and this one tells you how far off the wrong predictions are.

An invalid or missing prediction scores 0, the same as in the other metrics.
"""

from __future__ import annotations

import math
import random

from prereq.eval._dsl import dsl
from prereq.eval._executor import executor


def transcript_agreement(gold, pred, universe=None, n=5000, seed=""):
    """Agreement of two formula strings over n random transcripts. Deterministic per seed."""
    nan = math.nan
    if not (isinstance(pred, str) and dsl.is_valid(pred)):
        return {"agree": 0.0, "gold_true": nan, "pred_true": nan, "n": 0}
    tg, tp = dsl.parse(gold), dsl.parse(pred)
    atoms = dsl.atoms(tg) | dsl.atoms(tp)
    rng = random.Random(f"transcripts:{seed}")
    same = gold_true = pred_true = 0
    for _ in range(n):
        t = executor.random_transcript(rng, atoms, universe)
        a = executor.evaluate(tg, t, universe)
        b = executor.evaluate(tp, t, universe)
        same += a == b
        gold_true += a
        pred_true += b
    return {"agree": same / n, "gold_true": gold_true / n, "pred_true": pred_true / n, "n": n}
