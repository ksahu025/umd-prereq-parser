"""Hand-made pairs for equivalent(). Each row is (a, b, expected).

The formulas use the text syntax in src/prereq/eval/dsl_stub.py. If Keegan's parser accepts a
different syntax, change the strings here, not the expected values.
"""

import signal
import threading
import time
import types

import pytest

from prereq.eval import equiv as equiv_mod
from prereq.eval.equiv import equivalent
from prereq.eval.universe import SimpleUniverse

MATH = SimpleUniverse(["MATH240", "MATH401", "MATH402", "MATH410", "MATH461"])

PAIRS = [
    # 1. OR is commutative.
    ("OR(COURSE(CMSC131,C-), COURSE(CMSC132,C-))",
     "OR(COURSE(CMSC132,C-), COURSE(CMSC131,C-))", True),
    # 2. Nested AND flattens.
    ("AND(COURSE(CMSC216,C-), AND(COURSE(CMSC250,C-), COURSE(MATH140,C-)))",
     "AND(COURSE(CMSC216,C-), COURSE(CMSC250,C-), COURSE(MATH140,C-))", True),
    # 3. AND distributes over OR.
    ("AND(COURSE(MATH140), OR(COURSE(CMSC131), COURSE(CMSC132)))",
     "OR(AND(COURSE(MATH140), COURSE(CMSC131)), AND(COURSE(MATH140), COURSE(CMSC132)))", True),
    # 4. AND is not OR.
    ("AND(COURSE(CMSC131), COURSE(CMSC132))",
     "OR(COURSE(CMSC131), COURSE(CMSC132))", False),
    # 5. The minimum grade matters, and so does having one at all.
    ("COURSE(CMSC131,C-)", "COURSE(CMSC131,B-)", False),
    ("COURSE(CMSC131)", "COURSE(CMSC131,C-)", False),
    # 6. A higher grade implies a lower one.
    ("AND(COURSE(CMSC131,C-), COURSE(CMSC131,B))", "COURSE(CMSC131,B)", True),
    ("OR(COURSE(CMSC131,C-), COURSE(CMSC131,B))", "COURSE(CMSC131,C-)", True),
    # 7. Absorption.
    ("OR(COURSE(CMSC131), AND(COURSE(CMSC131), COURSE(MATH140)))", "COURSE(CMSC131)", True),
    # 8. Concurrent enrollment: CONC is weaker than completed, and a grade does not survive it.
    ("COURSE(MATH140,CONC)", "COURSE(MATH140)", False),
    ("OR(COURSE(MATH140), COURSE(MATH140,CONC))", "COURSE(MATH140,CONC)", True),
    ("AND(COURSE(MATH140), COURSE(MATH140,CONC))", "COURSE(MATH140)", True),
    ("COURSE(MATH140,C-,CONC)", "COURSE(MATH140,CONC)", False),
    # 9. NOF(1) is OR, and NOF of all the args is AND.
    ("NOF(1, COURSE(CMSC131), COURSE(CMSC132))", "OR(COURSE(CMSC131), COURSE(CMSC132))", True),
    ("NOF(2, COURSE(CMSC131), COURSE(CMSC132))", "AND(COURSE(CMSC131), COURSE(CMSC132))", True),
    # 10. Two of three is the OR of the three pairs. Two of four is not two of three.
    ("NOF(2, COURSE(MATH401), COURSE(MATH402), COURSE(MATH410))",
     "OR(AND(COURSE(MATH401), COURSE(MATH402)), AND(COURSE(MATH401), COURSE(MATH410)),"
     " AND(COURSE(MATH402), COURSE(MATH410)))", True),
    ("NOF(2, COURSE(MATH401), COURSE(MATH402), COURSE(MATH410), COURSE(MATH461))",
     "NOF(2, COURSE(MATH401), COURSE(MATH402), COURSE(MATH410))", False),
    # 11. Labels are different facts.
    ("PERMISSION(DEPT)", "PERMISSION(INSTR)", False),
    ("OR(PERMISSION(DEPT), PERMISSION(INSTR))", "OR(PERMISSION(INSTR), PERMISSION(DEPT))", True),
    ("STANDING(SOPH)", "STANDING(JUNIOR)", False),
    # 12. Repeating a condition changes nothing.
    ("AND(COURSE(MATH140), OTHER(EXAM), OTHER(EXAM))", "AND(OTHER(EXAM), COURSE(MATH140))", True),
]


@pytest.mark.parametrize("a, b, expected", PAIRS)
def test_pairs(a, b, expected):
    assert equivalent(a, b, MATH) is expected
    assert equivalent(b, a, MATH) is expected


def test_wild_expands_through_the_universe():
    wild = "NOF(2, WILD(MATH,400,499))"
    explicit = "NOF(2, COURSE(MATH401), COURSE(MATH402), COURSE(MATH410), COURSE(MATH461))"
    assert equivalent(wild, explicit, MATH) is True
    # MATH240 is only in the wider range, so MATH240 plus MATH401 passes one and not the other.
    assert equivalent("NOF(2, WILD(MATH,200,499))", wild, MATH) is False


