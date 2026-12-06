"""Do two prerequisite formulas mean the same thing?

    equivalent(a, b, universe=None, timeout=10.0) -> True | False | None

True and False are proofs. None means the check could not finish: it timed out, or a formula
uses WILD and no universe was given to expand it. An invalid formula is never equivalent to
anything, so it gives False.

How it works. Each formula becomes a propositional formula over a few kinds of facts, and
SymPy's SAT solver looks for an assignment that makes one formula true and the other false.
If there is none, they are equivalent.

  L(code, r)   the student completed `code` with a grade of at least rank r (0 = any grade)
  P(code)      the student is enrolled in `code` right now
  PERMISSION|DEPT, STANDING|SOPH, OTHER|EXAM, ...   one fact per label

The facts are not independent, so the solver is also given the rules that tie them together:
a higher grade implies every lower grade, and a course cannot be both completed and in
progress. COURSE(c, g) is L(c, g). COURSE(c, g, CONC) is L(c, g) or P(c).

NOF(n, args) counts distinct courses. All the args that name the same course are merged into
one item first, and WILD args are expanded through the universe, so a course that appears
twice still counts once. "At least n of these items" is encoded with a sequential counter so
the formula stays small when a WILD range covers dozens of courses.

[ASSUMED] semantics, in case the schema doc says otherwise:
  - In-progress courses satisfy CONC and nothing else. WILD and NOF count completed courses.
  - STANDING labels are independent facts: JUNIOR does not imply SOPH.
  - WILD has no grade requirement, so it matches a course completed with any grade.
"""

from __future__ import annotations

import signal
import threading
import time

from sympy import And, Not, Or, Symbol, false, satisfiable, true

from prereq.eval._dsl import dsl

