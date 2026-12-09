"""Pure helpers for app/demo.py: data loading, node status, English text, blockers and HTML.

No Streamlit import here, so everything is unit tested in tests/test_demo_lib.py.
Eligibility always comes from prereq.executor; nothing in this file decides it.
"""

from __future__ import annotations

import glob
import json
import logging
import re
from html import escape
from pathlib import Path

from prereq.eval._dsl import dsl
from prereq.eval.curve import parse_name
from prereq.executor import GRADES, _wild_codes, evaluate, explain

log = logging.getLogger(__name__)

CODE_RE = re.compile(r"[A-Z]{4}\d{3}[A-Z]?")
UI_GRADES = tuple(reversed(GRADES)) + ("F",)  # A+ first, for dropdowns
STANDINGS = ("FRESH", "SOPH", "JUNIOR", "SENIOR", "GRAD")
_SVG = ('<svg class="pp-icon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" '
        'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round">{}</svg>')
ICON = {  # one stroke weight, drawn inline so the page needs no icon font or network
    "check": _SVG.format('<path d="M3.5 8.5l3 3 6-7"/>'),
    "cross": _SVG.format('<path d="M4.5 4.5l7 7M11.5 4.5l-7 7"/>'),
    "ring": _SVG.format('<circle cx="8" cy="8" r="4.5"/>'),
    "dash": _SVG.format('<path d="M4.5 8h7"/>'),
}
STATUS = {  # css suffix, icon, word
    "met": ("met", ICON["check"], "Met"),
    "missing": ("missing", ICON["cross"], "Missing"),
    "option": ("option", ICON["ring"], "Option"),
    "not needed": ("notneeded", ICON["dash"], "Not needed"),
}
FLAG_TEXT = {
    "PERMISSION:DEPT": "Permission of the department",
    "PERMISSION:INSTR": "Permission of the instructor",
    "OTHER:EXAM": "An exam requirement, such as an AP or placement score",
    "OTHER:PROGRAM": "Admission to a specific program",
    "OTHER:MISC": "Another condition stated in the catalog",
    **{f"STANDING:{s}": f"{w} standing" for s, w in zip(
        STANDINGS, ("Freshman", "Sophomore", "Junior", "Senior", "Graduate"), strict=True)},
}


# ---------- data ----------

def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def gold_rows(root, path=None):
    """gold_v1.jsonl once it exists, else every data/gold/labels_*.jsonl."""
    if path:
        return read_jsonl(path)
    v1 = Path(root) / "data/gold/gold_v1.jsonl"
    if v1.exists():
        return read_jsonl(v1)
    return [r for f in sorted(glob.glob(str(Path(root) / "data/gold/labels_*.jsonl")))
            for r in read_jsonl(f)]


def preds_by_id(root, system, model):
    """id -> predicted formula from experiments/preds/{system}__{model}__*.jsonl.

    The final run wins: the largest training size, then the lowest seed, so the demo shows the
    model the report's Table 3 uses and not a learning curve point.
    """
    files = glob.glob(str(Path(root) / f"experiments/preds/{system}__{model}__*.jsonl"))
    runs = sorted((-m["n_train"], m["seed"], f) for f in files if (m := parse_name(f)))
    out = {}
    for *_, f in runs:
        for r in read_jsonl(f):
            out.setdefault(r["id"], r.get("pred"))
    return out


def build_entries(rows, catalog, heldout):
    """One entry per course code. If a course has more than one row, the first wins."""
    out = {}
    for r in rows:
        code = r.get("course")
        if code in out:
            log.warning("course %s has more than one gold row; using %s", code, out[code]["id"])
            continue
        out[code] = {
            "id": r["id"], "course": code, "dept": r.get("dept") or code[:4],
            "title": (catalog.get(code) or {}).get("title"), "text": r["text"],
            "bucket": r.get("bucket", ""), "split": r.get("split", ""),
            "ambiguous": bool(r.get("ambiguous")), "heldout": r.get("dept") in heldout,
            "gold": r.get("gold"),
        }
    return out


def filter_courses(entries, dept=None, bucket=None, heldout_only=False):
    return sorted(c for c, e in entries.items()
                  if (not dept or e["dept"] == dept) and (not bucket or e["bucket"] == bucket)
                  and (not heldout_only or e["heldout"]))


def examples(entries):
    """One course per bucket for the empty state; CMSC first because the audience knows it."""
    out = []
    for b in ("easy", "medium", "hard"):
        pool = sorted((e["dept"] != "CMSC", c) for c, e in entries.items() if e["bucket"] == b)
        if pool:
            out.append((b, pool[0][1]))
    return out


def parse(formula):
    """(node, None) or (None, error message). Never raises."""
    if not formula:
        return None, "There is no formula for this sentence."
    try:
        return dsl.parse(formula), None
    except Exception as e:  # noqa: BLE001  any parser error becomes an inline card
        return None, f"{type(e).__name__}: {e}"


# ---------- formula structure ----------

