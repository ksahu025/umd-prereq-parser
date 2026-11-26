import csv
from pathlib import Path

from prereq.eval.score import main, run, wilson

FIX = Path(__file__).parent / "fixtures"
PRED = FIX / "mini_pred.jsonl"
GOLD = FIX / "mini_gold.jsonl"
UNI = FIX / "mini_courses.jsonl"


def _all(summary):
    return next(s for s in summary if s["group"] == "all")


def test_whole_fixture():
    rows, summary = run(PRED, GOLD, universe=UNI)
    s = _all(summary)
    assert s["n"] == 5
    assert s["valid"] == 4 / 5  # S0005 is missing a closing parenthesis
    assert s["exact"] == 2 / 5  # S0001 as written, S0002 with the args reordered
    assert s["equiv"] == 3 / 5  # S0003 is a rewrite that only the equivalence check accepts
    assert s["undecided"] == 0
    by_id = {r["id"]: r for r in rows}
    assert by_id["S0003"]["equiv"] is True and by_id["S0003"]["exact"] is False
    assert by_id["S0004"]["equiv"] is False  # the grades are missing
    assert by_id["S0005"]["valid"] is False and by_id["S0005"]["equiv"] is False


def test_split_filter():
    _, summary = run(PRED, GOLD, split="test", universe=UNI)
    s = _all(summary)
    assert s["n"] == 2
    assert s["valid"] == 1 / 2
    assert s["equiv"] == 0


def test_groups_by_bucket():
    _, summary = run(PRED, GOLD, universe=UNI, by=["bucket"])
    n = {s["value"]: s["n"] for s in summary if s["group"] == "bucket"}
    assert n == {"easy": 1, "hard": 3, "medium": 1}


def test_groups_by_heldout_department():
    _, summary = run(PRED, GOLD, universe=UNI, by=["heldout"], heldout={"MATH"})
    n = {s["value"]: s["n"] for s in summary if s["group"] == "heldout"}
    assert n == {"heldout": 1, "seen": 4}  # only S0005 is a MATH sentence


def test_course_code_precision_and_recall():
    rows, summary = run(PRED, GOLD, universe=UNI)
    s = _all(summary)
    # Every code in a valid prediction is a gold code, and the invalid one finds none.
    assert s["code_precision"] == 1.0
    assert s["code_recall"] < 1.0
    assert next(r for r in rows if r["id"] == "S0005")["code_tp"] == 0


def test_missing_prediction_counts_as_wrong(tmp_path):
    short = tmp_path / "short.jsonl"
    short.write_text(PRED.read_text().splitlines()[0] + "\n")
    _, summary = run(short, GOLD, universe=UNI)
    s = _all(summary)
    assert s["n"] == 5
    assert s["has_pred"] == 1 / 5
    assert s["equiv"] == 1 / 5


def test_no_universe_leaves_wild_rows_undecided(tmp_path):
    # S0005's prediction is invalid here, so make a valid one that needs the course list.
    gold = tmp_path / "gold.jsonl"
    gold.write_text(GOLD.read_text().splitlines()[4] + "\n")
    pred = tmp_path / "pred.jsonl"
    pred.write_text(
        '{"id": "S0005", "pred": "OR(AND(COURSE(CMSC330), COURSE(CMSC351)),'
        ' NOF(2, WILD(MATH,400,499), COURSE(MATH401)))"}\n'
    )
    _, summary = run(pred, gold)
    assert _all(summary)["undecided"] == 1
    _, summary = run(pred, gold, universe=UNI)
    assert _all(summary)["undecided"] == 0


def test_writes_csvs(tmp_path):
    out = tmp_path / "res" / "mini.csv"
    run(PRED, GOLD, universe=UNI, by=["bucket"], out=out)
    with out.open() as f:
        assert len(list(csv.DictReader(f))) == 5
    with out.with_suffix(".summary.csv").open() as f:
        assert [r["group"] for r in csv.DictReader(f)] == ["all", "bucket", "bucket", "bucket"]


def test_cli_prints_a_table(capsys):
    code = main(["--pred", str(PRED), "--gold", str(GOLD), "--universe", str(UNI)])
    assert code == 0
    assert "equiv" in capsys.readouterr().out


def test_wilson_interval():
    lo, hi = wilson(160, 200)
    assert abs(lo - 0.739) < 0.002 and abs(hi - 0.850) < 0.002  # 80% on 200 rows: +-5.5 points
    assert wilson(0, 0)[0] != wilson(0, 0)[0]  # nan
