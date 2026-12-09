"""Tests for src/prereq/dsl.py and src/prereq/prereq.lark."""

import json
import random
from pathlib import Path

import pytest
from lark import Lark
from lark.exceptions import LarkError

from prereq import dsl
from prereq.eval import dsl_stub

ROOT = Path(__file__).parents[1]
GRAMMAR = Lark(dsl.GRAMMAR_PATH.read_text(encoding="utf-8"), start="start", parser="lalr")


def grammar_ok(s):
    try:
        GRAMMAR.parse(s)
    except LarkError:
        return False
    return True


def model_outputs_marked_invalid():
    """Predictions the pipeline itself recorded as invalid (``"valid": false``).

    These are raw model outputs kept as generated. A few pass the lenient stub but not the
    real DSL (for example WILD(MATH,999,9999), a four-digit level), so they are scored as
    invalid and must stay invalid under the real DSL.
    """
    out = set()
    for f in ROOT.glob("experiments/preds/*.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row.get("valid") is False and isinstance(row.get("pred"), str):
                out.add(row["pred"])
    return out


def formulas_in_repo():
    """Every gold label, prediction and fixture formula currently in the repo."""
    out = []
    files = [
        *ROOT.glob("data/gold/labels_*.jsonl"),
        *ROOT.glob("data/gold/gold_v*.jsonl"),
        *ROOT.glob("experiments/preds/*.jsonl"),
        *ROOT.glob("tests/fixtures/mini_*.jsonl"),
    ]
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            for key in ("gold", "pred"):
                if isinstance(row.get(key), str):
                    out.append(row[key])
    return out


EXAMPLES = [
    "COURSE(CMSC330)",
    "COURSE(CMSC330,C-)",
    "COURSE(MATH140,CONC)",
    "COURSE(MATH140,C-,CONC)",
    "COURSE(INST398F,B)",
    "AND(COURSE(CMSC330,C-), COURSE(CMSC351,C-))",
    "OR(COURSE(CMSC330), PERMISSION(DEPT))",
    "NOF(2, WILD(MATH,400,499))",
    "NOF(1, COURSE(CMSC412), COURSE(CMSC417), COURSE(CMSC420))",
    "OR(AND(COURSE(CMSC330), COURSE(CMSC351)), NOF(2, WILD(MATH,400,499)))",
    "AND(PERMISSION(INSTR), STANDING(JUNIOR), OTHER(PROGRAM))",
    "WILD(MATH,115,999)",
]

BAD = [
    "",
    "COURSE()",
    "COURSE(cmsc330)",
    "COURSE(CMSC33)",
    "COURSE(INST398FG)",
    "COURSE(CMSC330,F)",
    "COURSE(CMSC330,CONC,C-)",
    "COURSE(CMSC330,C-,C)",
    "AND(COURSE(CMSC330))",
    "OR(COURSE(CMSC330))",
    "NOF(0, COURSE(CMSC330))",
    "NOF(COURSE(CMSC330))",
    "WILD(MATH,40,499)",
    "WILD(MATH4,400,499)",
    "PERMISSION(ADVISOR)",
    "STANDING(JUNIORS)",
    "OTHER(NONE)",
    "XOR(COURSE(A), COURSE(B))",
    "COURSE(CMSC330) COURSE(CMSC351)",
    "AND(COURSE(CMSC330), COURSE(CMSC351)",
]


@pytest.mark.parametrize("s", EXAMPLES)
def test_examples_round_trip(s):
    node = dsl.parse(s)
    assert dsl.to_dsl(node) == s
    assert dsl.is_valid(s)
    assert grammar_ok(s)


@pytest.mark.parametrize("s", BAD)
def test_bad_formulas_rejected_by_parser_and_grammar(s):
    assert not dsl.is_valid(s)
    with pytest.raises(dsl.DSLError):
        dsl.parse(s)
    assert not grammar_ok(s)


def test_reversed_wild_range_is_a_parser_check():
    # A grammar cannot compare two numbers, so only dsl.parse rejects this one.
    assert not dsl.is_valid("WILD(MATH,499,400)")
    assert grammar_ok("WILD(MATH,499,400)")


def test_parse_shapes():
    node = dsl.parse("NOF(2, COURSE(MATH140,C-,CONC), WILD(MATH,400,499))")
    assert node == {
        "op": "NOF",
        "n": 2,
        "args": [
            {"op": "COURSE", "code": "MATH140", "min_grade": "C-", "concurrent": True},
            {"op": "WILD", "dept": "MATH", "min_level": 400, "max_level": 499},
        ],
    }
    assert dsl.parse("STANDING(SENIOR)") == {"op": "STANDING", "label": "SENIOR"}


def test_whitespace_is_free_for_the_parser_but_not_the_grammar():
    loose = " AND( COURSE( CMSC330 , C- ),COURSE(CMSC351) ) "
    assert dsl.canonical(loose) == "AND(COURSE(CMSC330,C-), COURSE(CMSC351))"
    assert not grammar_ok(loose)


def test_canonical_ignores_order_nesting_and_repeats():
    a = "OR(COURSE(CMSC351), COURSE(CMSC330))"
    b = "OR(COURSE(CMSC330), OR(COURSE(CMSC351), COURSE(CMSC330)))"
    assert dsl.canonical(a) == dsl.canonical(b) == "OR(COURSE(CMSC330), COURSE(CMSC351))"
    assert dsl.canonical("AND(COURSE(CMSC330), COURSE(CMSC330))") == "COURSE(CMSC330)"


def test_canonical_keeps_and_or_apart_and_keeps_nof():
    assert dsl.canonical("AND(COURSE(CMSC330), COURSE(CMSC351))") != dsl.canonical(
        "OR(COURSE(CMSC330), COURSE(CMSC351))"
    )
    assert dsl.canonical("NOF(1, COURSE(CMSC330))") == "NOF(1, COURSE(CMSC330))"
    # NOF inside NOF is not flattened: the inner group's n matters.
    s = "NOF(2, NOF(1, COURSE(MATH401), COURSE(MATH403)), COURSE(MATH410))"
    assert dsl.canonical(s).count("NOF(") == 2


def test_atoms_match_executor_format():
    node = dsl.parse(
        "AND(COURSE(CMSC330,C-), COURSE(CMSC351), COURSE(MATH140,C-,CONC), "
        "WILD(MATH,400,499), PERMISSION(DEPT), STANDING(JUNIOR), OTHER(MISC))"
    )
    assert dsl.atoms(node) == {
        "COURSE:CMSC330@C-",
        "COURSE:CMSC351@any",
        "COURSE:MATH140@C-+CONC",
        "WILD:MATH:400-499",
        "PERMISSION:DEPT",
        "STANDING:JUNIOR",
        "OTHER:MISC",
    }


def test_course_codes_and_walk():
    node = dsl.parse("OR(AND(COURSE(CMSC330), COURSE(CMSC351)), NOF(2, WILD(MATH,400,499)))")
    assert dsl.course_codes(node) == {"CMSC330", "CMSC351"}
    assert [n["op"] for n in dsl.walk(node)] == ["OR", "AND", "COURSE", "COURSE", "NOF", "WILD"]


def test_every_formula_in_the_repo_parses_and_prints_in_grammar_form():
    formulas = formulas_in_repo()
    assert formulas, "no labels or predictions found"
    marked_invalid = model_outputs_marked_invalid()
    for s in formulas:
        if not dsl_stub.is_valid(s) or s in marked_invalid:
            assert not dsl.is_valid(s), s  # fixtures keep some invalid predictions on purpose
            continue
        assert dsl.is_valid(s), s
        assert grammar_ok(dsl.to_dsl(dsl.parse(s))), s
        assert grammar_ok(dsl.canonical(s)), s


def test_same_answers_as_the_stub_on_repo_formulas():
    """Everything scored so far was scored with the stub, so nothing may change underneath it."""
    marked_invalid = model_outputs_marked_invalid()
    for s in formulas_in_repo():
        if not dsl_stub.is_valid(s) or s in marked_invalid:
            continue
        assert dsl.parse(s) == dsl_stub.parse(s), s
        assert dsl.canonical(s) == dsl_stub.canonical(s), s
        assert dsl.atoms(dsl.parse(s)) == dsl_stub.atoms(dsl_stub.parse(s)), s


def _random_node(rng, depth=0):
    kind = rng.choice(["COURSE", "COURSE", "WILD", "LABEL"] + ["GROUP"] * (depth < 3) * 2)
    if kind == "COURSE":
        code = f"{rng.choice(['CMSC', 'MATH', 'BSCI'])}{rng.randint(100, 499)}"
        code += rng.choice(["", "", "L"])
        return {
            "op": "COURSE",
            "code": code,
            "min_grade": rng.choice([None, "C-", "B"]),
            "concurrent": rng.random() < 0.2,
        }
    if kind == "WILD":
        lo = rng.choice([100, 200, 300, 400])
        return {"op": "WILD", "dept": "MATH", "min_level": lo, "max_level": lo + 99}
    if kind == "LABEL":
        op = rng.choice(sorted(dsl.LABELS))
        return {"op": op, "label": rng.choice(sorted(dsl.LABELS[op]))}
    op = rng.choice(dsl.GROUP_OPS)
    args = [_random_node(rng, depth + 1) for _ in range(rng.randint(2, 4))]
    if op == "NOF":
        return {"op": "NOF", "n": rng.randint(1, 3), "args": args}
    return {"op": op, "args": args}


def test_grammar_and_parser_agree_on_random_formulas():
    rng = random.Random(0)
    for _ in range(500):
        s = dsl.to_dsl(_random_node(rng))
        assert dsl.is_valid(s), s
        assert grammar_ok(s), s
        assert dsl.to_dsl(dsl.parse(s)) == s
        assert grammar_ok(dsl.canonical(s)), s


def test_grammar_lets_llguidance_write_c_grades():
    """llguidance lexes more strictly than Lark: a combined ",CONC" token once blocked C grades."""
    llg = pytest.importorskip("llguidance")
    tokenizers = pytest.importorskip("tokenizers")
    tok = tokenizers.Tokenizer(tokenizers.models.BPE(unk_token=None))
    tok.pre_tokenizer = tokenizers.pre_tokenizers.ByteLevel(add_prefix_space=False)
    tok.decoder = tokenizers.decoders.ByteLevel()
    letters = tokenizers.pre_tokenizers.ByteLevel.alphabet()
    trainer = tokenizers.trainers.BpeTrainer(
        vocab_size=len(letters) + 1, special_tokens=["<eos>"], initial_alphabet=letters
    )
    tok.train_from_iterator([], trainer)  # one token per byte, so only the grammar decides
    ll_tok = llg.LLTokenizer(tok.to_str())
    grammar = llg.LLMatcher.grammar_from_lark(dsl.GRAMMAR_PATH.read_text(encoding="utf-8"))
    for s in (
        "COURSE(CMSC330,C-)",
        "COURSE(CMSC330,C)",
        "COURSE(CMSC330,C+,CONC)",
        "COURSE(MATH140,CONC)",
        "COURSE(CMSC330,B+)",
        "AND(COURSE(CMSC330,C-), WILD(MATH,400,499))",
    ):
        ids = tok.encode(s).ids
        matcher = llg.LLMatcher(ll_tok, grammar)
        assert matcher.validate_tokens(ids) == len(ids), s
        for i in ids:
            matcher.consume_token(i)
        assert matcher.is_accepting(), s
