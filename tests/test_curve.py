import csv
import json
from pathlib import Path

import pytest

from prereq.eval.curve import build, main, parse_name

FIX = Path(__file__).parent / "fixtures"
GOLD = FIX / "mini_gold.jsonl"
UNI = FIX / "mini_courses.jsonl"
PRED_ROWS = [json.loads(line) for line in (FIX / "mini_pred.jsonl").read_text().splitlines()]
GOLD_ROWS = {json.loads(line)["id"]: json.loads(line) for line in GOLD.read_text().splitlines()}


def _write(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


@pytest.fixture
def preds(tmp_path):
    d = tmp_path / "preds"
    d.mkdir()
    test_rows = [r for r in PRED_ROWS if r["id"] in ("S0004", "S0005")]
    _write(d / "regex__rules_v0__n0__s0__test.jsonl", test_rows)
    # Seed 0 gets S0004 wrong and S0005 invalid. Seed 1 gets S0004 right.
    _write(d / "lora__qwen1.5b__n50__s0__test.jsonl", test_rows)
    right = GOLD_ROWS["S0004"]["gold"]
    fixed = [dict(r, pred=right) if r["id"] == "S0004" else r for r in test_rows]
    _write(d / "lora__qwen1.5b__n50__s1__test.jsonl", fixed)
    _write(d / "lora__qwen1.5b__n50__s0__dev.jsonl", PRED_ROWS)  # another split
    _write(d / "notes.jsonl", [])  # not a predictions name
    return d


def test_parse_name():
    meta = parse_name("experiments/preds/lora_cd__llama1b__n400__s2__test.jsonl")
    assert meta["system"] == "lora_cd" and meta["model"] == "llama1b"
    assert (meta["n_train"], meta["seed"], meta["split"]) == (400, 2, "test")
    assert parse_name("notes.jsonl") is None


def test_build_averages_over_seeds(preds, tmp_path):
    out = tmp_path / "results"
    _, curve, _, skipped = build(preds, GOLD, out, "test", UNI)
    assert sorted(skipped) == ["lora__qwen1.5b__n50__s0__dev.jsonl", "notes.jsonl"]
    by_system = {r["system"]: r for r in curve}
    assert set(by_system) == {"regex", "lora"}
    lora = by_system["lora"]
    assert lora["n_seeds"] == 2
    assert lora["equiv"] == pytest.approx(0.25)  # 0 on seed 0, 0.5 on seed 1
    assert lora["equiv_sd"] == pytest.approx(0.35355, abs=1e-4)
    assert by_system["regex"]["n_seeds"] == 1
    assert by_system["regex"]["equiv_sd"] != by_system["regex"]["equiv_sd"]  # nan, one seed
    with (out / "curve.csv").open() as f:
        assert len(list(csv.DictReader(f))) == 2
    with (out / "runs.csv").open() as f:
        assert len(list(csv.DictReader(f))) == 3


def test_groups_and_heldout(preds, tmp_path):
    out = tmp_path / "results"
    _, _, groups, _ = build(preds, GOLD, out, "test", UNI, by=["heldout"], heldout={"MATH"})
    values = {(g["system"], g["value"]) for g in groups}
    assert values == {(s, v) for s in ("lora", "regex") for v in ("heldout", "seen")}
    lora_seen = next(g for g in groups if g["system"] == "lora" and g["value"] == "seen")
    assert lora_seen["equiv"] == pytest.approx(0.5)  # S0004 only: wrong on seed 0, right on seed 1


def test_cli(preds, tmp_path, capsys):
    out = tmp_path / "results"
    code = main(["--preds", str(preds), "--gold", str(GOLD), "--universe", str(UNI),
                 "--out", str(out)])  # fmt: skip
    assert code == 0
    printed = capsys.readouterr().out
    assert "lora" in printed and "regex" in printed


def test_no_matching_files_is_an_error(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError):
        build(empty, GOLD, tmp_path / "out", "test", UNI)
