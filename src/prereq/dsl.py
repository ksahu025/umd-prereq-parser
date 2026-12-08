"""The formula language for UMD prerequisites: parse, print, canonicalize and list atoms.

This replaces src/prereq/eval/dsl_stub.py. It keeps the stub's text syntax, node dicts, canonical
form and atom strings exactly, so every label, prediction and fixture written against the stub
reads the same here. Two things are stricter than the stub, and no existing label uses either:
a course code has at most one suffix letter (INST398F, not INST398FG), and WILD levels are
three-digit numbers (100 to 999).

Text syntax (docs/schema.md has the full description and an example of each node):

    COURSE(CMSC330)            completed, any passing grade
    COURSE(CMSC330,C-)         completed with at least C-
    COURSE(MATH140,CONC)       completed, or enrolled in it the same term
    COURSE(MATH140,C-,CONC)    grade first, then CONC
    AND(a, b, ...)             all of them, two or more args
    OR(a, b, ...)              any of them, two or more args
    NOF(2, a, b, ...)          at least 2 distinct courses from the union of the args
    WILD(MATH,400,499)         any MATH course numbered 400 to 499
    PERMISSION(DEPT|INSTR)
    STANDING(FRESH|SOPH|JUNIOR|SENIOR|GRAD)
    OTHER(PROGRAM|EXAM|MISC)

Node dicts (what parse returns and the executor reads):

    {"op": "COURSE", "code": "CMSC330", "min_grade": "C-" or None, "concurrent": bool}
    {"op": "AND" | "OR", "args": [node, ...]}
    {"op": "NOF", "n": 2, "args": [node, ...]}
    {"op": "WILD", "dept": "MATH", "min_level": 400, "max_level": 499}
    {"op": "PERMISSION" | "STANDING" | "OTHER", "label": "DEPT"}

The parser accepts any whitespace between tokens. to_dsl prints one fixed spacing (", " between
nodes, nothing inside COURSE and WILD), which is the only spacing src/prereq/prereq.lark allows,
so constrained decoding can only produce formulas in printed form. tests/test_dsl.py checks that
the grammar and this parser accept the same formulas.
"""

from __future__ import annotations

import re
from pathlib import Path

GRAMMAR_PATH = Path(__file__).with_name("prereq.lark")

