import csv
import json
from pathlib import Path

import pytest

from prereq.eval.annotators import compare, main, summarize
from prereq.eval.score import read_jsonl
from prereq.eval.universe import SimpleUniverse

FIX = Path(__file__).parent / "fixtures"
GOLD = FIX / "mini_gold.jsonl"
UNI = SimpleUniverse.from_jsonl(FIX / "mini_courses.jsonl")


@pytest.fixture
def second_annotator(tmp_path):
    """The mini predictions, written as a second annotator's labels."""
    path = tmp_path / "labels_b.jsonl"
    rows = [{"id": r["id"], "gold": r["pred"]} for r in read_jsonl(FIX / "mini_pred.jsonl")]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def test_statuses(second_annotator):
    a = {r["id"]: r for r in read_jsonl(GOLD)}
    b = {r["id"]: r for r in read_jsonl(second_annotator)}
    rows = {r["id"]: r["status"] for r in compare(a, b, UNI)}
    assert rows == {
        "S0001": "exact",
        "S0002": "exact",  # same args in another order
        "S0003": "equivalent",  # distributed, but the same meaning
        "S0004": "different",  # grades missing
        "S0005": "invalid",
    }


def test_summary(second_annotator):
    a = {r["id"]: r for r in read_jsonl(GOLD)}
    b = {r["id"]: r for r in read_jsonl(second_annotator)}
    s = summarize(compare(a, b, UNI))
    assert s["n"] == 5
    assert s["agree"] == pytest.approx(3 / 5)
    assert s["exact"] == pytest.approx(2 / 5)
    assert s["n_different"] == 1 and s["n_invalid"] == 1 and s["n_undecided"] == 0


def test_only_shared_ids_are_compared(second_annotator):
    a = {r["id"]: r for r in read_jsonl(GOLD) if r["id"] in ("S0001", "S0002")}
    b = {r["id"]: r for r in read_jsonl(second_annotator)}
    assert len(compare(a, b, UNI)) == 2


def test_cli_writes_the_disagreements(second_annotator, tmp_path, capsys):
    out = tmp_path / "rows.csv"
    code = main(["--a", str(GOLD), "--b", str(second_annotator),
                 "--universe", str(FIX / "mini_courses.jsonl"), "--out", str(out)])  # fmt: skip
    assert code == 0
    assert "agree (equivalent): 60.0%" in capsys.readouterr().out
    with out.open() as f:
        statuses = [r["status"] for r in csv.DictReader(f)]
    assert sorted(statuses) == ["different", "equivalent", "invalid"]


def test_no_overlap_fails(tmp_path):
    empty = tmp_path / "empty.jsonl"
    empty.write_text("")
    assert main(["--a", str(GOLD), "--b", str(empty)]) == 1
