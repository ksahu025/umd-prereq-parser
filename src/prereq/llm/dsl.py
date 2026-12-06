"""The DSL surface the LLM code uses, in one place.

Everything in prereq.llm that parses, validates or canonicalizes a formula goes through this
module. It re-exports whichever DSL the scorer uses (prereq.eval._dsl): Keegan's
src/prereq/dsl.py once it is merged, the stand-in dsl_stub.py until then. So the predictions
are checked with exactly the parser that will score them.

GRAMMAR_PATH is the Lark grammar used for constrained decoding. When Keegan's grammar lands,
change the one line below to point at it (src/prereq/prereq.lark).
"""

from __future__ import annotations

from pathlib import Path

from prereq.eval._dsl import USING_STUB, dsl

GRAMMAR_PATH = Path(__file__).with_name("grammars") / "prereq_stub.lark"
# GRAMMAR_PATH = Path(__file__).parents[1] / "prereq.lark"   # Keegan's grammar, once merged

DSLError = getattr(dsl, "DSLError", ValueError)


def is_valid(s: str) -> bool:
    return isinstance(s, str) and dsl.is_valid(s)


def canonical(s: str) -> str:
    return dsl.canonical(s)


def parse(s: str):
    return dsl.parse(s)


def grammar_text(path: Path | str | None = None) -> str:
    return Path(path or GRAMMAR_PATH).read_text(encoding="utf-8")


# The spec shown to the model. Kept short: the model sees it on every sentence.
SPEC = """\
Translate a university course prerequisite into a formula. Output only the formula, on one line.

Formula syntax:
  COURSE(CMSC330)            completed the course (any passing grade)
  COURSE(CMSC330,C-)         completed with at least that grade
                             (grades: D-, D, D+, C-, C, C+, B-, B, B+, A-, A, A+)
  COURSE(MATH140,CONC)       completed or taking it at the same time ("concurrent", "corequisite")
  COURSE(MATH140,C-,CONC)    grade first, then CONC
  AND(a, b, ...)             all of them (two or more arguments)
  OR(a, b, ...)              any of them (two or more arguments)
  NOF(2, a, b, ...)          at least 2 different courses from the arguments ("2 courses from")
  WILD(MATH,400,499)         any MATH course numbered 400 to 499 ("any 400-level MATH course")
  PERMISSION(DEPT) or PERMISSION(INSTR)                department or instructor permission
  STANDING(FRESH|SOPH|JUNIOR|SENIOR|GRAD)               class standing, e.g. STANDING(JUNIOR)
  OTHER(PROGRAM|EXAM|MISC)   admission to a program or major, a placement exam, anything else

Course codes are four capital letters and three digits, with an optional letter suffix (BSCI330L).
"""

__all__ = [
    "DSLError", "GRAMMAR_PATH", "SPEC", "USING_STUB", "canonical", "dsl", "grammar_text",
    "is_valid", "parse",
]  # fmt: skip
