"""Check a parsed prerequisite formula against a transcript.

Nodes are the dicts dsl.parse returns (handoff, "Data formats"). A transcript looks like
    {"courses": {"CMSC330": "B+"}, "in_progress": ["MATH240"], "flags": ["PERMISSION:DEPT"]}
`universe` is anything with wild(dept, min_level, max_level) -> list of codes, such as
prereq.eval.universe.SimpleUniverse built from data/catalog/courses.jsonl. It may be None.

Rules: a course is completed when its grade is a letter from D- to A+ (F, W, P do not count).
COURSE(c, g) needs a completed grade of at least g; with CONC, being enrolled now also counts.
WILD matches completed courses only. NOF counts distinct courses across its COURSE and WILD
args, and any other arg counts once if it holds.
"""

import re

GRADES = ("D-", "D", "D+", "C-", "C", "C+", "B-", "B", "B+", "A-", "A", "A+")
RANK = {g: i for i, g in enumerate(GRADES)}
FLAG_OPS = {"PERMISSION", "STANDING", "OTHER"}
CODE = re.compile(r"([A-Z]{4})(\d{3})")
WILD_ATOM = re.compile(r"WILD:([A-Z]{4})\D+(\d{3})\D+(\d{3})")  # WILD:MATH:400-499


def _course_ok(node, t):
    grade = t.get("courses", {}).get(node["code"])
    need = RANK[node["min_grade"]] if node.get("min_grade") else 0
    if grade in RANK and RANK[grade] >= need:
        return True
    return bool(node.get("concurrent")) and node["code"] in t.get("in_progress", [])


def _wild_codes(node, t):
    out = set()
    for code, grade in t.get("courses", {}).items():
        m = CODE.match(code)
        if m and grade in RANK and m.group(1) == node["dept"]:
            if node["min_level"] <= int(m.group(2)) <= node["max_level"]:
                out.add(code)
    return out


def evaluate(node, t, universe=None):
    op = node["op"]
    if op == "AND":
        return all(evaluate(a, t, universe) for a in node["args"])
    if op == "OR":
        return any(evaluate(a, t, universe) for a in node["args"])
    if op == "COURSE":
        return _course_ok(node, t)
    if op == "WILD":
        return bool(_wild_codes(node, t))
    if op == "NOF":
        counted, extra = set(), 0
        for a in node["args"]:
            if a["op"] == "COURSE":
                counted |= {a["code"]} if _course_ok(a, t) else set()
            elif a["op"] == "WILD":
                counted |= _wild_codes(a, t)
            else:
                extra += evaluate(a, t, universe)
        return len(counted) + extra >= node["n"]
    if op in FLAG_OPS:
        return f"{op}:{node['label']}" in t.get("flags", [])
    raise ValueError(f"unknown op {op}")


def label(node):
    """Short name of a clause. Leaves use the same strings as dsl.atoms."""
    op = node["op"]
    if op == "COURSE":
        conc = "+CONC" if node.get("concurrent") else ""
        return f"COURSE:{node['code']}@{node.get('min_grade') or 'any'}{conc}"
    if op == "WILD":
        return f"WILD:{node['dept']}:{node['min_level']}-{node['max_level']}"
    if op in FLAG_OPS:
        return f"{op}:{node['label']}"
    inner = ", ".join(label(a) for a in node["args"])
    return f"NOF({node['n']}: {inner})" if op == "NOF" else f"{op}({inner})"


def _blocking(node, t, universe, path):
    if evaluate(node, t, universe):
        return []
    if node["op"] == "AND":
        here = f"{path}/AND" if path else "AND"
        return [
            b
            for i, a in enumerate(node["args"], 1)
            for b in _blocking(a, t, universe, f"{here}/{i}")
        ]
    # An unmet OR, NOF or leaf is one clause: a single fix inside it unblocks it.
    return [f"{path} {label(node)}".strip()]


def explain(node, t, universe=None):
    """{"met": bool, "blocking": ["AND/2 COURSE:CMSC351@C-", ...]}. Indices are 1 based."""
    blocking = _blocking(node, t, universe, "")
    return {"met": not blocking, "blocking": blocking}


def random_transcript(rng, atoms, universe=None):
    """Random transcript over the atoms of the formulas being compared. Seed it via rng."""
    courses, in_progress, flags = {}, [], []
    for atom in sorted(atoms):  # sorted, so a seeded rng gives the same transcript every run
        kind, _, rest = atom.partition(":")
        if kind in FLAG_OPS:
            if rng.random() < 0.5:
                flags.append(atom)
        elif kind == "COURSE":
            code = rest.split("@")[0]
            r = rng.random()
            if r < 0.15:
                in_progress.append(code)
            elif r < 0.65:
                courses[code] = rng.choice(GRADES + ("F",))
        elif kind == "WILD":
            dept, lo, hi = WILD_ATOM.match(atom).groups()
            lo, hi = int(lo), int(hi)
            pool = sorted(universe.wild(dept, lo, hi)) if universe is not None else []
            for _ in range(rng.randint(0, 3)):  # up to 3 courses, so NOF counts get exercised
                code = rng.choice(pool) if pool else f"{dept}{rng.randint(lo, hi)}"
                courses[code] = rng.choice(GRADES + ("F",))
        else:
            raise ValueError(f"unknown atom {atom}")
    return {"courses": courses, "in_progress": sorted(set(in_progress)), "flags": flags}
