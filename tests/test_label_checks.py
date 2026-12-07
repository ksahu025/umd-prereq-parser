import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from prereq.eval.label_checks import (
    build_row,
    check_label,
    read_jsonl,
    readback,
    save_rows,
    summarize,
)

FIX = Path(__file__).parent / "fixtures"
GOLD = [json.loads(x) for x in (FIX / "mini_gold.jsonl").read_text().splitlines()]


@pytest.mark.parametrize("row", GOLD, ids=[r["id"] for r in GOLD])
def test_fixture_gold_has_no_warnings(row):
    assert check_label(row["text"], row["gold"]) == []


G216 = "Minimum grade of C- in CMSC216"
C216 = "COURSE(CMSC216,C-)"
BOTH = "AND(COURSE(CMSC216,C-), COURSE(CMSC250,C-))"

CASES = [
    (G216 + " and CMSC250.", C216, "in the sentence, not the formula: CMSC250"),
    (G216 + ".", BOTH, "in the formula, not the sentence: CMSC250"),
    (G216 + ".", "COURSE(CMSC216)", "sentence names grade C-, formula has none"),
    ("CMSC216.", C216, "formula has grade C-, sentence names none"),
    (G216 + ".", "COURSE(CMSC216,B)", "grades differ"),
    ("CMSC216 or concurrent enrollment in MATH140.", "AND(COURSE(CMSC216), COURSE(MATH140))",
     "no CONC"),
    ("CMSC216.", "COURSE(CMSC216,CONC)", "formula has CONC"),
    ("CMSC216; and permission of the department.", "COURSE(CMSC216)", "no PERMISSION(DEPT)"),
    ("CMSC216; or permission of the instructor.", "COURSE(CMSC216)", "no PERMISSION(INSTR)"),
    ("Two 400-level MATH courses.", "NOF(2, COURSE(MATH401), COURSE(MATH402))",
     "formula has no WILD"),
    ("CMSC216.", "COURSE(CMSC216", "formula does not parse"),
]  # fmt: skip


@pytest.mark.parametrize("text, formula, expected", CASES)
def test_warnings(text, formula, expected):
    assert any(expected in w for w in check_label(text, formula)), check_label(text, formula)


@pytest.mark.parametrize("text", [
    "Minimum of C- in CMSC216.",
    "Minimum of a C- from (CMSC216).",
    "Minimum grade of C- or better in CMSC216.",
])  # fmt: skip
def test_grade_wordings_the_catalog_uses(text):
    assert check_label(text, C216) == []


def test_minimum_of_a_course_is_not_a_grade():
    assert check_label("A minimum of a course in CMSC216.", "COURSE(CMSC216)") == []


def test_none_formula_is_a_parse_failure():
    assert check_label("CMSC216.", None) == ["formula does not parse"]


def test_readback_outline():
    formula = (
        "AND(COURSE(CMSC330,C-), OR(COURSE(MATH140,CONC), PERMISSION(INSTR)), "
        "NOF(2, WILD(MATH,400,499)), STANDING(JUNIOR), OTHER(EXAM))"
    )
    out = readback(formula)
    assert out.splitlines() == [
        "ALL of:",
        "  CMSC330 (grade C- or better)",
        "  ANY of:",
        "    MATH140, can be taken at the same time",
        "    permission of the instructor",
        "  AT LEAST 2 of:",
        "    any MATH course numbered 400 to 499",
        "  class standing: junior",
        "  other condition: exam",
    ]


def test_readback_rejects_a_bad_formula():
    with pytest.raises(ValueError):
        readback("COURSE(")


def test_build_row_keeps_the_draft_and_marks_edits():
    sentence = {**GOLD[0], "extra": "ignored"}
    now = datetime(2026, 12, 5, 22, 0, tzinfo=UTC)
    same = build_row(sentence, "COURSE(CMSC216,C-)", "COURSE(CMSC216,C-)", "madhur", now=now)
    assert same["edited"] is False and same["draft_by"] == "claude" and "extra" not in same
    assert same["reviewed_at"] == "2026-12-05T22:00:00Z" and same["annotator"] == "madhur"
    changed = build_row(sentence, "COURSE(CMSC216,C-)", "COURSE(CMSC216)", "madhur", ambiguous=True)
    assert (
        changed["edited"] is True
        and changed["ambiguous"] is True
        and changed["draft"] == "COURSE(CMSC216,C-)"
    )


def test_build_row_records_a_reviewer_only_when_given():
    row = build_row(GOLD[0], "COURSE(CMSC216)", "COURSE(CMSC216)", "madhur")
    assert "reviewed_by" not in row
    row = build_row(GOLD[0], "COURSE(CMSC216)", "COURSE(CMSC216)", "madhur", reviewer="claude")
    assert row["reviewed_by"] == "claude" and row["annotator"] == "madhur"


def test_save_and_summarize_round_trip(tmp_path):
    drafts = [{"id": r["id"], "draft": r["gold"]} for r in GOLD]
    first = build_row(GOLD[0], GOLD[0]["gold"], GOLD[0]["gold"], "madhur")
    second = build_row(GOLD[1], GOLD[1]["gold"], "COURSE(CMSC330)", "madhur", ambiguous=True)
    rows = [first, second]
    path = tmp_path / "out" / "labels_madhur.jsonl"
    save_rows(path, rows)
    assert not path.with_suffix(".jsonl.tmp").exists()
    assert summarize(drafts, read_jsonl(path)) == (2, 1, 1, 3)
    assert read_jsonl(tmp_path / "missing.jsonl") == []
