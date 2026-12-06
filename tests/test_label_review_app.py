import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = Path(__file__).parent.parent
FIX = Path(__file__).parent / "fixtures"


def _app(tmp_path, monkeypatch):
    gold = [json.loads(x) for x in (FIX / "mini_gold.jsonl").read_text().splitlines()]
    drafts = tmp_path / "drafts.jsonl"
    rows = [{"id": g["id"], "draft": g["gold"]} for g in gold[:3]]
    rows[2]["draft"] = "COURSE(CMSC131"  # a draft that does not parse
    drafts.write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setenv("LABEL_SENTENCES", str(FIX / "mini_gold.jsonl"))
    monkeypatch.setenv("LABEL_DRAFTS", str(drafts))
    monkeypatch.setenv("LABEL_OUT", str(tmp_path / "labels.jsonl"))
    return AppTest.from_file(str(ROOT / "scripts" / "label_review.py"), default_timeout=30)


def test_accepting_saves_a_row_and_moves_on(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch).run()
    assert not at.exception
    assert at.text_area[0].value.startswith("AND(COURSE(CMSC216")
    at.button(key="accept").click().run()
    saved = [json.loads(x) for x in (tmp_path / "labels.jsonl").read_text().splitlines()]
    assert [r["id"] for r in saved] == ["S0001"]
    assert saved[0]["edited"] is False and saved[0]["draft_by"] == "claude"
    assert at.session_state.pos == 1 and not at.exception


def test_edit_and_ambiguous_are_recorded(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch).run()
    at.text_area[0].set_value("COURSE(CMSC216)").run()
    at.checkbox[0].check().run()
    at.button(key="accept").click().run()
    row = json.loads((tmp_path / "labels.jsonl").read_text().splitlines()[0])
    assert row["gold"] == "COURSE(CMSC216)" and row["edited"] is True and row["ambiguous"] is True
    assert row["draft"].startswith("AND(")


def test_a_draft_that_does_not_parse_cannot_be_accepted(tmp_path, monkeypatch):
    at = _app(tmp_path, monkeypatch).run()
    for _ in range(2):
        at.button(key="accept").click().run()
    assert at.session_state.pos == 2
    assert at.error and "does not parse" in at.error[0].value
    assert at.button(key="accept").disabled
