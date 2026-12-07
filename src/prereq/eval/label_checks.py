"""Checks and a plain-English readback for labels that a person is reviewing.

    check_label(text, formula)  -> list of short warnings, empty if nothing looks off
    readback(formula)           -> the formula as an indented English outline
    build_row(sentence, ...)    -> a gold record with provenance fields

The checks are plain pattern matching on the sentence and the formula. They flag, they do not
decide: a warning can be wrong (a sentence that names a course it does not require), and a
formula with no warnings can still be wrong. The reviewer reads the readback against the
sentence and decides.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from prereq.eval._dsl import dsl
from prereq.eval.score import course_codes

CODE = re.compile(r"\b([A-Z]{4})\s?(\d{3}[A-Z]?)\b")
GRADE = re.compile(
    r"\b(?i:grade|minimum|min\.?)\s+(?:(?i:of)\s+)?(?:(?i:a)\s+)?([A-D][+-]?)(?![A-Za-z0-9])"
)
LEVEL = re.compile(r"\b(\d)00[- ]level\b|\bor higher\b|\band above\b", re.IGNORECASE)


def _walk(node):
    yield node
    for arg in node.get("args", ()):
        yield from _walk(arg)


def check_label(text, formula):
    """Warnings for one (sentence, formula) pair."""
    if not isinstance(formula, str) or not dsl.is_valid(formula):
        return ["formula does not parse"]
    nodes = list(_walk(dsl.parse(formula)))
    warnings = []

    in_text = {a + b for a, b in CODE.findall(text)}
    in_formula = course_codes(dsl.parse(formula))
    if in_text - in_formula:
        warnings.append(
            "in the sentence, not the formula: " + ", ".join(sorted(in_text - in_formula))
        )
    if in_formula - in_text:
        warnings.append(
            "in the formula, not the sentence: " + ", ".join(sorted(in_formula - in_text))
        )

    text_grades = {g.upper() for g in GRADE.findall(text)}
    formula_grades = {n["min_grade"] for n in nodes if n["op"] == "COURSE" and n.get("min_grade")}
    if text_grades and not formula_grades:
        warnings.append(f"sentence names grade {', '.join(sorted(text_grades))}, formula has none")
    elif formula_grades and not text_grades:
        warnings.append(
            f"formula has grade {', '.join(sorted(formula_grades))}, sentence names none"
        )
    elif text_grades != formula_grades:
        warnings.append(
            f"grades differ: sentence {sorted(text_grades)}, formula {sorted(formula_grades)}"
        )

    has_conc = any(n["op"] == "COURSE" and n.get("concurrent") for n in nodes)
    says_conc = bool(re.search(r"concurrent", text, re.IGNORECASE))
    if says_conc and not has_conc:
        warnings.append("sentence mentions concurrent enrollment, formula has no CONC")
    if has_conc and not says_conc:
        warnings.append("formula has CONC, sentence does not mention concurrent enrollment")

    labels = {f"{n['op']}:{n['label']}" for n in nodes if "label" in n}
    if re.search(r"permission of[^.;]*department|department[^.;]*permission", text, re.IGNORECASE):
        if "PERMISSION:DEPT" not in labels:
            warnings.append(
                "sentence asks for department permission, formula has no PERMISSION(DEPT)"
            )
    if re.search(r"permission of[^.;]*instructor", text, re.IGNORECASE):
        if "PERMISSION:INSTR" not in labels:
            warnings.append(
                "sentence asks for instructor permission, formula has no PERMISSION(INSTR)"
            )

    if LEVEL.search(text) and not any(n["op"] == "WILD" for n in nodes):
        warnings.append("sentence talks about a level or 'or higher', formula has no WILD")
    return warnings


def _grade(node):
    return f" (grade {node['min_grade']} or better)" if node.get("min_grade") else ""


def readback(formula):
    """An indented English outline of a formula. Raises ValueError if it does not parse."""
    if not isinstance(formula, str) or not dsl.is_valid(formula):
        raise ValueError("formula does not parse")
    lines = []

    def say(node, depth):
        pad = "  " * depth
        op = node["op"]
        if op == "COURSE":
            conc = ", can be taken at the same time" if node.get("concurrent") else ""
            lines.append(f"{pad}{node['code']}{_grade(node)}{conc}")
        elif op in ("AND", "OR"):
            lines.append(f"{pad}{'ALL of' if op == 'AND' else 'ANY of'}:")
            for arg in node["args"]:
                say(arg, depth + 1)
        elif op == "NOF":
            lines.append(f"{pad}AT LEAST {node['n']} of:")
            for arg in node["args"]:
                say(arg, depth + 1)
        elif op == "WILD":
            span = f"{node['min_level']} to {node['max_level']}"
            lines.append(f"{pad}any {node['dept']} course numbered {span}")
        elif op == "PERMISSION":
            who = {"DEPT": "the department", "INSTR": "the instructor"}[node["label"]]
            lines.append(f"{pad}permission of {who}")
        elif op == "STANDING":
            lines.append(f"{pad}class standing: {node['label'].lower()}")
        else:
            lines.append(f"{pad}other condition: {node['label'].lower()}")

    say(dsl.parse(formula), 0)
    return "\n".join(lines)


def read_jsonl(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def build_row(sentence, draft, final, annotator, ambiguous=False, drafted_by="claude", now=None,
              reviewer=None):
    """A gold record for a reviewed label, keeping the draft and who made it. reviewer is
    recorded as reviewed_by when someone other than the annotator did the review."""
    row = {k: sentence[k] for k in ("id", "course", "dept", "text", "bucket", "split")
           if k in sentence}  # fmt: skip
    row.update({
        "annotator": annotator,
        "gold": final,
        "ambiguous": bool(ambiguous),
        "draft_by": drafted_by,
        "draft": draft,
        "edited": final != draft,
        "reviewed_at": (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })  # fmt: skip
    if reviewer:
        row["reviewed_by"] = reviewer
    return row


def save_rows(path, rows):
    """Write the rows to path, replacing the file in one step."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    tmp.replace(p)


def summarize(drafts, labels):
    """(reviewed, edited, ambiguous, left) counts for a set of drafts and the saved labels."""
    done = {r["id"]: r for r in labels}
    ids = [d["id"] for d in drafts]
    reviewed = [done[i] for i in ids if i in done]
    return (
        len(reviewed),
        sum(1 for r in reviewed if r.get("edited")),
        sum(1 for r in reviewed if r.get("ambiguous")),
        len(ids) - len(reviewed),
    )