GRADES = ("D-", "D", "D+", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+")
LABELS = {
    "PERMISSION": {"DEPT", "INSTR"},
    "STANDING": {"FRESH", "SOPH", "JUNIOR", "SENIOR", "GRAD"},
    "OTHER": {"PROGRAM", "EXAM", "MISC"},
}
GROUP_OPS = ("AND", "OR", "NOF")
NODE_NAMES = {"COURSE", "WILD", *GROUP_OPS, *LABELS}

CODE = re.compile(r"^[A-Z]{4}\d{3}[A-Z]?$")
DEPT = re.compile(r"^[A-Z]{4}$")
LEVEL = re.compile(r"^[1-9]\d{2}$")
_TOKEN = re.compile(r"\s*(?:([A-Za-z0-9+\-]+)|([(),]))")


class DSLError(ValueError):
    """A formula that does not follow the syntax above."""


def _tokens(s: str) -> list[str]:
    s = s.strip()
    out, pos = [], 0
    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m:
            raise DSLError(f"unexpected character near {s[pos : pos + 12]!r}")
        out.append(m.group(1) or m.group(2))
        pos = m.end()
    return out


class _Parser:
    def __init__(self, tokens: list[str]):
        self.t = tokens
        self.i = 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def take(self, want=None):
        if self.i >= len(self.t):
            raise DSLError("unexpected end of input")
        tok = self.t[self.i]
        if want is not None and tok != want:
            raise DSLError(f"expected {want!r}, got {tok!r}")
        self.i += 1
        return tok

    def node(self) -> dict:
        name = self.take()
        if name not in NODE_NAMES:
            raise DSLError(f"unknown node {name!r}")
        self.take("(")
        if name == "COURSE":
            node = self.course()
        elif name in ("AND", "OR"):
            args = self.nodes()
            if len(args) < 2:
                raise DSLError(f"{name} needs at least two args")
            node = {"op": name, "args": args}
        elif name == "NOF":
            n = self.integer()
            if n < 1:
                raise DSLError("NOF needs n >= 1")
            self.take(",")
            node = {"op": "NOF", "n": n, "args": self.nodes()}
        elif name == "WILD":
            node = self.wild()
        else:
            label = self.take()
            if label not in LABELS[name]:
                raise DSLError(f"bad {name} label {label!r}")
            node = {"op": name, "label": label}
        self.take(")")
        return node

    def nodes(self) -> list[dict]:
        args = [self.node()]
        while self.peek() == ",":
            self.take(",")
            args.append(self.node())
        return args

    def integer(self) -> int:
        tok = self.take()
        if not tok.isdigit():
            raise DSLError(f"expected a number, got {tok!r}")
        return int(tok)

    def level(self) -> int:
        tok = self.take()
        if not LEVEL.match(tok):
            raise DSLError(f"WILD levels are three-digit numbers, got {tok!r}")
        return int(tok)

    def wild(self) -> dict:
        dept = self.take()
        if not DEPT.match(dept):
            raise DSLError(f"bad department {dept!r}")
        self.take(",")
        lo = self.level()
        self.take(",")
        hi = self.level()
        if lo > hi:
            raise DSLError("WILD min_level is above max_level")
        return {"op": "WILD", "dept": dept, "min_level": lo, "max_level": hi}

    def course(self) -> dict:
        code = self.take()
        if not CODE.match(code):
            raise DSLError(f"bad course code {code!r}")
        grade, conc = None, False
        while self.peek() == ",":
            self.take(",")
            tok = self.take()
            if tok == "CONC" and not conc:
                conc = True
            elif tok in GRADES and grade is None and not conc:
                grade = tok
            else:
                raise DSLError(f"unexpected {tok!r} in COURSE")
        return {"op": "COURSE", "code": code, "min_grade": grade, "concurrent": conc}


def parse(s: str) -> dict:
    """Read a formula string into a node dict. Raises DSLError if it does not parse."""
    if not isinstance(s, str):
        raise DSLError("formula must be a string")
    p = _Parser(_tokens(s))
    node = p.node()
    if p.peek() is not None:
        raise DSLError(f"extra input after the formula: {p.peek()!r}")
    return node


def to_dsl(node: dict) -> str:
    """Print a node dict in the one spacing the grammar accepts."""
    op = node["op"]
    if op == "COURSE":
        parts = [node["code"]]
        if node.get("min_grade"):
            parts.append(node["min_grade"])
        if node.get("concurrent"):
            parts.append("CONC")
        return f"COURSE({','.join(parts)})"
    if op in ("AND", "OR"):
        return f"{op}({', '.join(to_dsl(a) for a in node['args'])})"
    if op == "NOF":
        return f"NOF({node['n']}, {', '.join(to_dsl(a) for a in node['args'])})"
    if op == "WILD":
        return f"WILD({node['dept']},{node['min_level']},{node['max_level']})"
    return f"{op}({node['label']})"


def _normalize(node: dict) -> dict:
    """Flatten nested AND/OR of the same kind, drop repeated args, sort args by printed form.

    A one-argument AND or OR becomes its argument. NOF keeps its args as a set (it counts
    distinct courses), but is never flattened or collapsed, because n depends on the group.
    """
    op = node["op"]
    if op not in GROUP_OPS:
        return node
    args = []
    for a in node["args"]:
        a = _normalize(a)
        if op != "NOF" and a["op"] == op:
            args.extend(a["args"])
        else:
            args.append(a)
    keyed = {to_dsl(a): a for a in args}
    args = [keyed[k] for k in sorted(keyed)]
    if op != "NOF" and len(args) == 1:
        return args[0]
    return {**node, "args": args}


def canonical(s: str) -> str:
    """One printed form per formula up to argument order, nesting and repeats.

    Equal canonical strings mean the same rule. Different strings can still mean the same rule
    (prereq.eval.equiv decides that), so use this for exact match, not for equivalence.
    """
    return to_dsl(_normalize(parse(s)))


def is_valid(s: str) -> bool:
    try:
        parse(s)
    except DSLError:
        return False
    return True


def atoms(node: dict) -> set[str]:
    """The leaf conditions of a node as strings, in the format the executor builds transcripts from.

    COURSE:CMSC330@C-   COURSE:CMSC330@any   COURSE:MATH140@C-+CONC
    WILD:MATH:400-499   PERMISSION:DEPT   STANDING:JUNIOR   OTHER:MISC
    """
    op = node["op"]
    if op in GROUP_OPS:
        out: set[str] = set()
        for a in node["args"]:
            out |= atoms(a)
        return out
    if op == "COURSE":
        tag = f"COURSE:{node['code']}@{node.get('min_grade') or 'any'}"
        return {tag + ("+CONC" if node.get("concurrent") else "")}
    if op == "WILD":
        return {f"WILD:{node['dept']}:{node['min_level']}-{node['max_level']}"}
    return {f"{op}:{node['label']}"}


def walk(node: dict):
    """Yield the node and every node under it, parents first."""
    yield node
    for a in node.get("args", ()):
        yield from walk(a)


def course_codes(node: dict) -> set[str]:
    """The course codes named in COURSE nodes. WILD ranges are not expanded."""
    return {n["code"] for n in walk(node) if n["op"] == "COURSE"}


__all__ = [
    "CODE", "DEPT", "DSLError", "GRADES", "GRAMMAR_PATH", "LABELS", "NODE_NAMES", "atoms",
    "canonical", "course_codes", "is_valid", "parse", "to_dsl", "walk",
]  # fmt: skip
