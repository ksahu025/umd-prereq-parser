import math

import pytest
from test_equiv import MATH, PAIRS

from prereq.eval.agreement import transcript_agreement
from prereq.eval.executor_stub import evaluate, random_transcript
from prereq.eval.score import run
from prereq.eval.universe import SimpleUniverse

N = 400


def test_equivalent_formulas_agree_on_every_transcript():
    g = "AND(OR(COURSE(CMSC131,C-), OTHER(EXAM)), COURSE(MATH140,C-))"
    p = ("OR(AND(COURSE(CMSC131,C-), COURSE(MATH140,C-)),"
         " AND(OTHER(EXAM), COURSE(MATH140,C-)))")
    assert transcript_agreement(g, p, None, N, "a")["agree"] == 1.0


@pytest.mark.parametrize("a, b, expected", [p for p in PAIRS])
def test_executor_and_equivalence_check_agree(a, b, expected):
    """The two ways of comparing formulas must never contradict each other."""
    result = transcript_agreement(a, b, MATH, 2000, "pairs")
    if expected:
        assert result["agree"] == 1.0
    else:
        assert result["agree"] < 1.0


def test_a_wrong_threshold_scores_high_but_not_one():
    # C- to B- is 4 of the 12 grades, and the course is completed 60% of the time.
    result = transcript_agreement("COURSE(CMSC131,C-)", "COURSE(CMSC131,B)", None, 4000, "g")
    assert 0.75 < result["agree"] < 0.9


def test_and_against_or():
    both = "AND(COURSE(CMSC131), COURSE(CMSC132))"
    either = "OR(COURSE(CMSC131), COURSE(CMSC132))"
    result = transcript_agreement(both, either, None, 1000, "x")
    assert 0.3 < result["agree"] < 0.8


def test_invalid_or_missing_prediction_scores_zero():
    for bad in ("AND(COURSE(CMSC131)", None, ""):
        result = transcript_agreement("COURSE(CMSC131)", bad, None, 10, "x")
        assert result["agree"] == 0.0 and math.isnan(result["gold_true"])


def test_same_seed_same_answer():
    a = transcript_agreement("COURSE(CMSC131,C-)", "COURSE(CMSC131,B)", None, 300, "s1")
    b = transcript_agreement("COURSE(CMSC131,C-)", "COURSE(CMSC131,B)", None, 300, "s1")
    c = transcript_agreement("COURSE(CMSC131,C-)", "COURSE(CMSC131,B)", None, 300, "s2")
    assert a == b and a != c


def test_executor_rules():
    t = {"courses": {"MATH401": "C", "MATH402": "D-", "CMSC131": "F"},
         "in_progress": ["MATH140"], "flags": ["PERMISSION:DEPT"]}  # fmt: skip
    from prereq.eval._dsl import dsl

    def ok(s):
        return evaluate(dsl.parse(s), t)

    assert ok("COURSE(MATH401,C)") and not ok("COURSE(MATH401,C+)")
    assert not ok("COURSE(CMSC131)")  # an F is not a completed course
    assert not ok("COURSE(MATH140)") and ok("COURSE(MATH140,CONC)")
    assert ok("NOF(2, WILD(MATH,400,499))")
    assert not ok("NOF(3, COURSE(MATH401,C), WILD(MATH,400,499), COURSE(CMSC131))")  # 2 of 3
    assert ok("NOF(2, COURSE(MATH401), COURSE(MATH402), WILD(MATH,400,499))")  # two, not three
    assert ok("PERMISSION(DEPT)") and not ok("PERMISSION(INSTR)")


def test_random_transcript_mentions_every_course():
    import random

    uni = SimpleUniverse(["MATH401", "MATH402"])
    atoms = {"COURSE:CMSC131@C-", "WILD:MATH:400-499", "PERMISSION:DEPT"}
    seen = set()
    for i in range(200):
        t = random_transcript(random.Random(i), atoms, uni)
        seen |= set(t["courses"]) | set(t["in_progress"])
    assert seen == {"CMSC131", "MATH401", "MATH402"}


def test_score_reports_agreement():
    fix = "tests/fixtures/"
    rows, summary = run(fix + "mini_pred.jsonl", fix + "mini_gold.jsonl",
                        universe=fix + "mini_courses.jsonl", transcripts=300)  # fmt: skip
    by_id = {r["id"]: r["agree"] for r in rows}
    assert by_id["S0001"] == by_id["S0002"] == by_id["S0003"] == 1.0
    assert 0.0 < by_id["S0004"] < 1.0  # grades missing, so it differs on some students
    assert by_id["S0005"] == 0.0  # invalid
    assert summary[0]["agree"] == pytest.approx(sum(by_id.values()) / 5)


def test_score_without_transcripts_leaves_agreement_empty():
    fix = "tests/fixtures/"
    rows, summary = run(fix + "mini_pred.jsonl", fix + "mini_gold.jsonl",
                        universe=fix + "mini_courses.jsonl")  # fmt: skip
    assert all(r["agree"] is None for r in rows) and math.isnan(summary[0]["agree"])


def test_sampling_an_equivalent_row_still_gives_one():
    fix = "tests/fixtures/"
    rows, _ = run(fix + "mini_pred.jsonl", fix + "mini_gold.jsonl",
                  universe=fix + "mini_courses.jsonl", transcripts=300,
                  always_sample=True)  # fmt: skip
    assert {r["id"]: r["agree"] for r in rows}["S0003"] == 1.0