def test_nof_counts_a_course_once():
    # MATH401 is named twice, once with a grade and once through WILD. It still counts as one.
    a = "NOF(2, COURSE(MATH401,C-), WILD(MATH,400,499))"
    b = "AND(COURSE(MATH401), COURSE(MATH402))"
    assert equivalent(a, b, SimpleUniverse(["MATH401", "MATH402"])) is True


def test_invalid_formulas_are_never_equivalent():
    good = "COURSE(CMSC131)"
    assert equivalent("AND(COURSE(CMSC131)", good) is False
    assert equivalent(good, "") is False
    assert equivalent(None, good) is False
    assert equivalent("AND(COURSE(CMSC131)", "AND(COURSE(CMSC131)") is False


def test_wild_without_a_universe():
    wild = "NOF(2, WILD(MATH,400,499))"
    other = "NOF(2, WILD(MATH,400,499), COURSE(MATH401))"
    assert equivalent(wild, wild) is True  # identical, so no universe needed
    assert equivalent(wild, other) is None  # cannot tell without the course list
    # A bare WILD is an unknown fact. Proving equivalence with it left open is still a proof.
    a = "AND(WILD(MATH,400,499), OR(COURSE(CMSC131), COURSE(CMSC132)))"
    b = "OR(AND(WILD(MATH,400,499), COURSE(CMSC131)), AND(WILD(MATH,400,499), COURSE(CMSC132)))"
    assert equivalent(a, b) is True
    # With no WILD anywhere, a difference is a definite False.
    assert equivalent("COURSE(CMSC131)", "COURSE(CMSC132)") is False
    # Given the course list the same pair gets a real answer.
    uni = SimpleUniverse(["MATH401", "CMSC131"])
    left = "OR(WILD(MATH,400,499), COURSE(CMSC131))"
    assert equivalent(left, "COURSE(CMSC131)") is None
    assert equivalent(left, "COURSE(CMSC131)", uni) is False


FORTY = SimpleUniverse([f"MATH{n}" for n in range(400, 440)])
FORTY_CODES = [f"MATH{n}" for n in range(400, 440)]


def test_forty_course_range_finishes_inside_the_limit():
    wild = "NOF(3, WILD(MATH,400,499))"
    explicit = "NOF(3, " + ", ".join(f"COURSE({c})" for c in reversed(FORTY_CODES)) + ")"
    start = time.monotonic()
    assert equivalent(wild, explicit, FORTY, timeout=10.0) is True
    assert equivalent(wild, "NOF(4, WILD(MATH,400,499))", FORTY, timeout=10.0) is False
    assert time.monotonic() - start < 10


def test_timeout_gives_none():
    a = "NOF(3, WILD(MATH,400,499))"
    b = "NOF(4, WILD(MATH,400,499))"
    assert equivalent(a, b, FORTY, timeout=0.001) is None


# The timeout is tested without the solver's speed, which differs between machines. The real
# solver takes tens of milliseconds here, but a faster computer or a coarser timer can change
# which side of a 1 ms deadline it lands on.

NOF3 = "NOF(3, WILD(MATH,400,499))"
NOF4 = "NOF(4, WILD(MATH,400,499))"


@pytest.fixture
def no_sigalrm(monkeypatch):
    """Take the Linux timer away, so equivalent() uses the thread fallback as it does on Windows."""
    monkeypatch.setattr(equiv_mod, "signal", types.SimpleNamespace())


def _stuck(monkeypatch):
    """Replace the solver with one that never finishes. Returns the event that frees it."""
    release = threading.Event()

    def decide(*args):
        release.wait(5)
        return True

    monkeypatch.setattr(equiv_mod, "_decide", decide)
    return release


@pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="no SIGALRM on this platform")
def test_timeout_with_the_alarm_timer(monkeypatch):
    release = _stuck(monkeypatch)
    try:
        assert equivalent(NOF3, NOF4, FORTY, timeout=0.05) is None
    finally:
        release.set()


def test_timeout_with_the_thread_fallback(monkeypatch, no_sigalrm):
    release = _stuck(monkeypatch)
    try:
        assert equivalent(NOF3, NOF4, FORTY, timeout=0.05) is None
    finally:
        release.set()


def test_thread_fallback_still_returns_a_fast_answer(monkeypatch, no_sigalrm):
    monkeypatch.setattr(equiv_mod, "_decide", lambda *args: False)
    assert equivalent(NOF3, NOF4, FORTY, timeout=5.0) is False


def test_late_answer_counts_as_a_timeout_in_the_thread_fallback(monkeypatch, no_sigalrm):
    """A coarse timer (Windows) lets join() return late with the work already done."""
    real_join = threading.Thread.join

    def late_join(self, timeout=None):
        return real_join(self, 5)  # waits until the work is done, far past the deadline

    def slowish(*args):
        time.sleep(0.02)
        return True

    monkeypatch.setattr(equiv_mod, "_decide", slowish)
    monkeypatch.setattr(threading.Thread, "join", late_join)
    assert equivalent(NOF3, NOF4, FORTY, timeout=0.001) is None
