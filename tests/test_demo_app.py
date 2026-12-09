import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = Path(__file__).parent.parent
TEXT = ("Minimum grade of C- in CMSC330 and CMSC351; and permission of CMNS-Computer Science "
        "department")
ROWS = [
    {"id": "S1", "course": "CMSC431", "dept": "CMSC", "text": TEXT, "bucket": "medium",
     "split": "test", "ambiguous": False,
     "gold": "AND(COURSE(CMSC330,C-), COURSE(CMSC351,C-), PERMISSION(DEPT))"},
    {"id": "S2", "course": "CMSC132", "dept": "CMSC", "text": "CMSC131; and MATH140",
     "bucket": "hard", "split": "train", "ambiguous": True, "gold": "AND(COURSE(CMSC131"},
]


def _app(tmp_path, monkeypatch):
    gold = tmp_path / "gold.jsonl"
    gold.write_text("".join(json.dumps(r) + "\n" for r in ROWS))
    monkeypatch.setenv("PREREQ_GOLD", str(gold))
    monkeypatch.setenv("PREREQ_SYSTEM", "none")  # no prediction files, no adapter
    return AppTest.from_file(str(ROOT / "app" / "demo.py"), default_timeout=30)


def _html(at):
    return " ".join(m.value for m in at.markdown)


def test_ticking_courses_changes_the_verdict(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch).run()
    assert not at.exception and "Start with an example" in _html(at)
    assert at.radio(key="src").disabled

    at.selectbox(key="course").set_value("CMSC431").run()
    assert "Not yet. 3 things are missing." in _html(at)

    at.checkbox(key="tk_CMSC330").check().run()
    at.checkbox(key="tk_CMSC351").check().run()
    html = _html(at)
    assert "Not yet. 1 thing is missing." in html and "permission of the department" in html

    at.checkbox(key="fl_PERMISSION:DEPT").check().run()
    assert "You meet the prerequisites for CMSC431." in _html(at)

    at.selectbox(key="gr_CMSC351").set_value("D").run()
    assert "You need a C- or better in CMSC351. You have a D." in _html(at)
    assert not at.exception


def test_transcript_survives_switching_courses(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch).run()
    at.selectbox(key="course").set_value("CMSC431").run()
    at.checkbox(key="tk_CMSC330").check().run()
    at.selectbox(key="course").set_value("CMSC132").run()
    at.selectbox(key="course").set_value("CMSC431").run()
    assert at.checkbox(key="tk_CMSC330").value and "CMSC330 (B)" in _html(at)


def test_a_formula_that_does_not_parse_shows_an_error_card(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch)
    at.query_params["course"] = "CMSC132"
    at.run()
    assert not at.exception
    assert "We couldn&#x27;t read this formula." in _html(at) or \
        "We couldn't read this formula." in _html(at)
    assert "Flagged ambiguous" in _html(at)


def test_random_transcript_uses_the_executor(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch).run()
    at.selectbox(key="course").set_value("CMSC431").run()
    at.button[[b.label for b in at.button].index("Random transcript")].click().run()
    assert not at.exception and any("seed 1" in c.value for c in at.caption)
