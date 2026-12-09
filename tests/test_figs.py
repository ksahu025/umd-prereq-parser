import csv

import pytest

from prereq.eval.figs import learning_curve, main, plan, read_curve, spread

FIELDS = ["system", "model", "n_train", "n_seeds", "n", "valid", "exact", "equiv", "equiv_sd",
          "agree", "code_precision", "code_recall"]  # fmt: skip


def _row(system, model, n_train, equiv, sd="", seeds=3):
    return {"system": system, "model": model, "n_train": n_train, "n_seeds": seeds, "n": 300,
            "valid": 0.9, "exact": 0.4, "equiv": equiv, "equiv_sd": sd, "agree": 0.8,
            "code_precision": 0.9, "code_recall": 0.9}  # fmt: skip


def _write(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


ROWS = [
    _row("regex", "rules_v1", 0, 0.38, seeds=1),
    _row("fewshot", "qwen1.5b", 0, 0.41, seeds=1),
    *[_row("lora", "qwen1.5b", n, e, 0.03) for n, e in [(50, 0.5), (100, 0.6), (200, 0.7)]],
    *[_row("lora_cd", "qwen1.5b", n, e, 0.03) for n, e in [(50, 0.55), (100, 0.65), (200, 0.75)]],
    *[_row("lora", "llama1b", n, e, 0.04) for n, e in [(50, 0.4), (100, 0.5), (200, 0.6)]],
]


def test_spread_separates_close_labels_and_keeps_order():
    out = spread([80.0, 81.0, 40.0], gap=5)
    assert out[2] == 40.0
    assert out[1] - out[0] >= 5 - 1e-9
    assert out[0] == 80.0 and out[1] == 85.0


def test_spread_stays_inside_the_top_edge():
    out = spread([99.0, 100.0], gap=6, hi=100.0)
    assert max(out) <= 100.0 and out[1] - out[0] >= 6 - 1e-9


def test_plan_one_panel_per_model_with_references():
    panels = plan(read_rows(ROWS))
    assert list(panels) == ["llama1b", "qwen1.5b"]
    # The rule parser's model is not a curve model, so it shows in both panels.
    assert ("regex", "rules_v1") in panels["llama1b"]["refs"]
    assert ("regex", "rules_v1") in panels["qwen1.5b"]["refs"]
    # Few-shot belongs to qwen only.
    assert ("fewshot", "qwen1.5b") in panels["qwen1.5b"]["refs"]
    assert ("fewshot", "qwen1.5b") not in panels["llama1b"]["refs"]
    assert [r["n_train"] for r in panels["qwen1.5b"]["curves"]["lora"]] == [50, 100, 200]


def read_rows(rows):
    return [dict(r, n_train=int(r["n_train"]), n_seeds=int(r["n_seeds"]), n=int(r["n"]),
                 **{k: float(r[k]) if r[k] != "" else float("nan")
                    for k in ("valid", "exact", "equiv", "equiv_sd", "agree")})
            for r in rows]  # fmt: skip


def test_main_writes_png_and_svg(tmp_path):
    curve = tmp_path / "curve.csv"
    _write(curve, ROWS)
    out = tmp_path / "figs"
    assert main(["--curve", str(curve), "--out", str(out)]) == 0
    assert (out / "learning_curve.png").stat().st_size > 5000
    assert b"<svg" in (out / "learning_curve.svg").read_bytes()[:500]


def test_main_skips_when_there_is_no_curve(tmp_path, capsys):
    curve = tmp_path / "curve.csv"
    _write(curve, [ROWS[0], ROWS[1]])  # only the two flat systems
    out = tmp_path / "figs"
    assert main(["--curve", str(curve), "--out", str(out)]) == 0
    assert not out.exists()
    assert "skipping" in capsys.readouterr().err


def test_read_curve_parses_blanks_as_nan(tmp_path):
    curve = tmp_path / "curve.csv"
    _write(curve, ROWS[:2])
    rows = read_curve(curve)
    assert rows[0]["n_train"] == 0 and rows[0]["equiv_sd"] != rows[0]["equiv_sd"]


def test_unknown_metric_is_rejected():
    with pytest.raises(ValueError):
        learning_curve(read_rows(ROWS), "nope")


def test_hide_leaves_a_model_out_of_the_figure_but_not_out_of_the_csv(tmp_path, monkeypatch):
    curve = tmp_path / "curve.csv"
    _write(curve, [*ROWS, _row("regex", "rules_v2", 0, 0.39, seeds=1)])
    seen = []

    def fake_learning_curve(rows, metric):
        seen.append({(r["system"], r["model"]) for r in rows})
        return None

    monkeypatch.setattr("prereq.eval.figs.learning_curve", fake_learning_curve)
    assert main(["--curve", str(curve), "--out", str(tmp_path / "out")]) == 0
    assert main(["--curve", str(curve), "--out", str(tmp_path / "out"), "--hide", "rules_v2"]) == 0
    assert ("regex", "rules_v2") in seen[0]
    assert ("regex", "rules_v2") not in seen[1]
    assert ("regex", "rules_v1") in seen[1]
    assert "rules_v2" in curve.read_text()

