"""Stand-in for prereq.dsl until Keegan's parser is merged.

It implements the interface from the handoff doc (parse, to_dsl, canonical, is_valid, atoms)
for the text syntax we agreed on, so the scorer and the tests run today. The moment
src/prereq/dsl.py exists, prereq.eval._dsl picks it up and this file is no longer used.
Keegan: if your syntax differs from what is below, the fixtures in tests/fixtures will fail
first. Change the fixtures or tell Madhur, but do not let both versions drift.

Text syntax:

    COURSE(CMSC330,C-)         grade is optional: COURSE(CMSC330)
    COURSE(MATH140,CONC)       completed or concurrently enrolled
    COURSE(MATH140,C-,CONC)    grade first, then CONC
    AND(a, b, ...)             two or more args
    OR(a, b, ...)              two or more args
    NOF(2, a, b, ...)          at least 2 distinct courses from the union of the args
    WILD(MATH,400,499)         any course in the department with the level in range
    PERMISSION(DEPT|INSTR)  STANDING(FRESH|SOPH|JUNIOR|SENIOR|GRAD)  OTHER(PROGRAM|EXAM|MISC)
"""

from __future__ import annotations

import re

GRADES = ("D-", "D", "D+", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+")
LABELS = {
    "PERMISSION": {"DEPT", "INSTR"},
    "STANDING": {"FRESH", "SOPH", "JUNIOR", "SENIOR", "GRAD"},
    "OTHER": {"PROGRAM", "EXAM", "MISC"},
}
NODE_NAMES = {"COURSE", "AND", "OR", "NOF", "WILD", *LABELS}

CODE = re.compile(r"^[A-Z]{4}\d{3}[A-Z]*$")
DEPT = re.compile(r"^[A-Z]{4}$")
_TOKEN = re.compile(r"\s*(?:([A-Za-z0-9+\-]+)|([(),]))")


class DSLError(ValueError):
    pass


def _tokens(s):
    s = s.strip()
    out, pos = [], 0
    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m:
            raise DSLError(f"unexpected character near {s[pos:pos + 12]!r}")
        out.append(m.group(1) or m.group(2))
        pos = m.end()
    return out


class _Parser:
    def __init__(self, tokens):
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

    def node(self):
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
            dept = self.take()
            if not DEPT.match(dept):
                raise DSLError(f"bad department {dept!r}")
            self.take(",")
            lo = self.integer()
            self.take(",")
            hi = self.integer()
            if lo > hi:
                raise DSLError("WILD min_level is above max_level")
            node = {"op": "WILD", "dept": dept, "min_level": lo, "max_level": hi}
        else:
            label = self.take()
            if label not in LABELS[name]:
                raise DSLError(f"bad {name} label {label!r}")
            node = {"op": name, "label": label}
        self.take(")")
        return node

    def nodes(self):
        args = [self.node()]
        while self.peek() == ",":
            self.take(",")
            args.append(self.node())
        return args

    def integer(self):
        tok = self.take()
        if not tok.isdigit():
            raise DSLError(f"expected a number, got {tok!r}")
        return int(tok)

    def course(self):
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


def parse(s):
    if not isinstance(s, str):
        raise DSLError("formula must be a string")
    p = _Parser(_tokens(s))
    node = p.node()
    if p.peek() is not None:
        raise DSLError(f"extra input after the formula: {p.peek()!r}")
    return node


def _normalize(node):
    op = node["op"]
    if op in ("AND", "OR", "NOF"):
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
        out = dict(node)
        out["args"] = args
        return out
    return node


def to_dsl(node):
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


def canonical(s):
    return to_dsl(_normalize(parse(s)))


def is_valid(s):
    try:
        parse(s)
    except DSLError:
        return False
    return True


def atoms(node):
    op = node["op"]
    if op in ("AND", "OR", "NOF"):
        out = set()
        for a in node["args"]:
            out |= atoms(a)
        return out
    if op == "COURSE":
        tag = f"COURSE:{node['code']}@{node.get('min_grade') or 'any'}"
        return {tag + ("+CONC" if node.get("concurrent") else "")}
    if op == "WILD":
        return {f"WILD:{node['dept']}:{node['min_level']}-{node['max_level']}"}
    return {f"{op}:{node['label']}"}