def walk(node, path=()):
    yield path, node
    for i, a in enumerate(node.get("args", [])):
        yield from walk(a, path + (i,))


def course_codes(node):
    """Codes of COURSE leaves in order of first appearance."""
    return list(dict.fromkeys(n["code"] for _, n in walk(node) if n["op"] == "COURSE"))


def concurrent_codes(node):
    return {n["code"] for _, n in walk(node) if n["op"] == "COURSE" and n.get("concurrent")}


def wild_nodes(node):
    return [n for _, n in walk(node) if n["op"] == "WILD"]


def flags_used(node):
    return {f"{n['op']}:{n['label']}" for _, n in walk(node) if "label" in n}


def at(node, path):
    for i in path:
        node = node["args"][i]
    return node


# ---------- transcript ----------

def standing_flags(level):
    """A senior also has junior standing: every standing up to the one picked."""
    if level not in STANDINGS:
        return set()
    return {f"STANDING:{s}" for s in STANDINGS[: STANDINGS.index(level) + 1]}


def build_transcript(courses, in_progress=(), flags=(), standing=None):
    """The dict executor.evaluate reads. A course both taken and in progress counts as taken."""
    flags = {f for f in flags if not f.startswith("STANDING:")} | standing_flags(standing)
    return {"courses": dict(courses), "in_progress": sorted(set(in_progress) - set(courses)),
            "flags": sorted(flags)}


def state_from_transcript(t):
    """Inverse of build_transcript, for loading executor.random_transcript output."""
    st = [f.split(":")[1] for f in t.get("flags", []) if f.startswith("STANDING:")]
    return {
        "courses": dict(t.get("courses", {})),
        "in_progress": set(t.get("in_progress", [])),
        "flags": {f for f in t.get("flags", []) if not f.startswith("STANDING:")},
        "standing": max(st, key=STANDINGS.index) if st else None,
    }


# ---------- status ----------

def statuses(node, t, universe=None):
    """path -> met | missing | option | not needed, each from evaluate() on that subtree.

    An unmet node takes its context from its parent: under the root or a missing AND it is
    missing, under an unmet OR or NOF (or an option AND) it is an option, and under a met OR
    or NOF (or a not needed node) it is not needed.
    """
    out = {}

    def go(n, ctx, path):
        met = evaluate(n, t, universe)
        out[path] = "met" if met else ctx
        if "args" not in n:
            return
        if n["op"] == "AND":
            child = out[path]
        elif met or ctx == "not needed":
            child = "not needed"
        else:
            child = "option"
        for i, a in enumerate(n["args"]):
            go(a, child, path + (i,))

    go(node, "missing", ())
    return out


def code_status(node, sm):
    """code -> status of its COURSE leaf; when a code appears twice the best status wins."""
    order = ("met", "missing", "option", "not needed")
    out = {}
    for path, n in walk(node):
        if n["op"] == "COURSE":
            s = sm[path]
            if n["code"] not in out or order.index(s) < order.index(out[n["code"]]):
                out[n["code"]] = s
    return out


def nof_count(node, t):
    """Display only: distinct courses counted toward an NOF, mirroring executor.evaluate."""
    codes = set()
    for a in node["args"]:
        if a["op"] == "COURSE" and evaluate(a, t):
            codes.add(a["code"])
        elif a["op"] == "WILD":
            codes |= _wild_codes(a, t)
    extra = sum(evaluate(a, t) for a in node["args"] if a["op"] not in ("COURSE", "WILD"))
    return len(codes) + extra, sorted(codes)


# ---------- English ----------

def english(n):
    op = n["op"]
    if op == "COURSE":
        s = n["code"] + (f" with a {n['min_grade']} or better" if n.get("min_grade") else "")
        return s + (" (taking it now also counts)" if n.get("concurrent") else "")
    if op == "AND":
        return "All of these"
    if op == "OR":
        return "Any one of these"
    if op == "NOF":
        return f"At least {n['n']} different courses from these"
    if op == "WILD":
        d, lo, hi = n["dept"], n["min_level"], n["max_level"]
        if lo <= 100 and hi >= 999:
            return f"Any {d} course"
        if lo % 100 == 0 and hi == lo + 99:
            return f"Any {lo}-level {d} course"
        if hi >= 999:
            return f"{d}{lo} or any higher {d} course"
        return f"Any {d} course numbered {lo} to {hi}"
    return FLAG_TEXT.get(f"{op}:{n['label']}", f"{op} {n['label']}")


def item_text(n):
    """Short text for one option inside a blocker sentence."""
    if n["op"] == "AND":
        return " and ".join(item_text(a) for a in n["args"])
    if n["op"] == "OR":
        return join_or([item_text(a) for a in n["args"]])
    if n["op"] == "NOF":
        return f"{n['n']} of ({', '.join(item_text(a) for a in n['args'])})"
    if n["op"] == "OTHER":  # the long FLAG_TEXT has a comma, which breaks an "a, b, or c" list
        return {"EXAM": "an exam requirement (AP or placement)",
                "PROGRAM": "admission to a specific program"}.get(n["label"],
                                                                  "another catalog condition")
    return _lower(english(n))


