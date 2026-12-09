import json

import pytest

from prereq.baseline.run import main
from prereq.eval._dsl import dsl


def _write_jsonl(path, rows):
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )


def test_run_writes_selected_predictions_without_sentence_text(tmp_path, capsys):
    data = tmp_path / "sentences.jsonl"
    splits = tmp_path / "splits.json"
    output_dir = tmp_path / "preds"
    rows = [
        {"id": "S1", "text": "MATH115"},
        {"id": "S2", "text": "???"},
        {"course": "CMSC999", "text": "junior standing"},
    ]
    _write_jsonl(data, rows)
    splits.write_text(
        json.dumps(
            {
                "train": ["S1"],
                "dev": ["S2", "CMSC999"],
                "test": [],
            }
        ),
        encoding="utf-8",
    )

    assert (
        main(
            [
                "--data",
                str(data),
                "--splits",
                str(splits),
                "--split",
                "dev",
                "--out-dir",
                str(output_dir),
            ]
        )
        == 0
    )

    output_path = output_dir / "regex__rules_v1__n0__s0__dev.jsonl"
    assert output_path.exists()
    predictions = [
        json.loads(line) for line in output_path.read_text(encoding="utf-8").splitlines()
    ]
    assert len(predictions) == 2
    assert set(predictions[0]) == {
        "id",
        "system",
        "model",
        "n_train",
        "seed",
        "pred",
        "valid",
    }
    assert predictions[0] == {
        "id": "S2",
        "system": "regex",
        "model": "rules_v1",
        "n_train": 0,
        "seed": 0,
        "pred": None,
        "valid": False,
    }
    assert predictions[1] == {
        "id": "CMSC999",
        "system": "regex",
        "model": "rules_v1",
        "n_train": 0,
        "seed": 0,
        "pred": dsl.canonical("STANDING(JUNIOR)"),
        "valid": True,
    }

    printed = capsys.readouterr().out
    assert "rows written: 2" in printed
    assert "valid count: 1" in printed
    assert "None count: 1" in printed
    assert "???" not in printed
    assert "junior standing" not in printed


def test_non_all_split_requires_splits_file(tmp_path):
    data = tmp_path / "sentences.jsonl"
    _write_jsonl(data, [{"id": "S1", "text": "MATH115"}])
    with pytest.raises(SystemExit):
        main(["--data", str(data), "--split", "test"])


def test_no_matching_rows_is_an_error(tmp_path):
    data = tmp_path / "sentences.jsonl"
    splits = tmp_path / "splits.json"
    _write_jsonl(data, [{"id": "S1", "text": "MATH115"}])
    splits.write_text(
        json.dumps({"train": [], "dev": [], "test": []}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="no rows match"):
        main(
            [
                "--data",
                str(data),
                "--splits",
                str(splits),
                "--split",
                "test",
            ]
        )


def test_version_flag_writes_a_file_named_for_that_version(tmp_path):
    data = tmp_path / "sentences.jsonl"
    _write_jsonl(data, [{"id": "S1", "text": "Minimum grade of a C- in MATH140"}])
    expected_by_version = {"rules_v1": "COURSE(MATH140,A)", "rules_v2": "COURSE(MATH140,C-)"}
    for version, expected in expected_by_version.items():
        assert main(["--data", str(data), "--version", version, "--out-dir", str(tmp_path)]) == 0
        path = tmp_path / f"regex__{version}__n0__s0__all.jsonl"
        row = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        assert row["model"] == version
        assert row["pred"] == dsl.canonical(expected)


def test_unknown_version_is_refused(tmp_path):
    data = tmp_path / "sentences.jsonl"
    _write_jsonl(data, [{"id": "S1", "text": "MATH115"}])
    with pytest.raises(SystemExit):
        main(["--data", str(data), "--version", "rules_v3", "--out-dir", str(tmp_path)])

