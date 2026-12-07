"""Turn a raw generation into one DSL formula string.

    clean(raw) -> (formula, valid)

Steps, each only when needed: take the text after a code fence or a "Formula:" label, start at
the first node name, normalise spacing and case, cut everything after the parentheses balance,
close any that are left open, then rebuild the tree leniently (an AND or OR with one argument
becomes that argument, label synonyms such as INSTRUCTOR become INSTR, "CMSC 330" becomes
CMSC330). The result is checked with the scorer's own parser. If it still does not parse, the
cleaned string is returned with valid=False; the scorer counts it as invalid.
"""

from __future__ import annotations

import re

from prereq.llm.dsl import is_valid

NODES = ("COURSE", "AND", "OR", "NOF", "WILD", "PERMISSION", "STANDING", "OTHER")
GRADES = {"D-", "D", "D+", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+"}
SYNONYMS = {
    "PERMISSION": {"INSTRUCTOR": "INSTR", "DEPARTMENT": "DEPT", "DEPARTMENTAL": "DEPT"},
    "STANDING": {
        "FRESHMAN": "FRESH", "SOPHOMORE": "SOPH", "JR": "JUNIOR", "SR": "SENIOR",
        "GRADUATE": "GRAD",
    },
    "OTHER": {"MAJOR": "PROGRAM", "ADMISSION": "PROGRAM", "TEST": "EXAM", "PLACEMENT": "EXAM"},
}  # fmt: skip
_START = re.compile(r"\b(" + "|".join(NODES) + r")\s*\(", re.IGNORECASE)
_SPACED_CODE = re.compile(r"\b([A-Za-z]{4})\s+(\d{3}[A-Za-z]?)\b")
_TOKEN = re.compile(r"\s*([A-Za-z0-9+\-_.]+|[(),])")


def extract(raw):
    """The part of the generation that should be the formula, before any repair."""
    s = raw or ""
    fence = re.search(r"```[a-zA-Z]*\n?(.*?)(```|$)", s, re.DOTALL)
    if fence and _START.search(fence.group(1)):
        s = fence.group(1)
    m = _START.search(s)
    if not m:
        return s.strip().splitlines()[0].strip() if s.strip() else ""
    s = s[m.start():]
    depth, end = 0, None
    for i, ch in enumerate(s):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end is not None:
        return s[:end]
    # Unclosed: keep the first line, drop a dangling comma or half token, close the rest.
    s = s.splitlines()[0].rstrip()
    s = re.sub(r"[,\s]*[A-Za-z0-9+\-]*$", "", s) if not s.endswith(")") else s
    s = s.rstrip(", ")
    return s + ")" * max(0, s.count("(") - s.count(")"))


def _tokens(s):
    out, pos = [], 0
    while pos < len(s):
        m = _TOKEN.match(s, pos)
        if not m:
            if s[pos:].strip() == "":
                break
            raise ValueError(f"bad character {s[pos]!r}")
        out.append(m.group(1))
        pos = m.end()
    return out


def _tree(tokens, i=0):
    """Lenient parse: name ( arg, ... ) where an arg is a node or a bare word."""
    name = tokens[i]
    if i + 1 < len(tokens) and tokens[i + 1] == "(":
        i += 2
        args = []
        while i < len(tokens) and tokens[i] != ")":
            if tokens[i] == ",":
                i += 1
                continue
            arg, i = _tree(tokens, i)
            args.append(arg)
        return (name.upper(), args), i + 1
    return name, i + 1


def _render(node):
    if isinstance(node, str):
        return node
    name, args = node
    if name in ("AND", "OR"):
        args = [a for a in args if not isinstance(a, str)]
        flat = []
        for a in args:  # AND(AND(x, y), z) -> AND(x, y, z)
            flat.extend(a[1] if a[0] == name else [a])
        parts = [r for r in (_render(a) for a in flat) if r]  # drop empty, cut-off nodes
        if not parts:
            return ""
        if len(parts) == 1:
            return parts[0]
        return f"{name}({', '.join(parts)})"
    if name == "NOF":
        if not args:
            return "NOF()"
        n, rest = args[0], [r for r in (_render(a) for a in args[1:]) if r]
        return f"NOF({_render(n)}, {', '.join(rest)})"
    if name == "COURSE":
        parts = [str(a).upper() if isinstance(a, str) else _render(a) for a in args]
        parts = [p for p in parts if p]
        return f"COURSE({','.join(parts)})" if parts else ""
    if name == "WILD":
        parts = [str(a).upper() if isinstance(a, str) else _render(a) for a in args]
        return f"WILD({','.join(parts)})"
    if name in SYNONYMS:
        labels = [str(a).upper() for a in args if isinstance(a, str)]
        label = SYNONYMS[name].get(labels[0], labels[0]) if labels else ""
        return f"{name}({label})"
    return f"{name}({', '.join(_render(a) for a in args)})"


def repair(s):
    s = _SPACED_CODE.sub(lambda m: m.group(1).upper() + m.group(2).upper(), s)
    s = re.sub(r"\s+\(", "(", s)
    try:
        tokens = _tokens(s)
        if not tokens:
            return s
        tree, _ = _tree(tokens)
        return _render(tree)
    except (ValueError, IndexError):
        return s


def clean(raw):
    """(formula, valid). See the module docstring."""
    s = extract(raw)
    if is_valid(s):
        return s, True
    fixed = repair(s)
    if is_valid(fixed):
        return fixed, True
    return (fixed or s), False
