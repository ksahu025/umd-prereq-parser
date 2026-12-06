import random

import pytest

from prereq.eval import executor_stub
from prereq.eval.universe import SimpleUniverse
from prereq.executor import evaluate, explain, random_transcript


def C(code, grade=None, conc=False):
    return {"op": "COURSE", "code": code, "min_grade": grade, "concurrent": conc}


def W(dept, lo, hi):
    return {"op": "WILD", "dept": dept, "min_level": lo, "max_level": hi}


PERM = {"op": "PERMISSION", "label": "DEPT"}
# The handoff's own example: AND(COURSE(CMSC330,C-), COURSE(CMSC351,C-), PERMISSION(DEPT))
F = {"op": "AND", "args": [C("CMSC330", "C-"), C("CMSC351", "C-"), PERM]}
T = {
    "courses": {"CMSC330": "B+", "CMSC351": "C"},
    "in_progress": ["MATH240"],
    "flags": ["PERMISSION:DEPT"],
}
U = SimpleUniverse(["CMSC330", "CMSC351", "MATH140", "MATH401", "MATH410", "MATH461", "STAT400"])


def test_handoff_example_met():
    assert evaluate(F, T, U) and explain(F, T, U) == {"met": True, "blocking": []}


def test_handoff_example_blocking_clause():
    t = {**T, "courses": {"CMSC330": "B+", "CMSC351": "D"}}
    assert explain(F, t, U) == {"met": False, "blocking": ["AND/2 COURSE:CMSC351@C-"]}


@pytest.mark.parametrize(
    "grade,min_grade,ok",
    [("C-", "C-", True), ("D+", "C-", False), ("F", None, False), ("D-", None, True),
     ("P", None, False), ("A+", "A", True)],
)  # fmt: skip
def test_grades(grade, min_grade, ok):
    assert evaluate(C("MATH140", min_grade), {"courses": {"MATH140": grade}}) is ok


def test_concurrent_only_when_marked():
    t = {"courses": {}, "in_progress": ["MATH140"]}
    assert evaluate(C("MATH140", conc=True), t)
    assert not evaluate(C("MATH140"), t)


def test_or_and_wild():
    f = {"op": "OR", "args": [C("MATH115"), W("MATH", 115, 999)]}
    assert evaluate(f, {"courses": {"MATH141": "B"}})
    assert not evaluate(f, {"courses": {"MATH113": "A", "STAT400": "A"}})
    blocked = explain(f, {"courses": {}})["blocking"]
    assert blocked == ["OR(COURSE:MATH115@any, WILD:MATH:115-999)"]


def test_nof_counts_distinct_courses():
    f = {"op": "NOF", "n": 2, "args": [C("CMSC330"), C("CMSC351"), W("MATH", 400, 499)]}
    assert evaluate(f, {"courses": {"CMSC330": "A", "MATH401": "B"}})
    assert evaluate(f, {"courses": {"MATH401": "A", "MATH410": "B"}})
    assert not evaluate(f, {"courses": {"CMSC330": "A", "MATH401": "F"}})
    g = {"op": "NOF", "n": 2, "args": [C("MATH401"), W("MATH", 400, 499)]}
    assert not evaluate(
        g, {"courses": {"MATH401": "A"}}
    )  # one course matching two args counts once


def test_flags_and_nested_path():
    inner = {
        "op": "AND",
        "args": [{"op": "STANDING", "label": "JUNIOR"}, {"op": "OTHER", "label": "EXAM"}],
    }
    f = {"op": "AND", "args": [C("CMSC131"), inner]}
    t = {"courses": {"CMSC131": "A"}, "flags": ["STANDING:JUNIOR"]}
    assert explain(f, t)["blocking"] == ["AND/2/AND/2 OTHER:EXAM"]


def test_unknown_op_raises():
    with pytest.raises(ValueError):
        evaluate({"op": "XOR", "args": []}, {})


ATOMS = {"COURSE:CMSC330@C-", "COURSE:MATH140@any+CONC", "PERMISSION:DEPT", "WILD:MATH:400-499"}


def test_random_transcript_seeded():
    assert random_transcript(random.Random(7), ATOMS, U) == random_transcript(
        random.Random(7), ATOMS, U
    )
    ts = [random_transcript(random.Random(s), ATOMS, U) for s in range(300)]
    assert {c for t in ts for c in t["courses"]} <= {
        "CMSC330",
        "MATH140",
        "MATH401",
        "MATH410",
        "MATH461",
    }
    f = {"op": "AND", "args": [C("CMSC330", "C-"), PERM]}
    assert {evaluate(f, t) for t in ts} == {
        True,
        False,
    }  # both verdicts occur, so agreement can tell formulas apart
    assert random_transcript(
        random.Random(1), {"WILD:MATH:400-499"}, None
    )  # works without a universe


def test_same_verdicts_as_the_scorer_stub():
    formulas = [
        F,
        {"op": "OR", "args": [C("MATH140", "C-", conc=True), W("MATH", 400, 499)]},
        {"op": "NOF", "n": 2, "args": [C("CMSC330"), C("CMSC351"), W("MATH", 400, 499), PERM]},
    ]
    atoms = ATOMS | {"COURSE:CMSC351@any", "COURSE:MATH140@C-+CONC"}
    for s in range(500):
        t = random_transcript(random.Random(s), atoms, U)
        for f in formulas:
            assert evaluate(f, t, U) == executor_stub.evaluate(f, t, U)