def join_or(items):
    items = list(dict.fromkeys(items))  # OTHER(EXAM) can repeat inside one OR
    if len(items) <= 2:
        return " or ".join(items)
    return ", ".join(items[:-1]) + ", or " + items[-1]


def _lower(s):
    return s[0].lower() + s[1:] if s[:1].isupper() and not CODE_RE.match(s) else s


def _article(grade):
    return "an" if grade[0] in "AF" else "a"


def blocker_text(n, t):
    op = n["op"]
    if op == "COURSE":
        code, grade = n["code"], t.get("courses", {}).get(n["code"])
        if grade is None and code in t.get("in_progress", []) and not n.get("concurrent"):
            return f"{code} has to be completed, not in progress."
        have = f"You have {_article(grade)} {grade}." if grade else ""
        if grade is not None and n.get("min_grade"):
            return f"You need a {n['min_grade']} or better in {code}. {have}"
        if grade is not None:
            return f"You need to pass {code}. {have}"
        return f"You need {english(n)}. It isn't on your list yet."
    if op == "OR":
        return f"You need any one of: {join_or([item_text(a) for a in n['args']])}."
    if op == "NOF":
        k, codes = nof_count(n, t)
        have = f" ({', '.join(codes)})" if codes else ""
        return f"You need {n['n']} courses from this list. You have {k}{have}."
    if op == "WILD":
        return f"You need {_lower(english(n))}. Add it under Other courses you've taken."
    if op == "STANDING":
        return f"You need {_lower(english(n))}. Set it under Other conditions."
    if op in ("PERMISSION", "OTHER"):
        verb = "have it" if op == "PERMISSION" else "meet it"
        return f"You need {_lower(english(n))}. Tick it under Other conditions if you {verb}."
    return f"You need {item_text(n)}."


def blocking_paths(node, t, universe=None):
    """Paths of the clauses explain() reports as blocking, e.g. "AND/2 ..." -> (1,)."""
    out = []
    for b in explain(node, t, universe)["blocking"]:
        head = b.split(" ", 1)[0] if b.startswith("AND/") else ""
        out.append(tuple(int(x) - 1 for x in head.split("/")[1::2]))
    return out


def blockers(node, t, universe=None):
    return [blocker_text(at(node, p), t) for p in blocking_paths(node, t, universe)]


def missing_headline(k):
    return f"Not yet. {k} thing is missing." if k == 1 else f"Not yet. {k} things are missing."


# ---------- HTML (every dynamic string goes through escape) ----------

def _pill(status, inner, cls="pp-pill"):
    suffix, icon, word = STATUS[status]
    return (f'<span class="{cls} pp-s-{suffix}" title="{word}">{icon}{inner}'
            f'<span class="pp-sr">{word}</span></span>')


def highlight(text, cs):
    """The sentence with every course code as a pill coloured by its status in the tree."""
    out, last = [], 0
    for m in CODE_RE.finditer(text):
        out.append(escape(text[last:m.start()]))
        code = m.group()
        if code in cs:
            out.append(_pill(cs[code], escape(code)))
        else:
            out.append(f'<span class="pp-pill pp-s-plain">{escape(code)}</span>')
        last = m.end()
    out.append(escape(text[last:]))
    return "".join(out)


def legend():
    return '<div class="pp-legend">' + "".join(
        f'<span class="pp-legend-item pp-t-{STATUS[s][0]}">{STATUS[s][1]}{STATUS[s][2]}</span>'
        for s in STATUS) + "</div>"


def group_header(n, sm, path, t):
    if n["op"] == "NOF":
        k, _ = nof_count(n, t)
        return f"At least {n['n']} of these", f"{min(k, n['n'])} of {n['n']} met"
    title = "All of these" if n["op"] == "AND" else "Any one of these"
    k = sum(sm[path + (i,)] == "met" for i in range(len(n["args"])))
    return title, f"{k} of {len(n['args'])} met"


def tree_html(node, sm, t, path=()):
    status = sm[path]
    suffix, icon, word = STATUS[status]
    if "args" not in node:
        return (f'<div class="pp-leaf pp-leaf-{suffix}">'
                f'<span class="pp-status pp-t-{suffix}">{icon}{word}</span>'
                f'<span class="pp-leaf-text">{escape(english(node))}</span>'
                f'<code class="pp-code">{escape(dsl.to_dsl(node))}</code></div>')
    title, count = group_header(node, sm, path, t)
    kids = "".join(tree_html(a, sm, t, path + (i,)) for i, a in enumerate(node["args"]))
    return ('<div class="pp-group">'
            f'<div class="pp-group-head"><span class="pp-status pp-t-{suffix}">{icon}{word}</span>'
            f'<span class="pp-group-title">{escape(title)}</span>'
            f'<span class="pp-count">{escape(count)}</span></div>'
            f'<div class="pp-kids">{kids}</div></div>')
