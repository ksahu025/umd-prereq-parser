import json
import re
from pathlib import Path

import pytest

from prereq.baseline.rules import main, parse_rules, parse_rules_debug
from prereq.eval._dsl import dsl

CASES = [
    (
        "Minimum grade of C- in CMSC330 and CMSC351; and permission of "
        "CMNS-Computer Science department.",
        "AND(COURSE(CMSC330,C-), COURSE(CMSC351,C-), PERMISSION(DEPT))",
    ),
    (
        "Minimum grade of C- in CMSC131; or must have earned a score of 5 on the "
        "A Java AP exam; or must have earned a satisfactory score on the "
        "departmental placement exam; and minimum grade of C- in MATH140",
        "AND(OR(COURSE(CMSC131,C-), OTHER(EXAM), OTHER(EXAM)), COURSE(MATH140,C-))",
    ),
    (
        "1 course with a minimum grade of C- from (MATH240, MATH341, MATH461, "
        "ENEE290); and 1 course with a minimum grade of C- from (MATH241, MATH340)",
        "AND(OR(COURSE(MATH240,C-), COURSE(MATH341,C-), COURSE(MATH461,C-), "
        "COURSE(ENEE290,C-)), OR(COURSE(MATH241,C-), COURSE(MATH340,C-)))",
    ),
    (
        "MATH107, MATH113, or MATH115 with a C- or better; or permission of "
        "CMNS-Mathematics department",
        "OR(COURSE(MATH107,C-), COURSE(MATH113,C-), COURSE(MATH115,C-), "
        "PERMISSION(DEPT))",
    ),
    (
        "CHEM131; and (MATH131 or MATH136); and BSCI160, BSCI170, and either "
        "BSCI180 or (BSCI161 and BSCI171)",
        "AND(COURSE(CHEM131), OR(COURSE(MATH131), COURSE(MATH136)), "
        "COURSE(BSCI160), COURSE(BSCI170), OR(COURSE(BSCI180), "
        "AND(COURSE(BSCI161), COURSE(BSCI171))))",
    ),
    (
        "Minimum grade of C- in CMSC351 and CMSC330; and permission of "
        "CMNS-Computer Science department. Or must be in the "
        "(Computer Science (Doctoral), Computer Science (Master's)) program",
        "OR(AND(COURSE(CMSC351,C-), COURSE(CMSC330,C-), PERMISSION(DEPT)), "
        "OTHER(PROGRAM))",
    ),
    (
        "Minimum grade of C- in CMSC330 and CMSC351 and 1 course with a minimum "
        "grade of C- from (MATH240, MATH341, MATH461, ENEE290); or must be in the "
        "(Computer Science (Doctoral), Computer Science (Master's)) program; or "
        "permission of the instructor",
        "OR(AND(COURSE(CMSC330,C-), COURSE(CMSC351,C-), OR(COURSE(MATH240,C-), "
        "COURSE(MATH341,C-), COURSE(MATH461,C-), COURSE(ENEE290,C-))), "
        "OTHER(PROGRAM), PERMISSION(INSTR))",
    ),
    (
        "MATH241 and PHYS272; and must have completed or be concurrently enrolled "
        "in one of the following: (PHYS274, MATH243, MATH246 or equivalent)",
        "AND(COURSE(MATH241), COURSE(PHYS272), OR(COURSE(PHYS274,CONC), "
        "COURSE(MATH243,CONC), COURSE(MATH246,CONC), OTHER(MISC)))",
    ),
    (
        "two 400-level MATH courses",
        "NOF(2, WILD(MATH,400,499))",
    ),
    (
        "a 400-level MATH course",
        "WILD(MATH,400,499)",
    ),
    (
        "MATH115 or higher",
        "WILD(MATH,115,999)",
    ),
    (
        "junior standing",
        "STANDING(JUNIOR)",
    ),
    (
        "Must have math eligibility of MATH115 or higher",
        "OTHER(EXAM)",
    ),
    (
        "students who have taken courses with comparable content may contact the "
        "department",
        "OTHER(MISC)",
    ),
    (
        "1 course with a minimum grade of C- from (STAT400, STAT410); and must "
        "have completed or be concurrently enrolled in STAT401 or STAT420; "
        "students who do not meet the STAT401 or STAT420 requirement but who have "
        "taken a statistics course may contact the math department to confirm "
        "eligibility",
        "OR(AND(OR(COURSE(STAT400,C-), COURSE(STAT410,C-)), "
        "OR(COURSE(STAT401,CONC), COURSE(STAT420,CONC))), OTHER(MISC))",
    ),
    (
        "Minimum grade of C- in MATH241 or MATH340; and minimum grade of C- in "
        "STAT400 or STAT410; students who have taken courses with content "
        "comparable to STAT400 /410 may request permission of the instructor",
        "OR(AND(OR(COURSE(MATH241,C-), COURSE(MATH340,C-)), "
        "OR(COURSE(STAT400,C-), COURSE(STAT410,C-))), PERMISSION(INSTR))",
    ),
    (
        "(CMSC106, CMSC131, or ENEE150; or equivalent programming experience); "
        "and (2 courses from (CMSC330, CMSC351, ENEE324, or ENEE382); or any one "
        "of these courses and a 400-level MATH course, or two 400-level MATH "
        "courses); and Permission of CMNS-Mathematics department or permission "
        "of instructor",
        "AND(OR(COURSE(CMSC106), COURSE(CMSC131), COURSE(ENEE150), OTHER(MISC)), "
        "OR(NOF(2, COURSE(CMSC330), COURSE(CMSC351), COURSE(ENEE324), "
        "COURSE(ENEE382)), AND(OR(COURSE(CMSC330), COURSE(CMSC351), "
        "COURSE(ENEE324), COURSE(ENEE382)), WILD(MATH,400,499)), "
        "NOF(2, WILD(MATH,400,499))), OR(PERMISSION(DEPT), PERMISSION(INSTR)))",
    ),
    (
        "MATH141 and MATH140; and must have completed one 400-level MATH course "
        "(not to include MATH461, 478, and 480's)",
        "AND(COURSE(MATH140), COURSE(MATH141), WILD(MATH,400,499))",
    ),
    (
        "Must have earned a minimum grade of regular (letter) C- in all required "
        "100- and 200-level ENEE courses; and permission of ENGR-Electrical & "
        "Computer Engineering department",
        "AND(OTHER(MISC), PERMISSION(DEPT))",
    ),
    (
        "Minimum of C- or better in ENEE205, MATH241, PHYS270, and PHYS271; and "
        "permission of ENGR-Electrical & Computer Engineering department",
        "AND(COURSE(ENEE205,C-), COURSE(MATH241,C-), COURSE(PHYS270,C-), "
        "COURSE(PHYS271,C-), PERMISSION(DEPT))",
    ),
    (
        "MATH141 and MATH240 or equivalent; and one of the following: PHYS360, "
        "PHYS401, PHYS457, CMSC457, or ENEE491; or permission of instructor",
        "OR(AND(COURSE(MATH141), OR(COURSE(MATH240), OTHER(MISC)), "
        "OR(COURSE(CMSC457), COURSE(ENEE491), COURSE(PHYS360), COURSE(PHYS401), "
        "COURSE(PHYS457))), PERMISSION(INSTR))",
    ),
    (
        "PHYS171, PHYS141, or PHYS161; or must have scored 3 or higher on AP "
        "PHYS exam",
        "OR(COURSE(PHYS141), COURSE(PHYS161), COURSE(PHYS171), OTHER(EXAM))",
    ),
]


