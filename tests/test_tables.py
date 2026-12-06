import csv
import json
from pathlib import Path

from prereq.eval.curve import build
from prereq.eval.tables import group_table, main, main_table, read_rows

FIX = Path(__file__).parent / "fixtures"
GOLD = FIX / "mini_gold.jsonl"
UNI = FIX / "mini_courses.jsonl"


def _write(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_tables_from_a_real_build(tmp_path):
    pred = [json.loads(x) for x in (FIX / "mini_pred.jsonl").read_text().splitlines()]
    gold = {json.loads(x)["id"]: json.loads(x) for x in GOLD.read_text().splitlines()}
    rows = [r for r in pred if r["id"] in ("S0004", "S0005")]
    fixed = [dict(r, pred=gold["S0004"]["gold"]) if r["id"] == "S0004" else r for r in rows]
    preds = tmp_path / "preds"
    preds.mkdir()
    _write(preds / "regex__rules_v0__n0__s0__test.jsonl", rows)
    _write(preds / "lora__qwen1.5b__n50__s0__test.jsonl", rows)
    _write(preds / "lora__qwen1.5b__n50__s1__test.jsonl", fixed)

    out = tmp_path / "results"
    build(preds, GOLD, out, "test", UNI, by=["bucket"])
    assert main(["--results", str(out), "--groups", "bucket"]) == 0

    t3 = (out / "table3_main.md").read_text().splitlines()
    assert t3[0].startswith("| System | Model | Train n")
    assert [row.split(" | ")[0] for row in t3[2:]] == ["| Rule parser", "| LoRA"]
    lora = t3[3].split(" | ")
    assert lora[2] == "50" and lora[3] == "2"  # largest size, two seeds
    assert lora[6].startswith("25.0 (")  # mean of 0 and 0.5, with a Wilson interval

    t4 = (out / "table4_groups.md").read_text()
    assert "| bucket |" in t4 and "Rule parser (rules_v0)" in t4


def test_largest_size_only(tmp_path):
    path = tmp_path / "curve.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["system", "model", "n_train", "n_seeds", "n", "valid", "exact", "equiv",
                    "equiv_sd", "agree", "code_precision", "code_recall"])  # fmt: skip
        for n, e in [(50, 0.5), (400, 0.7)]:
            w.writerow(["lora", "qwen", n, 3, 100, 0.9, 0.4, e, 0.02, 0.8, 0.9, 0.9])
    table = main_table(read_rows(path))
    assert "| 400 |" in table and "| 50 |" not in table
    assert "70.0 (60.4, 78.1)" in table
    assert group_table([], read_rows(path)).count("\n") == 2  # header only
