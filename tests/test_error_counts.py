import csv

import pytest

from prereq.eval.error_counts import compare, counts_table, main, parse_category, read_coded


def write(path, rows, fields=("system", "id", "category", "in_sample")):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(fields))
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


@pytest.mark.parametrize(
    "value, expected",
    [("3", 3), (" 3 Scope ", 3), ("scope", 3), ("Missing or extra course", 4), ("9", 9),
     ("", None), (None, None), ("  ", None)],
)  # fmt: skip
def test_parse_category(value, expected):
    assert parse_category(value) == expected


@pytest.mark.parametrize("value", ["0", "10", "grammar"])
def test_parse_category_rejects(value):
    with pytest.raises(ValueError):
        parse_category(value)


def test_counts_table_adds_up(tmp_path):
    p = tmp_path / "e.csv"
    write(p, [
        {"system": "regex", "id": "S1", "category": "3"},
        {"system": "regex", "id": "S2", "category": "3 Scope"},
        {"system": "regex", "id": "S3", "category": "8"},
        {"system": "lora", "id": "S1", "category": "8"},
        {"system": "regex", "id": "S4", "category": ""},
    ])  # fmt: skip
    rows, uncoded = read_coded(p)
    assert (len(rows), uncoded) == (4, 1)
    lines = counts_table(rows).split("\n")
    assert lines[0] == "| Category | regex | lora | Total |"
    assert "| 3 Scope | 2 | 0 | 2 |" in lines
    assert "| 8 Non-course condition | 1 | 1 | 2 |" in lines
    assert lines[-1] == "| Total coded | 3 | 1 | 4 |"


def test_sample_only(tmp_path):
    p = tmp_path / "e.csv"
    write(p, [
        {"system": "regex", "id": "S1", "category": "3", "in_sample": "1"},
        {"system": "regex", "id": "S2", "category": "5", "in_sample": ""},
    ])  # fmt: skip
    rows, uncoded = read_coded(p, sample_only=True)
    assert [r["id"] for r in rows] == ["S1"] and uncoded == 0


def test_sample_only_needs_the_column(tmp_path):
    p = tmp_path / "e.csv"
    write(p, [{"system": "regex", "id": "S1", "category": "3"}],
          fields=("system", "id", "category"))  # fmt: skip
    with pytest.raises(ValueError, match="in_sample"):
        read_coded(p, sample_only=True)


def test_bad_category_names_the_row(tmp_path):
    p = tmp_path / "e.csv"
    write(p, [{"system": "regex", "id": "S7", "category": "12"}])
    with pytest.raises(ValueError, match="S7"):
        read_coded(p)


def test_compare_matches_on_system_and_id():
    def row(system, id_, category):
        return {"system": system, "id": id_, "category": category}

    first = [row("regex", "S1", 3), row("regex", "S2", 5), row("lora", "S1", 8)]
    second = [row("regex", "S1", 3), row("regex", "S2", 8), row("lora", "S9", 8)]
    n, same, differ = compare(first, second)
    assert (n, same) == (2, 1)
    assert differ == [("regex", "S2", 5, 8)]


def test_main_prints_table_and_comparison(tmp_path, capsys):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    def rows(second):
        return [{"system": "regex", "id": "S1", "category": "3"},
                {"system": "regex", "id": "S2", "category": second}]  # fmt: skip

    write(a, rows("5"))
    write(b, rows("4"))
    main(["--csv", str(a), "--second", str(b)])
    out = capsys.readouterr().out
    assert "| Total coded | 2 | 2 |" in out
    assert "Both coded 2 rows; same category on 1." in out
    assert "regex S2: 5 Grade vs 4 Missing or extra course" in out