@pytest.mark.parametrize(("text", "expected"), CASES)
def test_rule_parser_cases(text, expected):
    assert parse_rules(text) == dsl.canonical(expected)


# rules_v1 is the version scored in Table 3 and its output is frozen, bug included. rules_v2 fixes
# one bug: an article in front of the grade letter was read as the grade A.
ARTICLE_CASES = [
    ("Minimum grade of a C- in MATH140", "COURSE(MATH140,A)", "COURSE(MATH140,C-)"),
    ("Minimum of a C- from (INST126 or GEOG276)", "OR(COURSE(GEOG276,A), COURSE(INST126,A))",
     "OR(COURSE(GEOG276,C-), COURSE(INST126,C-))"),
    ("Minimum grade of a B in MATH140 and MATH141", "AND(COURSE(MATH140,A), COURSE(MATH141,A))",
     "AND(COURSE(MATH140,B), COURSE(MATH141,B))"),
]  # fmt: skip


@pytest.mark.parametrize(("text", "v1", "v2"), ARTICLE_CASES)
def test_article_before_grade_v1_keeps_its_bug_and_v2_fixes_it(text, v1, v2):
    assert parse_rules(text) == dsl.canonical(v1)
    assert parse_rules(text, "rules_v1") == dsl.canonical(v1)
    assert parse_rules(text, "rules_v2") == dsl.canonical(v2)


