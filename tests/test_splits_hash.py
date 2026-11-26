import json

from prereq.eval.splits_hash import check, splits_hash


def test_order_does_not_matter():
    assert splits_hash(["S2", "S1", "S3"]) == splits_hash(["S3", "S1", "S2"])


def test_missing_file_passes(tmp_path):
    ok, _ = check(tmp_path / "nope.json")
    assert ok


def test_good_and_edited_files(tmp_path):
    path = tmp_path / "splits.json"
    ids = ["S0004", "S0005"]
    path.write_text(json.dumps({"test": ids, "sha256": splits_hash(ids)}))
    assert check(path)[0]
    path.write_text(json.dumps({"test": ids + ["S0006"], "sha256": splits_hash(ids)}))
    ok, msg = check(path)
    assert not ok and "mismatch" in msg


def test_missing_keys_fail(tmp_path):
    path = tmp_path / "splits.json"
    path.write_text(json.dumps({"test": ["S1"]}))
    assert not check(path)[0]
