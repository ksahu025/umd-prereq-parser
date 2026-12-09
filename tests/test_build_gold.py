"""Tests for tools/build_gold.py on a tiny made-up label set."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("build_gold", ROOT / "tools/build_gold.py")
build_gold = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_gold)


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def setup(tmp_path, labels):
    sentences = [
        {"id": "S0001", "course": "CMSC420", "dept": "CMSC", "text": "CMSC351", "bucket": "easy",
         "split": "train", "annotator": "a"},
        {"id": "S0002", "course": "CMSC430", "dept": "CMSC", "text": "CMSC330", "bucket": "easy",
         "split": "test", "annotator": "b"},
        {"id": "S0003", "course": "CMSC440", "dept": "CMSC", "text": "CMSC250", "bucket": "easy",
         "split": "dev", "annotator": "b"},
    ]  # fmt: skip
    write_jsonl(tmp_path / "sentences.jsonl", sentences)
    (tmp_path / "splits.json").write_text(
        json.dumps({"train": ["S0001"], "dev": ["S0003"], "test": ["S0002"]}), encoding="utf-8"
    )
    gold_dir = tmp_path / "gold"
    gold_dir.mkdir()
    for name, rows in labels.items():
        write_jsonl(gold_dir / f"labels_{name}.jsonl", rows)
    return build_gold.build(tmp_path / "sentences.jsonl", tmp_path / "splits.json", gold_dir)


def test_merges_files_and_reports_missing(tmp_path):
    rows, problems, report = setup(
        tmp_path,
        {
            "a": [{"id": "S0001", "gold": "COURSE( CMSC351 )", "edited": False, "draft_by": "x"}],
            "b": [{"id": "S0002", "gold": "COURSE(CMSC330,C-)", "ambiguous": True}],
            "b_blind": [{"id": "S0001", "gold": "COURSE(CMSC999)"}],
        },
    )
    assert problems == []
    assert [r["id"] for r in rows] == ["S0001", "S0002"]
    assert rows[0]["gold"] == "COURSE(CMSC351)"  # printed form
    assert rows[0]["annotator"] == "a" and rows[0]["draft_by"] == "x"
    assert rows[1]["ambiguous"] is True and rows[1]["split"] == "test"
    assert "gold rows: 2 of 3 sentences" in report
    assert "drafted rows: 0, edited after the draft: 0" in report
    assert "rows with no draft: 2" in report
    assert any("b dev 1" in line for line in report)


def test_duplicates_bad_formulas_and_unknown_ids_are_problems(tmp_path):
    _, problems, _ = setup(
        tmp_path,
        {
            "a": [
                {"id": "S0001", "gold": "COURSE(CMSC351)"},
                {"id": "S0009", "gold": "OTHER(MISC)"},
            ],
            "b": [{"id": "S0001", "gold": "COURSE(CMSC351)"}, {"id": "S0002", "gold": "AND(oops"}],
        },
    )
    assert any("already labelled" in p for p in problems)
    assert any("does not parse" in p for p in problems)
    assert any("S0009" in p for p in problems)


def test_split_mismatch_is_a_problem(tmp_path):
    _, problems, _ = setup(
        tmp_path, {"a": [{"id": "S0002", "gold": "COURSE(CMSC330)", "split": "train"}]}
    )
    assert any("split" in p for p in problems)
