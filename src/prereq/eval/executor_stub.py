"""Stand-in for prereq.executor until Kshitij's executor is merged.

It follows the interface in the handoff doc:

    evaluate(node, t, universe) -> bool
    random_transcript(rng, atoms, universe) -> dict

A transcript looks like {"courses": {"CMSC330": "B+"}, "in_progress": ["MATH240"],
"flags": ["PERMISSION:DEPT"]}. Rules, all [ASSUMED] until Kshitij's version says otherwise:
a course counts as completed when its grade is a letter grade from D- to A+; COURSE(c, g)
needs a completed grade of at least g; with CONC an in-progress course counts too; WILD and
NOF count completed courses only, and NOF counts each course once.

The atoms are the strings dsl_stub.atoms writes, such as COURSE:CMSC330@C-,
COURSE:MATH140@any+CONC, WILD:MATH:400-499 and PERMISSION:DEPT.
"""

from __future__ import annotations

import re

from prereq.eval.dsl_stub import GRADES

RANK = {g: i for i, g in enumerate(GRADES, start=1)}
CODE = re.compile(r"^([A-Z]{4})(\d{3})[A-Z]*$")


def _completed(t, code):
    return t.get("courses", {}).get(code) in RANK


def _course_ok(node, t):
    code = node["code"]
    grade = t.get("courses", {}).get(code)
    need = RANK[node["min_grade"]] if node.get("min_grade") else 1
    if grade in RANK and RANK[grade] >= need:
        return True
    return bool(node.get("concurrent")) and code in t.get("in_progress", [])


def _wild_codes(node, t):
    out = set()
    for code in t.get("courses", {}):
        m = CODE.match(code)
        if m and _completed(t, code) and m.group(1) == node["dept"]:
            if node["min_level"] <= int(m.group(2)) <= node["max_level"]:
                out.add(code)
    return out


def evaluate(node, t, universe=None):
    op = node["op"]
    if op == "COURSE":
        return _course_ok(node, t)
    if op == "AND":
        return all(evaluate(a, t, universe) for a in node["args"])
    if op == "OR":
        return any(evaluate(a, t, universe) for a in node["args"])
    if op == "WILD":
        return bool(_wild_codes(node, t))
    if op == "NOF":
        counted, extra = set(), 0
        for a in node["args"]:
            if a["op"] == "COURSE":
                if _course_ok(a, t):
                    counted.add(a["code"])
            elif a["op"] == "WILD":
                counted |= _wild_codes(a, t)
            elif evaluate(a, t, universe):
                extra += 1
        return len(counted) + extra >= node["n"]
    return f"{op}:{node['label']}" in t.get("flags", [])


def _grade(rng):
    return rng.choice(GRADES)


def random_transcript(rng, atoms, universe=None):
    """A random transcript that mentions every course and flag in `atoms`."""
    courses, in_progress, flags = {}, [], []
    codes, wilds, labels = set(), [], []
    for atom in sorted(atoms):
        kind, _, rest = atom.partition(":")
        if kind == "COURSE":
            codes.add(rest.split("@")[0])
        elif kind == "WILD":
            dept, span = rest.split(":")
            lo, hi = (int(x) for x in span.split("-"))
            wilds.append((dept, lo, hi))
        else:
            labels.append(atom)
    for dept, lo, hi in wilds:
        if universe is not None:
            codes.update(universe.wild(dept, lo, hi))
        else:  # no course list, so invent four codes spread over the range
            step = max(1, (hi - lo + 1) // 4)
            codes.update(f"{dept}{n}" for n in range(lo, hi + 1, step))
    for code in sorted(codes):
        r = rng.random()
        if r < 0.30:
            continue
        if r < 0.40:
            in_progress.append(code)
        else:
            courses[code] = _grade(rng)
    for label in labels:
        if rng.random() < 0.5:
            flags.append(label)
    return {"courses": courses, "in_progress": in_progress, "flags": flags}
