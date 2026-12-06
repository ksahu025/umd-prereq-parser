import csv
from pathlib import Path

import pytest

from prereq.eval.errors import main, tag_pair

FIX = Path(__file__).parent / "fixtures"

CASES = [
    ("AND(COURSE(CMSC131), COURSE(CMSC132))", "COURSE(CMSC131)", ["missing_course"]),
    ("COURSE(CMSC131)", "AND(COURSE(CMSC131), COURSE(CMSC132))", ["extra_course"]),
    ("COURSE(CMSC131,C-)", "COURSE(CMSC131)", ["grade_dropped"]),
    ("COURSE(CMSC131)", "COURSE(CMSC131,C-)", ["grade_added"]),
    ("COURSE(CMSC131,C-)", "COURSE(CMSC131,B)", ["grade_changed"]),
    ("COURSE(MATH140,CONC)", "COURSE(MATH140)", ["concurrent_mismatch"]),
    ("AND(COURSE(CMSC131), PERMISSION(DEPT))", "COURSE(CMSC131)", ["label_missing"]),
    ("COURSE(CMSC131)", "AND(COURSE(CMSC131), OTHER(EXAM))", ["label_extra"]),
    ("PERMISSION(DEPT)", "PERMISSION(INSTR)", ["label_missing", "label_extra"]),
    ("NOF(2, WILD(MATH,400,499))", "NOF(2, WILD(MATH,300,499))", ["wild_mismatch"]),
    ("NOF(2, COURSE(MATH401), COURSE(MATH402), COURSE(MATH410))",
     "NOF(1, COURSE(MATH401), COURSE(MATH402), COURSE(MATH410))", ["nof_count"]),
    # The same atoms grouped differently: a scope error.
    ("AND(OR(COURSE(CMSC131), COURSE(CMSC132)), COURSE(MATH140))",
     "OR(COURSE(CMSC131), AND(COURSE(CMSC132), COURSE(MATH140)))", ["structure"]),
]  # fmt: skip


@pytest.mark.parametrize("gold, pred, expected", CASES)
def test_tags(gold, pred, expected):
    assert tag_pair(gold, pred) == expected


def test_cli_lists_only_the_errors(tmp_path, capsys):
    out = tmp_path / "errors.csv"
    code = main(["--pred", str(FIX / "mini_pred.jsonl"), "--gold", str(FIX / "mini_gold.jsonl"),
                 "--universe", str(FIX / "mini_courses.jsonl"), "--out", str(out)])  # fmt: skip
    assert code == 0
    with out.open() as f:
        rows = {r["id"]: r for r in csv.DictReader(f)}
    assert set(rows) == {"S0004", "S0005"}  # the other three are equivalent to gold
    assert rows["S0004"]["tags"] == "grade_dropped"
    assert rows["S0005"]["status"] == "invalid" and rows["S0005"]["tags"] == "invalid"
    assert rows["S0004"]["category"] == "" and rows["S0004"]["text"].startswith("Minimum grade")
    assert "grade_dropped" in capsys.readouterr().out


def test_per_file_sample(tmp_path):
    out = tmp_path / "errors.csv"
    main(["--pred", str(FIX / "mini_pred.jsonl"), "--gold", str(FIX / "mini_gold.jsonl"),
          "--universe", str(FIX / "mini_courses.jsonl"), "--per-file", "1",
          "--out", str(out)])  # fmt: skip
    with out.open() as f:
        assert len(list(csv.DictReader(f))) == 1