GRADES = ("D-", "D", "D+", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+")
RANK = {g: i for i, g in enumerate(GRADES, start=1)}


class NeedsUniverse(Exception):
    """A NOF node contains a WILD arg and no universe was given."""


class _Timeout(Exception):
    pass


def _rank(grade):
    if grade is None:
        return 0
    try:
        return RANK[grade]
    except KeyError:
        raise ValueError(f"unknown grade {grade!r}") from None


class _Builder:
    """Turns formula trees into clauses. Literals are Symbols, or the Python bools True/False."""

    def __init__(self, universe=None):
        self.universe = universe
        self.clauses = []
        self.ranks = {}  # code -> grade ranks that appear
        self.progress = set()  # codes whose P(code) appears
        self.opaque_wild = False
        self._n = 0
        self._memo = {}

    # --- facts -------------------------------------------------------------------------

    def L(self, code, rank):
        self.ranks.setdefault(code, set()).add(rank)
        return Symbol(f"L|{code}|{rank}")

    def P(self, code):
        self.progress.add(code)
        return Symbol(f"P|{code}")

    # --- gates (Tseitin), with constant folding and sharing ----------------------------

    def _fresh(self):
        self._n += 1
        return Symbol(f"_t{self._n}")

    def _gate(self, kind, lits):
        decides, neutral = (True, False) if kind == "or" else (False, True)
        keep = []
        for x in lits:
            if x is decides:
                return decides
            if x is neutral:
                continue
            keep.append(x)
        keep = list(dict.fromkeys(keep))
        if not keep:
            return kind == "and"
        if len(keep) == 1:
            return keep[0]
        key = (kind, frozenset(keep))
        if key in self._memo:
            return self._memo[key]
        t = self._fresh()
        if kind == "and":
            self.clauses += [Or(Not(t), x) for x in keep]
            self.clauses.append(Or(t, *[Not(x) for x in keep]))
        else:
            self.clauses += [Or(Not(x), t) for x in keep]
            self.clauses.append(Or(Not(t), *keep))
        self._memo[key] = t
        return t

    def _and(self, lits):
        return self._gate("and", lits)

    def _or(self, lits):
        return self._gate("or", lits)

    # --- nodes -------------------------------------------------------------------------

    def course(self, node):
        lit = self.L(node["code"], _rank(node.get("min_grade")))
        if node.get("concurrent"):
            return self._or([lit, self.P(node["code"])])
        return lit

    def expand(self, node):
        if self.universe is None:
            raise NeedsUniverse()
        lo, hi = node.get("min_level"), node.get("max_level")
        return self.universe.wild(node["dept"], 0 if lo is None else lo, 999 if hi is None else hi)

    def items(self, args):
        """The things NOF counts: one item per distinct course, plus any odd args."""
        merged, odd = {}, []
        for a in args:
            if a["op"] == "COURSE":
                merged.setdefault(a["code"], []).append(self.course(a))
            elif a["op"] == "WILD":
                for code in self.expand(a):
                    merged.setdefault(code, []).append(self.L(code, 0))
            else:
                odd.append(self.build(a))
        return [self._or(merged[c]) for c in sorted(merged)] + odd

    def at_least(self, n, items):
        m = len(items)
        if n <= 0:
            return True
        if n > m:
            return False
        if n == 1:
            return self._or(items)
        if n == m:
            return self._and(items)
        prev = [True] + [False] * n  # prev[j]: at least j of the items so far
        for x in items:
            cur = [True]
            for j in range(1, n + 1):
                cur.append(self._or([prev[j], self._and([x, prev[j - 1]])]))
            prev = cur
        return prev[n]

    def build(self, node):
        op = node["op"]
        if op == "COURSE":
            return self.course(node)
        if op == "AND":
            return self._and([self.build(a) for a in node["args"]])
        if op == "OR":
            return self._or([self.build(a) for a in node["args"]])
        if op == "NOF":
            return self.at_least(int(node["n"]), self.items(node["args"]))
        if op == "WILD":
            if self.universe is None:
                # Without a universe the range is an unknown fact. Proving two formulas
                # equivalent with it left open is still valid for every universe.
                self.opaque_wild = True
                lo, hi = node.get("min_level"), node.get("max_level")
                return Symbol(f"WILD|{node['dept']}|{lo}|{hi}")
            return self._or([self.L(c, 0) for c in self.expand(node)])
        if op in ("PERMISSION", "STANDING", "OTHER"):
            return Symbol(f"{op}|{node['label']}")
        raise ValueError(f"unknown node {op!r}")

    def constraints(self):
        out = []
        for code, ranks in self.ranks.items():
            ordered = sorted(ranks)
            for lo, hi in zip(ordered, ordered[1:], strict=False):
                out.append(Or(Not(Symbol(f"L|{code}|{hi}")), Symbol(f"L|{code}|{lo}")))
        for code in self.progress:
            for r in self.ranks.get(code, ()):
                out.append(Or(Not(Symbol(f"P|{code}")), Not(Symbol(f"L|{code}|{r}"))))
        return out


def _lit(x):
    return true if x is True else false if x is False else x


def _decide(ta, tb, universe):
    b = _Builder(universe)
    try:
        la, lb = b.build(ta), b.build(tb)
    except NeedsUniverse:
        return None
    if la is lb or (not isinstance(la, bool) and la == lb):
        return True
    la, lb = _lit(la), _lit(lb)
    differ = And(Or(la, lb), Or(Not(la), Not(lb)))
    sat = satisfiable(And(*b.clauses, *b.constraints(), differ))
    if sat is False:
        return True
    if b.opaque_wild:
        return None  # a universe might still make them equal
    return False


def _run(fn, seconds):
    """Call fn(), raise _Timeout after `seconds`. SIGALRM stops the work for real. The thread
    fallback (Windows, or not on the main thread) only stops waiting for it, and it counts an
    answer that arrives after the deadline as a timeout too, so that the result does not depend
    on the platform's timer. Windows timers tick about every 15 ms, so join(0.001) can return
    long after 1 ms, with the work already finished."""
    if not seconds or seconds <= 0:
        return fn()
    if hasattr(signal, "SIGALRM") and threading.current_thread() is threading.main_thread():

        def handler(signum, frame):
            raise _Timeout()

        old = signal.signal(signal.SIGALRM, handler)
        signal.setitimer(signal.ITIMER_REAL, seconds)
        try:
            return fn()
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old)
    box = {}

    def target():
        try:
            box["value"] = fn()
        except Exception as e:
            box["error"] = e

    th = threading.Thread(target=target, daemon=True)
    start = time.monotonic()
    th.start()
    th.join(seconds)
    if th.is_alive() or time.monotonic() - start >= seconds:
        raise _Timeout()
    if "error" in box:
        raise box["error"]
    return box["value"]


def equivalent(a, b, universe=None, timeout=10.0):
    """True, False, or None (undecided). See the module docstring."""
    if not (isinstance(a, str) and isinstance(b, str)):
        return False
    if not (dsl.is_valid(a) and dsl.is_valid(b)):
        return False
    if dsl.canonical(a) == dsl.canonical(b):
        return True
    ta, tb = dsl.parse(a), dsl.parse(b)
    try:
        return _run(lambda: _decide(ta, tb, universe), timeout)
    except _Timeout:
        return None
