import pytest

from prereq.data import extract as extract_module
from prereq.data.extract import extract

PRE = "<strong>Prerequisite:</strong> "


def block(title, *extras):
    ps = "".join(f'<p class="courseblockextra">{e}</p>' for e in extras)
    return (
        f'<div class="courseblock"><p class="courseblocktitle"><strong>{title}</strong></p>'
        f'<p class="courseblockdesc">Some description.</p>{ps}</div>'
    )


def a(code):
    return f'<a href="/search/?P={code}" class="bubblelink code">{code}</a>'


CS = "CMNS-Computer Science department."
PAGE = "".join([
    block("CMSC131 Object-Oriented Programming I (4 Credits)",
          f"<strong>Corequisite:</strong> {a('MATH140')}.",
          f"<strong>Credit Only Granted for:</strong> {a('CMSC131')} or {a('CMSC133')}."),
    block("CMSC330 Organization of Programming Languages (3 Credits)",
          f"{PRE}Minimum grade of C- in {a('CMSC250')} and {a('CMSC216')}.",
          f"<strong>Restriction:</strong> Must be in a major within the {CS}"),
    block("CMSC424 Database Design (3 Credits)",
          f"{PRE}Minimum grade of C- in {a('CMSC351')} and {a('CMSC330')}; and permission of {CS}"),
    block("MATH115 Precalculus (3 Credits)",
          f"{PRE}Must have completed or be concurrently enrolled in {a('MATH113')} or higher."
          "<strong>Formerly:</strong> MATH112."),
    block("CHEM433 Atmospheric Chemistry (3 Credits)",
          f"{PRE}Minimum grade of C- in {a('CHEM271')}. Cross-listed with {a('AOSC433')}."),
    block("ENST411 Wetland Ecology (3 Credits)",
          f"{PRE}{a('BSCI330')}; or permission of instructor. Jointly offered w ith ENST611."),
    block("CMSC389E Special Topics (1-3 Credits)",
          f"{PRE}2 courses from ({a('CMSC330')}, {a('CMSC351')}, or {a('ENEE324')}); "
          "or a 400-level MATH course."),
])  # fmt: skip


def test_extract_courses():
    rows = {r["code"]: r for r in extract(f"<html><body>{PAGE}</body></html>")}
    assert list(rows) == [
        "CMSC131",
        "CMSC330",
        "CMSC424",
        "MATH115",
        "CHEM433",
        "ENST411",
        "CMSC389E",
    ]
    assert rows["CMSC131"]["prereq_text"] is None  # corequisite only: out of scope
    assert rows["CMSC330"]["prereq_text"] == "Minimum grade of C- in CMSC250 and CMSC216"
    assert rows["CMSC424"]["prereq_text"] == (
        "Minimum grade of C- in CMSC351 and CMSC330; and permission of " + CS[:-1]
    )
    assert rows["MATH115"]["prereq_text"] == (
        "Must have completed or be concurrently enrolled in MATH113 or higher"
    )
    assert rows["CMSC389E"]["prereq_text"] == (
        "2 courses from (CMSC330, CMSC351, or ENEE324); or a 400-level MATH course"
    )
    assert rows["CMSC389E"]["credits"] == "1-3"
    assert rows["CHEM433"]["prereq_text"] == "Minimum grade of C- in CHEM271"
    assert rows["ENST411"]["prereq_text"] == "BSCI330; or permission of instructor"
    assert rows["CMSC330"]["title"] == "Organization of Programming Languages"
    assert rows["CMSC330"]["dept"] == "CMSC"


def test_markup_change_fails_loudly():
    with pytest.raises(ValueError):
        extract("<html><body><p>nothing here</p></body></html>")


def test_no_raw_pages_leaves_the_catalog_alone(tmp_path, monkeypatch):
    courses, sentences = tmp_path / "courses.jsonl", tmp_path / "sentences_v0.jsonl"
    courses.write_text("tracked courses\n")
    sentences.write_text("tracked sentences\n")
    monkeypatch.setattr(extract_module, "RAW", tmp_path / "no_such_raw_dir")
    monkeypatch.setattr(extract_module, "COURSES", courses)
    monkeypatch.setattr(extract_module, "SENTENCES", sentences)
    with pytest.raises(SystemExit, match="No saved pages"):
        extract_module.main()
    assert courses.read_text() == "tracked courses\n"
    assert sentences.read_text() == "tracked sentences\n"
