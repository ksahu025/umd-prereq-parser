# Formula schema (v1)

Every prerequisite sentence is labelled with one formula in a small prefix language. A formula
says which transcripts satisfy the prerequisite, so it can be run against a student's record
(`src/prereq/executor.py`) and two formulas can be checked for equivalence
(`src/prereq/eval/equiv.py`). The parser is `src/prereq/dsl.py`; the grammar used for
constrained decoding is `src/prereq/prereq.lark`. Both accept exactly the syntax below, and
`SCHEMA_VERSION = 1` in `src/prereq/__init__.py` marks it frozen.

## Nodes (Table 2)

Every example is a real sentence from `data/gold/gold_v1.jsonl`.

| Node | Meaning | Example sentence | Formula |
| --- | --- | --- | --- |
| `COURSE(code)` | Completed the course with any passing grade (D- or better). | S0109: "Must have completed INST301" | `COURSE(INST301)` |
| `COURSE(code,grade)` | Completed with at least this grade. | S0085: "Minimum grade of C- in ENMA487" | `COURSE(ENMA487,C-)` |
| `COURSE(code,CONC)` | Completed, or enrolled in it the same term. Written `COURSE(code,grade,CONC)` with a grade. | S0216: "Must have completed or be concurrently enrolled in ENMA461" | `COURSE(ENMA461,CONC)` |
| `AND(a, b, ...)` | All of the parts (two or more). | S0034: "Minimum grade of C- in MATH243; and must have completed or be concurrently enrolled in ENCE303" | `AND(COURSE(MATH243,C-), COURSE(ENCE303,CONC))` |
| `OR(a, b, ...)` | Any one of the parts (two or more). | S0202: "MATH240, MATH341 or MATH461" | `OR(COURSE(MATH240), COURSE(MATH341), COURSE(MATH461))` |
| `NOF(n, a, ...)` | At least n distinct courses from the union of the parts. | S0393: "Must have completed at least 2 upper-level GEOL courses" | `NOF(2, WILD(GEOL,300,499))` |
| `WILD(dept,lo,hi)` | Any completed course in that department numbered lo to hi. | S0118: "MATH120 or higher" | `WILD(MATH,120,999)` |
| `PERMISSION(DEPT)` | Permission of a department, school, college or program. | S0019: "Permission of CMNS-Atmospheric & Oceanic Science department" | `PERMISSION(DEPT)` |
| `PERMISSION(INSTR)` | Permission of the instructor. | S0136: "ENME392; or permission of instructor" | `OR(COURSE(ENME392), PERMISSION(INSTR))` |
| `STANDING(level)` | Class standing: `FRESH`, `SOPH`, `JUNIOR`, `SENIOR` or `GRAD`. | S0470: "... and permission will be granted only to current freshmen" | `AND(COURSE(MATH340,C-), PERMISSION(DEPT), STANDING(FRESH))` |
| `OTHER(PROGRAM)` | Admission to a program, major, degree or honors program. | S0219: "Must be accepted into Aerospace Honors Program" | `OTHER(PROGRAM)` |
| `OTHER(EXAM)` | Placement test, AP score or math eligibility. | S0131: "Math placement of STAT100 or higher" | `OTHER(EXAM)` |
| `OTHER(MISC)` | Any other condition: "or equivalent", credit counts, unnamed courses, gen-ed requirements, approved proposals. | S0091: "PSYC100; and permission of BSOS-Psychology department; and 9 credits in PSYC courses" | `AND(COURSE(PSYC100), PERMISSION(DEPT), OTHER(MISC))` |

Nesting combines these freely, for example S0160: "PHYS371 and PHYS373; or permission of
instructor" is `OR(AND(COURSE(PHYS371), COURSE(PHYS373)), PERMISSION(INSTR))`.

## Syntax details

- Course codes are four capital letters, three digits and at most one suffix letter (`INST398F`).
  A spaced code in the catalog ("PHYS 274") is written without the space.
- Grades run `D-, D, D+, C-, C, C+, B-, B, B+, A-, A, A+`. In `COURSE` the grade comes before
  `CONC`.
- `WILD` levels are three-digit numbers with `lo <= hi`. "Or higher" uses `hi = 999`.
- `dsl.to_dsl` prints one fixed spacing: `", "` between nodes and no spaces inside `COURSE` and
  `WILD`. The parser accepts any whitespace; the grammar accepts only the printed form.
- `dsl.canonical` flattens nested `AND`/`OR` of the same kind, drops repeated parts and sorts
  them, so equal canonical strings mean the same rule. `NOF` is never flattened.

## How formulas are evaluated

From `src/prereq/executor.py`:

- A course counts as completed when its grade is a letter from D- to A+ (F, W and P do not).
- `CONC` also accepts a course the student is enrolled in now. `WILD` matches completed courses
  only.
- `NOF` counts distinct courses across its `COURSE` and `WILD` parts; any other part counts once
  if it holds.
- `PERMISSION`, `STANDING` and `OTHER` cannot be read from a transcript. The executor treats
  them as flags the student either has or not, and the equivalence check leaves them free, so
  two formulas must agree for every value they could take.

## Labelling conventions

- **Grades.** "Minimum grade of C- in A and B" puts the grade on both courses. "Completed or
  concurrently enrolled in A and B" puts `CONC` on both.
- **Grouping.** Clauses separated by semicolons or full stops are read left to right:
  `A; or B; and C` is `AND(OR(A, B), C)`, and a final ". Or permission ..." is ORed with
  everything before it. Parentheses in the sentence are kept as groups. "Either A or B and C"
  pairs A and B; "A or both B and C" pairs B and C.
- **"1 course from (A, B)"** is `OR`; "2 courses from (...)" is `NOF(2, ...)`.
- **Levels.** "MATH115 (or higher)" is `WILD(MATH,115,999)`; "upper-level GEOL" is
  `WILD(GEOL,300,499)`; "400-level MATH" is `WILD(MATH,400,499)`.
- **Several permissions.** Any department, school, college or program is `PERMISSION(DEPT)`;
  two departments that can each grant it are still one `PERMISSION(DEPT)`.
- **Definitions are not requirements.** "Math eligibility is based on the Math Placement Test"
  explains `OTHER(EXAM)`; it adds nothing. A resume submitted with an instructor permission
  request is part of `PERMISSION(INSTR)`.
- **Ambiguity.** When a sentence has two fair readings, the label takes the reading the rules
  above give and the row is flagged `ambiguous: true`.

## Out of scope

Only the text after `Prerequisite:` is labelled. Corequisite, Restriction, Cross-listed and
credit-only lines are separate catalog fields and are not part of a formula (Section 4).
