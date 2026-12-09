import pytest

from prereq.baseline.textnorm import clean_text
from prereq.baseline.tokenize import tokenize

GRADE_PERMISSION = (
    "Minimum grade of C- in CMSC330 and CMSC351; and permission of "
    "CMNS-Computer Science department."
)
SPACED_GRADE = "1 course with a minimum grade C- from ( STAT400 , STAT410 )"
COMPLEX = (
    "( CMSC106 , CMSC131 , or ENEE150 ; or equivalent programming experience); "
    "and (2 courses from ( CMSC330 , CMSC351 , ENEE324 , or ENEE382 ); or any "
    "one of these courses and a 400-level MATH course, or two 400-level MATH "
    "courses); and Permission of CMNS-Mathematics department or permission of "
    "instructor."
)
EXAMS = (
    "Minimum grade of C- in CMSC131; or must have earned a score of 5 on the A "
    "Java AP exam; or must have earned a satisfactory score on the departmental "
    "placement exam; and minimum grade of C- in MATH140."
)
PROGRAM = (
    "Minimum grade of C- in CMSC330 and CMSC351; or must be in the "
    "(Computer Science (Doctoral), Computer Science (Master's)) program."
)
CONCURRENT = "must have completed or be concurrently enrolled in STAT401 or STAT420"
HIGHER = "MATH115 or higher"
STANDING = "junior standing"


def test_clean_text_punctuation_spacing():
    assert clean_text("( MATH240 , MATH341 ); and 1 course") == (
        "(MATH240, MATH341); and 1 course"
    )


def test_clean_text_prefix_and_period():
    assert clean_text(" \n Prerequisite:  MATH115 or higher. \t") == "MATH115 or higher"


def test_grade_courses_and_department_permission():
    tokens = tokenize(GRADE_PERMISSION)
    assert [(token.kind, token.value) for token in tokens] == [
        ("GRADE", "C-"),
        ("WORD", "in"),
        ("COURSE", "CMSC330"),
        ("AND", None),
        ("COURSE", "CMSC351"),
        ("SEMI", None),
        ("AND", None),
        ("PERMISSION", "DEPT"),
    ]


def test_hyphenated_cmns_is_not_a_department_token():
    tokens = tokenize(GRADE_PERMISSION)
    assert not any(token.kind == "DEPT" and token.value == "CMNS" for token in tokens)


def test_spaced_form_and_grade_without_of():
    tokens = tokenize(SPACED_GRADE)
    assert clean_text(SPACED_GRADE) == (
        "1 course with a minimum grade C- from (STAT400, STAT410)"
    )
    assert ("GRADE", "C-") in [(token.kind, token.value) for token in tokens]
    assert [token.value for token in tokens if token.kind == "COURSE"] == [
        "STAT400",
        "STAT410",
    ]


def test_complex_levels_and_permissions():
    tokens = tokenize(COMPLEX)
    assert [token.value for token in tokens if token.kind == "LEVEL"] == [400, 400]
    assert [token.value for token in tokens if token.kind == "PERMISSION"] == [
        "DEPT",
        "INSTR",
    ]


def test_exam_spans():
    exams = [token for token in tokenize(EXAMS) if token.kind == "EXAM"]
    assert [token.text for token in exams] == [
        "must have earned a score of 5 on the A Java AP exam",
        "must have earned a satisfactory score on the departmental placement exam",
    ]


def test_satisfactory_performance_exam_span():
    tokens = tokenize("satisfactory performance on the department's placement exam")
    assert tokens == [
        ("EXAM", None, "satisfactory performance on the department's placement exam")
    ]


def test_scored_exam_span():
    tokens = tokenize("must have scored 3 or higher on AP PHYS exam")
    assert tokens == [
        ("EXAM", None, "must have scored 3 or higher on AP PHYS exam")
    ]


def test_leading_minimum_grade_span():
    tokens = tokenize("Minimum of C- or better in ENEE205")
    assert [(token.kind, token.value, token.text) for token in tokens] == [
        ("GRADE", "C-", "Minimum of C- or better"),
        ("WORD", "in", "in"),
        ("COURSE", "ENEE205", "ENEE205"),
    ]


def test_trailing_grade_span():
    tokens = tokenize("MATH115 with a C- or better")
    assert [(token.kind, token.value, token.text) for token in tokens] == [
        ("COURSE", "MATH115", "MATH115"),
        ("GRADE", "C-", "with a C- or better"),
    ]


def test_program_span_swallows_nested_parentheses():
    tokens = tokenize(PROGRAM)
    programs = [token for token in tokens if token.kind == "PROGRAM"]
    assert len(programs) == 1
    assert programs[0].text == (
        "must be in the (Computer Science (Doctoral), Computer Science (Master's)) "
        "program"
    )
    assert not any(token.kind in {"LPAREN", "RPAREN"} for token in tokens)


def test_concurrent_enrollment_span():
    tokens = tokenize(CONCURRENT)
    assert tokens[0].kind == "CONC"
    assert tokens[0].text == "must have completed or be concurrently enrolled in"
    assert [token.value for token in tokens if token.kind == "COURSE"] == [
        "STAT401",
        "STAT420",
    ]


def test_or_higher_precedes_or():
    tokens = tokenize(HIGHER)
    assert [(token.kind, token.value) for token in tokens] == [
        ("COURSE", "MATH115"),
        ("OR_HIGHER", None),
    ]


def test_standing_value():
    assert tokenize(STANDING)[0]._asdict() == {
        "kind": "STANDING",
        "value": "JUNIOR",
        "text": "junior standing",
    }


def test_empty_input_never_raises():
    assert tokenize("") == []


def test_punctuation_only_input_never_raises():
    assert tokenize("???") == []


@pytest.mark.parametrize(
    ("text", "v1_first", "v2_first"),
    [
        (
            "Minimum grade of a C- in MATH140",
            ("GRADE", "A", "Minimum grade of a"),
            ("GRADE", "C-", "Minimum grade of a C-"),
        ),
        (
            "Minimum of a C- from (INST126 or GEOG276)",
            ("GRADE", "A", "Minimum of a"),
            ("GRADE", "C-", "Minimum of a C-"),
        ),
    ],
)
def test_article_before_grade_is_read_as_the_grade_a_in_v1_and_skipped_in_v2(
    text, v1_first, v2_first
):
    assert tuple(tokenize(text)[0]) == v1_first
    assert tuple(tokenize(text, "rules_v1")[0]) == v1_first
    assert tuple(tokenize(text, "rules_v2")[0]) == v2_first


def test_tokenize_rejects_an_unknown_version():
    with pytest.raises(ValueError, match="rules_v3"):
        tokenize("MATH140", "rules_v3")