@pytest.mark.parametrize(("text", "expected"), CASES)
def test_v2_agrees_with_v1_on_text_without_an_article_before_the_grade(text, expected):
    assert parse_rules(text, "rules_v2") == dsl.canonical(expected)


def test_v2_still_reads_a_capital_a_as_the_grade():
    assert parse_rules("Minimum grade of A in MATH140", "rules_v2") == dsl.canonical(
        "COURSE(MATH140,A)"
    )
    assert parse_rules("Minimum of A or better in MATH140", "rules_v2") == dsl.canonical(
        "COURSE(MATH140,A)"
    )


def test_unknown_version_raises_instead_of_returning_none():
    with pytest.raises(ValueError, match="rules_v3"):
        parse_rules("MATH140", "rules_v3")
    with pytest.raises(ValueError, match="rules_v3"):
        parse_rules_debug("MATH140", "rules_v3")


@pytest.mark.parametrize("version", ["rules_v1", "rules_v2"])
@pytest.mark.parametrize("split", ["dev", "test"])
def test_each_version_reproduces_its_committed_predictions(version, split):
    gold = {}
    for line in Path("data/gold/gold_v1.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        gold[row["id"]] = row["text"]
    path = Path(f"experiments/preds/regex__{version}__n0__s0__{split}.jsonl")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert rows
    for row in rows:
        assert row["model"] == version
        assert parse_rules(gold[row["id"]], version) == row["pred"], row["id"]


def test_v2_changes_only_sentences_with_an_article_before_the_grade():
    pattern = re.compile(r"(?:grade of|minimum of) an? [A-D]")
    lines = Path("data/gold/gold_v1.jsonl").read_text(encoding="utf-8").splitlines()
    changed = set()
    with_article = set()
    for line in lines:
        row = json.loads(line)
        if pattern.search(row["text"]):
            with_article.add(row["id"])
        if parse_rules(row["text"]) != parse_rules(row["text"], "rules_v2"):
            changed.add(row["id"])
    assert changed == with_article
    assert len(changed) == 4


def test_empty_and_punctuation_only_return_none():
    assert parse_rules("") is None
    assert parse_rules("???") is None


def test_debug_rules_are_ordered_and_unique():
    output, rules = parse_rules_debug(CASES[0][0])
    assert output is not None
    assert rules
    assert len(rules) == len(set(rules))


def test_non_math_eligibility_does_not_fire_r18():
    output, rules = parse_rules_debug("MATH140 confirms eligibility")
    assert output == dsl.canonical("COURSE(MATH140)")
    assert "R18" not in rules


def test_one_of_these_without_an_earlier_list_is_misc():
    output, rules = parse_rules_debug("one of these courses")
    assert output == dsl.canonical("OTHER(MISC)")
    assert "R22" in rules
    assert "R10" not in rules
    assert "R11" not in rules


def test_all_hard_cases_never_raise():
    path = Path("data/interim/hard_cases.jsonl")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 40
    for row in rows:
        parse_rules(row["text"])


def test_cli_show_filters_rows_but_not_summary(tmp_path, capsys):
    path = tmp_path / "rows.jsonl"
    texts = [
        "MATH115",
        "students may contact the department",
        "???",
    ]
    path.write_text(
        "".join(json.dumps({"text": text}) + "\n" for text in texts),
        encoding="utf-8",
    )

    assert main(["--file", str(path), "--show", "misc"]) == 0
    misc_output = capsys.readouterr().out
    assert texts[1] in misc_output
    assert texts[0] not in misc_output
    assert texts[2] not in misc_output
    assert "rows: 3" in misc_output
    assert "None outputs: 1" in misc_output

    assert main(["--file", str(path), "--show", "none"]) == 0
    none_output = capsys.readouterr().out
    assert texts[2] in none_output
    assert texts[0] not in none_output
    assert texts[1] not in none_output
    assert "rows: 3" in none_output
    assert "outputs containing OTHER(MISC): 1" in none_output
