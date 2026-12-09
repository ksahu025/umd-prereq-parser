"""Rule-based prerequisite parser.

R1: Split top-level semicolon clauses and fold their leading connectors left to right.
R2: Turn sentence-boundary periods before capital letters into semicolons.
R3: Resolve bare commas from the next explicit connective, defaulting to AND.
R4: When AND and OR mix, group AND runs before joining them with OR.
R5: Parse ``either X or Y`` as an OR operand.
R6: Recursively parse parenthesized groups with the full sentence procedure.
R7: Apply a leading grade requirement to later courses in the clause.
R8: Apply a trailing ``with a grade or better`` requirement to ungraded courses.
R9: Apply concurrent-enrollment context to later courses in the clause.
R10: Parse numbered course lists and grade-from lists.
R11: Parse unparenthesized count-list items from the rest of the clause.
R12: Parse department-level wildcard requirements.
R13: Parse a course followed by ``or higher`` as a wildcard.
R14: Parse department or instructor permission requirements.
R15: Parse class-standing requirements.
R16: Parse program-membership requirements.
R17: Parse exam-score requirements.
R18: Treat a ``math eligibility`` clause as an exam-like requirement.
R19: Preserve skipped word-only stretches as OTHER(MISC).
R20: Preserve broad ``all ... courses`` through the clause end as OTHER(MISC).
R21: Replace advisory student clauses with permissions or OTHER(MISC).
R22: Resolve ``n of these courses`` from the most recent R10 list.
R23: Skip parenthesized exclusion groups beginning with not, excluding, or except.
R24: Bind ``or equivalent`` to the single operand immediately on its left.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from prereq.baseline.tokenize import Token, check_version, tokenize
from prereq.eval._dsl import dsl

Node = dict[str, Any]
_COUNT_WORDS = {"course", "courses", "with", "of", "the", "following", "a"}
_CONNECTIVES = {"AND", "OR", "COMMA"}


class _Rules:
    def __init__(self) -> None:
        self.ids: list[str] = []
        self._seen: set[str] = set()
        self.last_count_items: list[Node] | None = None

    def fire(self, rule_id: str) -> None:
        if rule_id not in self._seen:
            self._seen.add(rule_id)
            self.ids.append(rule_id)


@dataclass
class _Context:
    grade: str | None = None
    concurrent: bool = False
    trailing_grade: str | None = None


def _course(code: str, grade: str | None, concurrent: bool) -> Node:
    return {
        "op": "COURSE",
        "code": code,
        "min_grade": grade,
        "concurrent": concurrent,
    }


def _combine(op: str, args: list[Node | None]) -> Node | None:
    kept: list[Node] = []
    for arg in args:
        if arg is None:
            continue
        if arg.get("op") == op:
            kept.extend(arg["args"])
        else:
            kept.append(arg)
    if not kept:
        return None
    if len(kept) == 1:
        return kept[0]
    return {"op": op, "args": kept}


def _other(label: str) -> Node:
    return {"op": "OTHER", "label": label}


def _matching_rparen(tokens: list[Token], start: int) -> int | None:
    depth = 0
    for index in range(start, len(tokens)):
        if tokens[index].kind == "LPAREN":
            depth += 1
        elif tokens[index].kind == "RPAREN":
            depth -= 1
            if depth == 0:
                return index
    return None


def _flatten_atoms(node: Node | None) -> list[Node]:
    if node is None:
        return []
    if node["op"] in {"AND", "OR"}:
        atoms: list[Node] = []
        for arg in node["args"]:
            atoms.extend(_flatten_atoms(arg))
        return atoms
    return [node]


def _apply_course_context(
    node: Node | None,
    *,
    grade: str | None = None,
    concurrent: bool = False,
) -> int:
    if node is None:
        return 0
    if node["op"] == "COURSE":
        changed = 0
        if grade is not None and node.get("min_grade") is None:
            node["min_grade"] = grade
            changed += 1
        if concurrent and not node.get("concurrent"):
            node["concurrent"] = True
            changed += 1
        return changed
    if node["op"] in {"AND", "OR", "NOF"}:
        return sum(
            _apply_course_context(arg, grade=grade, concurrent=concurrent)
            for arg in node["args"]
        )
    return 0


def _split_clauses(tokens: list[Token]) -> list[list[Token]]:
    clauses: list[list[Token]] = []
    start = 0
    depth = 0
    for index, token in enumerate(tokens):
        if token.kind == "LPAREN":
            depth += 1
        elif token.kind == "RPAREN":
            depth = max(0, depth - 1)
        elif token.kind == "SEMI" and depth == 0:
            clauses.append(tokens[start:index])
            start = index + 1
    clauses.append(tokens[start:])
    return clauses


def _is_advisory(tokens: list[Token]) -> bool:
    words = {
        str(token.value)
        for token in tokens
        if token.kind == "WORD" and token.value is not None
    }
    return "students" in words and bool(
        words.intersection({"may", "should", "contact", "request"})
    )


def _has_math_eligibility(tokens: list[Token]) -> bool:
    return any(
        token.kind == "WORD"
        and token.value == "math"
        and index + 1 < len(tokens)
        and tokens[index + 1].kind == "WORD"
        and tokens[index + 1].value == "eligibility"
        for index, token in enumerate(tokens)
    )


def _resolve_expression(
    operands: list[Node], connectors: list[str], rules: _Rules
) -> Node | None:
    if not operands:
        return None

    working_operands = operands[:]
    resolved = connectors[:]
    index = 1
    while index < len(working_operands):
        right = working_operands[index]
        is_equivalent = bool(right.pop("_r19_equivalent", False))
        if is_equivalent and resolved[index - 1] == "OR":
            combined = _combine("OR", [working_operands[index - 1], right])
            if combined is not None:
                working_operands[index - 1 : index + 1] = [combined]
                resolved.pop(index - 1)
                rules.fire("R24")
                continue
        index += 1
    for operand in working_operands:
        operand.pop("_r19_equivalent", None)

    if len(working_operands) == 1:
        return working_operands[0]

    if "COMMA" in resolved:
        for index, connector in enumerate(resolved):
            if connector != "COMMA":
                continue
            resolved[index] = next(
                (later for later in resolved[index + 1 :] if later in {"AND", "OR"}),
                "AND",
            )
        rules.fire("R3")

    if "AND" in resolved and "OR" in resolved:
        groups: list[Node] = []
        current = [working_operands[0]]
        for connector, operand in zip(resolved, working_operands[1:], strict=False):
            if connector == "AND":
                current.append(operand)
            else:
                grouped = _combine("AND", current)
                if grouped is not None:
                    groups.append(grouped)
                current = [operand]
        grouped = _combine("AND", current)
        if grouped is not None:
            groups.append(grouped)
        rules.fire("R4")
        return _combine("OR", groups)

    return _combine(resolved[0] if resolved else "AND", working_operands)


def _parse_count_list(
    tokens: list[Token],
    position: int,
    context: _Context,
    rules: _Rules,
) -> tuple[Node | None, int, bool]:
    token = tokens[position]
    list_grade: str | None = None
    count: int
    cursor: int
    header_words: list[str] = []

    if (
        token.kind == "GRADE"
        and not token.text.lower().startswith("with")
        and position + 1 < len(tokens)
        and tokens[position + 1].kind == "FROM"
    ):
        count = 1
        list_grade = str(token.value)
        cursor = position + 2
    elif token.kind == "NUM":
        count = int(token.value)
        cursor = position + 1
        while (
            cursor < len(tokens)
            and tokens[cursor].kind == "WORD"
            and tokens[cursor].value in _COUNT_WORDS
        ):
            header_words.append(str(tokens[cursor].value))
            cursor += 1
        if cursor < len(tokens) and tokens[cursor].kind == "GRADE":
            list_grade = str(tokens[cursor].value)
            cursor += 1
        saw_from = cursor < len(tokens) and tokens[cursor].kind == "FROM"
        if saw_from:
            cursor += 1
        parenthesized = cursor < len(tokens) and tokens[cursor].kind == "LPAREN"
        if (
            list_grade is None
            and not saw_from
            and not parenthesized
            and "following" not in header_words
        ):
            return None, position, False
    else:
        return None, position, False

    grade = list_grade or context.grade
    parenthesized = cursor < len(tokens) and tokens[cursor].kind == "LPAREN"
    if parenthesized:
        closing = _matching_rparen(tokens, cursor)
        if closing is None:
            return None, position, False
        inner = _parse_sentence_tokens(
            tokens[cursor + 1 : closing],
            rules,
            base_grade=grade,
            base_concurrent=context.concurrent,
        )
        end = closing + 1
    else:
        inner = _parse_clause(
            tokens[cursor:],
            rules,
            base_grade=grade,
            base_concurrent=context.concurrent,
        )
        end = len(tokens)

    items = _flatten_atoms(inner)
    for item in items:
        _apply_course_context(
            item,
            grade=grade,
            concurrent=context.concurrent,
        )
    if not items:
        return None, end, True

    rules.last_count_items = deepcopy(items)
    if count == 1:
        node = _combine("OR", items)
    else:
        node = {"op": "NOF", "n": count, "args": items}
    rules.fire("R10")
    if not parenthesized:
        rules.fire("R11")
    return node, end, True


def _parse_wildcard(
    tokens: list[Token], position: int, rules: _Rules
) -> tuple[Node | None, int, bool]:
    cursor = position
    count = 1
    if tokens[cursor].kind == "NUM":
        count = int(tokens[cursor].value)
        cursor += 1
    elif tokens[cursor].kind == "WORD" and tokens[cursor].value in {"a", "any"}:
        cursor += 1

    if cursor + 2 >= len(tokens):
        return None, position, False
    level, department, courses = tokens[cursor : cursor + 3]
    if not (
        level.kind == "LEVEL"
        and department.kind == "DEPT"
        and courses.kind == "WORD"
        and courses.value in {"course", "courses"}
    ):
        return None, position, False

    wildcard: Node = {
        "op": "WILD",
        "dept": department.value,
        "min_level": int(level.value),
        "max_level": int(level.value) + 99,
    }
    rules.fire("R12")
    if count > 1:
        return {"op": "NOF", "n": count, "args": [wildcard]}, cursor + 3, True
    return wildcard, cursor + 3, True


def _parse_next_operand(
    tokens: list[Token],
    position: int,
    context: _Context,
    rules: _Rules,
) -> tuple[Node | None, int]:
    cursor = position
    while cursor < len(tokens) and tokens[cursor].kind == "WORD":
        node, end, matched = _parse_operand(tokens, cursor, context, rules)
        if node is not None:
            return node, end
        if matched:
            cursor = end
        else:
            break
    if cursor < len(tokens):
        node, end, _ = _parse_operand(tokens, cursor, context, rules)
        return node, end
    return None, cursor


def _parse_operand(
    tokens: list[Token],
    position: int,
    context: _Context,
    rules: _Rules,
) -> tuple[Node | None, int, bool]:
    token = tokens[position]

    if token.kind == "LPAREN":
        closing = _matching_rparen(tokens, position)
        if closing is None:
            return None, position + 1, True
        first_word = next(
            (
                inner.value
                for inner in tokens[position + 1 : closing]
                if inner.kind == "WORD"
            ),
            None,
        )
        if first_word in {"not", "excluding", "except"}:
            rules.fire("R23")
            return None, closing + 1, True
        node = _parse_sentence_tokens(
            tokens[position + 1 : closing],
            rules,
            base_grade=context.grade,
            base_concurrent=context.concurrent,
        )
        if node is not None:
            rules.fire("R6")
        return node, closing + 1, True

    if token.kind == "WORD" and token.value == "either":
        left, after_left = _parse_next_operand(tokens, position + 1, context, rules)
        if (
            left is not None
            and after_left < len(tokens)
            and tokens[after_left].kind == "OR"
        ):
            right, after_right = _parse_next_operand(
                tokens, after_left + 1, context, rules
            )
            if right is not None:
                rules.fire("R5")
                return _combine("OR", [left, right]), after_right, True

    if token.kind == "WORD" and token.value == "all":
        lookahead = tokens[position + 1 : position + 5]
        if any(
            item.kind == "LEVEL"
            or (item.kind == "WORD" and item.value == "courses")
            for item in lookahead
        ):
            rules.fire("R20")
            return _other("MISC"), len(tokens), True

    if (
        token.kind == "NUM"
        and position + 3 < len(tokens)
        and tokens[position + 1].kind == "WORD"
        and tokens[position + 1].value == "of"
        and tokens[position + 2].kind == "WORD"
        and tokens[position + 2].value == "these"
        and tokens[position + 3].kind == "WORD"
        and tokens[position + 3].value in {"course", "courses"}
    ):
        count = int(token.value)
        items = deepcopy(rules.last_count_items)
        rules.fire("R22")
        if not items:
            return _other("MISC"), position + 4, True
        if count == 1:
            return _combine("OR", items), position + 4, True
        return {"op": "NOF", "n": count, "args": items}, position + 4, True

    count_node, count_end, count_matched = _parse_count_list(
        tokens, position, context, rules
    )
    if count_matched:
        return count_node, count_end, True

    wildcard, wildcard_end, wildcard_matched = _parse_wildcard(
        tokens, position, rules
    )
    if wildcard_matched:
        return wildcard, wildcard_end, True

    if (
        token.kind == "COURSE"
        and position + 1 < len(tokens)
        and tokens[position + 1].kind == "OR_HIGHER"
    ):
        code = str(token.value)
        rules.fire("R13")
        return (
            {
                "op": "WILD",
                "dept": code[:4],
                "min_level": int(code[4:7]),
                "max_level": 999,
            },
            position + 2,
            True,
        )

    if token.kind == "GRADE":
        if token.text.lower().startswith("with"):
            context.trailing_grade = str(token.value)
        else:
            context.grade = str(token.value)
            rules.fire("R7")
        return None, position + 1, True

    if token.kind == "CONC":
        context.concurrent = True
        rules.fire("R9")
        return None, position + 1, True

    if token.kind == "COURSE":
        return (
            _course(str(token.value), context.grade, context.concurrent),
            position + 1,
            True,
        )

    simple = {
        "PERMISSION": ("PERMISSION", "R14"),
        "STANDING": ("STANDING", "R15"),
    }
    if token.kind in simple:
        op, rule_id = simple[token.kind]
        rules.fire(rule_id)
        return {"op": op, "label": token.value}, position + 1, True
    if token.kind == "PROGRAM":
        rules.fire("R16")
        return _other("PROGRAM"), position + 1, True
    if token.kind == "EXAM":
        rules.fire("R17")
        return _other("EXAM"), position + 1, True

    return None, position, False


def _parse_clause(
    tokens: list[Token],
    rules: _Rules,
    *,
    base_grade: str | None = None,
    base_concurrent: bool = False,
) -> Node | None:
    if _is_advisory(tokens):
        permissions = [
            {"op": "PERMISSION", "label": token.value}
            for token in tokens
            if token.kind == "PERMISSION"
        ]
        rules.fire("R21")
        if permissions:
            rules.fire("R14")
            return _combine("OR", permissions)
        return _other("MISC")

    if _has_math_eligibility(tokens):
        rules.fire("R18")
        return _other("EXAM")

    context = _Context(grade=base_grade, concurrent=base_concurrent)
    operands: list[Node] = []
    connectors: list[str] = []
    pending_connector: str | None = None
    stretch_has_operand = False
    stretch_has_word = False
    stretch_first_word: str | None = None

    def append_operand(node: Node) -> None:
        nonlocal pending_connector, stretch_has_operand
        if operands:
            connectors.append(pending_connector or "AND")
        operands.append(node)
        pending_connector = None
        stretch_has_operand = True

    def append_misc_stretch() -> None:
        node = _other("MISC")
        if stretch_first_word == "equivalent":
            node["_r19_equivalent"] = True
        append_operand(node)
        rules.fire("R19")

    position = 0
    while position < len(tokens):
        token = tokens[position]
        if token.kind in _CONNECTIVES:
            if not stretch_has_operand and stretch_has_word:
                append_misc_stretch()
            connector = token.kind
            if (
                connector == "COMMA"
                and position + 1 < len(tokens)
                and tokens[position + 1].kind in {"AND", "OR"}
            ):
                connector = tokens[position + 1].kind
                position += 1
            pending_connector = connector
            stretch_has_operand = False
            stretch_has_word = False
            stretch_first_word = None
            position += 1
            continue

        node, end, matched = _parse_operand(tokens, position, context, rules)
        if node is not None:
            append_operand(node)
            position = end
            continue
        if matched:
            position = max(end, position + 1)
            continue

        if token.kind == "WORD":
            stretch_has_word = True
            if stretch_first_word is None:
                stretch_first_word = str(token.value)
        position += 1

    if not stretch_has_operand and stretch_has_word:
        append_misc_stretch()

    result = _resolve_expression(operands, connectors, rules)
    if context.trailing_grade is not None and _apply_course_context(
        result, grade=context.trailing_grade
    ):
        rules.fire("R8")
    return result


def _parse_sentence_tokens(
    tokens: list[Token],
    rules: _Rules,
    *,
    base_grade: str | None = None,
    base_concurrent: bool = False,
) -> Node | None:
    clauses = _split_clauses(tokens)
    if len(clauses) > 1:
        rules.fire("R1")

    result: Node | None = None
    for clause in clauses:
        advisory = _is_advisory(clause)
        connector = "AND"
        if clause and clause[0].kind in {"AND", "OR"}:
            connector = clause[0].kind
            clause = clause[1:]
        if advisory:
            connector = "OR"
        parsed = _parse_clause(
            clause,
            rules,
            base_grade=base_grade,
            base_concurrent=base_concurrent,
        )
        if parsed is None:
            continue
        if result is None:
            result = parsed
        else:
            result = _combine(connector, [result, parsed])
            rules.fire("R1")
    return result


def parse_rules_debug(
    text: str, version: str = "rules_v1"
) -> tuple[str | None, list[str]]:
    """Parse text and return its canonical DSL plus unique fired rule ids.

    ``version`` is ``rules_v1`` (the scored baseline) or ``rules_v2``, which differs only in
    skipping an article in "minimum grade of a C-" and "minimum of a C-" (see ``tokenize``).
    """
    check_version(version)
    rules = _Rules()
    try:
        prepared = re.sub(r"\.\s+(?=[A-Z])", "; ", text)
        if prepared != text:
            rules.fire("R2")
        node = _parse_sentence_tokens(tokenize(prepared, version), rules)
        if node is None:
            return None, rules.ids
        rendered = dsl.to_dsl(node)
        if not dsl.is_valid(rendered):
            return None, rules.ids
        return dsl.canonical(rendered), rules.ids
    except Exception:
        return None, rules.ids


def parse_rules(text: str, version: str = "rules_v1") -> str | None:
    """Parse prerequisite text into canonical DSL, returning None on any error.

    An unknown ``version`` raises ValueError and is not turned into None.
    """
    check_version(version)
    try:
        return parse_rules_debug(text, version)[0]
    except Exception:
        return None


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the baseline rule parser.")
    parser.add_argument("--file", type=Path, required=True, help="input JSONL file")
    parser.add_argument("--n", type=int, help="maximum number of rows to parse")
    parser.add_argument("--quiet", action="store_true", help="print only the summary")
    parser.add_argument(
        "--show",
        choices=("all", "misc", "none"),
        default="all",
        help="rows to print when not quiet (default: all)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    rows = valid = none_count = misc = 0
    fired: Counter[str] = Counter()

    with args.file.open(encoding="utf-8") as input_file:
        for line in input_file:
            if args.n is not None and rows >= max(args.n, 0):
                break
            text = json.loads(line)["text"]
            output, rule_ids = parse_rules_debug(text)
            rows += 1
            fired.update(rule_ids)
            if output is None:
                none_count += 1
            else:
                valid += 1
                misc += "OTHER(MISC)" in output
            show_row = (
                args.show == "all"
                or (args.show == "misc" and output is not None and "OTHER(MISC)" in output)
                or (args.show == "none" and output is None)
            )
            if not args.quiet and show_row:
                print(text)
                print(output)
                print(" ".join(rule_ids))
                print()

    print(f"rows: {rows}")
    print(f"valid outputs: {valid}")
    print(f"None outputs: {none_count}")
    print(f"outputs containing OTHER(MISC): {misc}")
    for number in range(1, 25):
        rule_id = f"R{number}"
        print(f"{rule_id}: {fired[rule_id]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
