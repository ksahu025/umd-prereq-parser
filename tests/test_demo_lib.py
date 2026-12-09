import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

import demo_lib as L  # noqa: E402

from prereq.eval._dsl import dsl  # noqa: E402
from prereq.executor import evaluate  # noqa: E402


def P(s):
    return dsl.parse(s)


def T(courses=None, ip=(), flags=(), standing=None):
    return L.build_transcript(courses or {}, ip, flags, standing)


def test_english_for_every_node_type():
    cases = {
        "COURSE(CMSC351,C-)": "CMSC351 with a C- or better",
        "COURSE(CMSC351)": "CMSC351",
        "COURSE(MATH140,CONC)": "MATH140 (taking it now also counts)",
        "AND(COURSE(CMSC131), COURSE(MATH140))": "All of these",
        "OR(COURSE(CMSC131), COURSE(MATH140))": "Any one of these",
        "NOF(2, COURSE(CMSC330), COURSE(CMSC351))": "At least 2 different courses from these",
        "WILD(MATH,400,499)": "Any 400-level MATH course",
        "WILD(MATH,115,999)": "MATH115 or any higher MATH course",
        "WILD(MATH,300,349)": "Any MATH course numbered 300 to 349",
        "PERMISSION(DEPT)": "Permission of the department",
        "PERMISSION(INSTR)": "Permission of the instructor",
        "STANDING(JUNIOR)": "Junior standing",
        "OTHER(EXAM)": "An exam requirement, such as an AP or placement score",
        "OTHER(PROGRAM)": "Admission to a specific program",
        "OTHER(MISC)": "Another condition stated in the catalog",
    }
    for formula, want in cases.items():
        assert L.english(P(formula)) == want, formula


def test_all_four_statuses():
    node = P("AND(COURSE(CMSC330,C-), OR(COURSE(CMSC351), COURSE(MATH240)), "
             "OR(COURSE(CMSC131), PERMISSION(DEPT)))")
    sm = L.statuses(node, T({"CMSC330": "B", "CMSC351": "A"}))
    assert sm[()] == "missing"
    assert sm[(0,)] == "met"
    assert sm[(1,)] == "met" and sm[(1, 1)] == "not needed"
    assert sm[(2,)] == "missing" and sm[(2, 0)] == "option" and sm[(2, 1)] == "option"


def test_status_inherits_through_an_and_inside_an_or():
    node = P("OR(AND(COURSE(CHEM271), COURSE(CHEM272)), COURSE(CHEM135))")
    sm = L.statuses(node, T({"CHEM271": "B"}))
    assert sm[(0,)] == "option" and sm[(0, 0)] == "met" and sm[(0, 1)] == "option"


def test_status_matches_evaluate_on_every_subtree():
    node = P("AND(NOF(2, COURSE(CMSC330), COURSE(CMSC351), WILD(MATH,400,499)), STANDING(JUNIOR))")
    t = T({"CMSC330": "B", "MATH410": "C"}, standing="SENIOR")
    sm = L.statuses(node, t)
    for path, n in L.walk(node):
        assert (sm[path] == "met") == evaluate(n, t), path


def test_grade_too_low_and_not_taken_messages():
    node = P("AND(COURSE(CMSC330,C-), COURSE(CMSC351,C-), PERMISSION(DEPT))")
    msgs = L.blockers(node, T({"CMSC330": "B", "CMSC351": "D"}))
    assert msgs == [
        "You need a C- or better in CMSC351. You have a D.",
        "You need permission of the department. Tick it under Other conditions if you have it.",
    ]
    assert L.blockers(node, T({"CMSC330": "B"}, flags={"PERMISSION:DEPT"})) == [
        "You need CMSC351 with a C- or better. It isn't on your list yet."]
    assert L.blockers(node, T({"CMSC330": "B", "CMSC351": "A"}, flags={"PERMISSION:DEPT"})) == []


def test_in_progress_or_and_nof_messages():
    assert L.blockers(P("COURSE(CMSC351)"), T(ip={"CMSC351"})) == [
        "CMSC351 has to be completed, not in progress."]
    assert L.blockers(P("COURSE(CMSC351,CONC)"), T(ip={"CMSC351"})) == []
    oor = P("OR(COURSE(CMSC131,C-), OTHER(EXAM), OTHER(EXAM))")
    assert L.blockers(oor, T()) == [
        "You need any one of: CMSC131 with a C- or better or an exam requirement "
        "(AP or placement)."]
    nof = P("NOF(2, COURSE(CMSC330), COURSE(CMSC351), COURSE(ENEE324))")
    assert L.blockers(nof, T({"CMSC330": "B"})) == [
        "You need 2 courses from this list. You have 1 (CMSC330)."]


def test_blocking_paths_follow_explain_into_nested_ands():
    node = P("AND(COURSE(MATH140), AND(COURSE(CMSC131), COURSE(CMSC132)))")
    assert L.blocking_paths(node, T({"CMSC131": "A"})) == [(0,), (1, 1)]
    assert L.blocking_paths(P("OR(COURSE(MATH140), COURSE(MATH141))"), T()) == [()]


def test_standing_is_cumulative():
    node = P("STANDING(JUNIOR)")
    assert evaluate(node, T(standing="SENIOR"))
    assert not evaluate(node, T(standing="SOPH"))
    assert L.state_from_transcript(T(standing="SENIOR"))["standing"] == "SENIOR"


def test_highlight_colours_codes_and_escapes_text():
    node = P("AND(COURSE(CMSC330), COURSE(CMSC351))")
    cs = L.code_status(node, L.statuses(node, T({"CMSC330": "A"})))
    html = L.highlight("CMSC330 & CMSC351 <b>, or MATH140", cs)
    assert "pp-s-met" in html and "pp-s-missing" in html and "pp-s-plain" in html
    assert "&amp;" in html and "&lt;b&gt;" in html and "<b>" not in html


def test_best_status_wins_for_a_repeated_code():
    node = P("OR(COURSE(CMSC330,A), COURSE(CMSC330,C))")
    cs = L.code_status(node, L.statuses(node, T({"CMSC330": "B"})))
    assert cs == {"CMSC330": "met"}


def test_parse_never_raises():
    node, err = L.parse("COURSE(CMSC131")
    assert node is None and err
    assert L.parse("")[1]


def test_tree_html_counts_and_escapes():
    node = P("AND(COURSE(CMSC330), NOF(2, COURSE(CMSC351), WILD(MATH,400,499)))")
    t = T({"CMSC330": "A", "MATH410": "B"})
    html = L.tree_html(node, L.statuses(node, t), t)
    assert "1 of 2 met" in html and "All of these" in html and "Any 400-level MATH course" in html


def test_preds_come_from_the_final_run(tmp_path):
    d = tmp_path / "experiments/preds"
    d.mkdir(parents=True)
    for name, pred in [("n50__s0", "A"), ("n259__s1", "B"), ("n259__s0", "C"), ("n100__s0", "D")]:
        (d / f"lora_cd__m__{name}__test.jsonl").write_text(f'{{"id": "S1", "pred": "{pred}"}}\n')
    assert L.preds_by_id(tmp_path, "lora_cd", "m") == {"S1": "C"}
