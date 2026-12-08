import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("make_table1", ROOT / "tools/make_table1.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)


def test_counts_splits_buckets_templates_and_departments():
    rows = [
        {"split": "train", "dept": "CMSC", "bucket": "easy", "text": "CMSC131"},
        {"split": "train", "dept": "MATH", "bucket": "easy", "text": "MATH140"},  # same template
        {"split": "dev", "dept": "MATH", "bucket": "hard", "text": "1 course from (MATH140)"},
        {"split": "test", "dept": "CHEM", "bucket": "medium", "text": "CHEM135; and MATH140"},
    ]
    out = T.table(rows, {"CHEM"})
    assert "| Train | 2 | 2 | 0 | 0 | 1 | 2 |" in out
    assert "| Test, seen | 0 | 0 | 0 | 0 | 0 | 0 |" in out
    assert "| Test, held out | 1 | 0 | 1 | 0 | 1 | 1 |" in out
    assert "| Total | 4 | 2 | 1 | 1 | 3 | 3 |" in out


def test_all_539_sentences_give_the_table_in_section_4():
    rows = [json.loads(ln) for ln in open(ROOT / "data/interim/sentences_v1.jsonl")]
    heldout = set(json.load(open(ROOT / "data/gold/splits.json"))["heldout_depts"])
    out = T.table(rows, heldout)
    assert "| Total | 539 | 56 | 241 | 242 | 436 | 26 |" in out
    assert "| Train | 259 | 23 | 108 | 128 | 197 | 22 |" in out


def test_replace_keeps_the_rest_of_the_section():
    md = "intro\n\n**Table 1.** old caption\n\n| a |\n| --- |\n| 1 |\n\n**Limits.** text\n"
    new = T.replace_table1(md, "**Table 1.** new\n\n| b |\n| --- |\n| 2 |\n")
    assert new == "intro\n\n**Table 1.** new\n\n| b |\n| --- |\n| 2 |\n\n**Limits.** text\n"
