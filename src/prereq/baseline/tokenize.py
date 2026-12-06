"""Tokenize catalog prerequisite text for the rule-based baseline."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import NamedTuple

from prereq.baseline.textnorm import clean_text


class Token(NamedTuple):
    kind: str
    value: str | int | None
    text: str


_PROGRAM_RE = re.compile(
    r"(?:must be in|must have admission into)\b.*?\bprograms?\b",
    re.IGNORECASE,
)
_EXAM_RE = re.compile(
    r"(?:(?:(?:must have earned )?(?:a )?(?:satisfactory )?score|"
    r"(?:must have )?scored)\b.*?\b"
    r"(?:exam|examination)\b|satisfactory performance on\b.*?\b"
    r"(?:exam|examination)\b)",
    re.IGNORECASE,
)
_PERMISSION_INSTR_RE = re.compile(
    r"permissions?\s+of\s+(?:the\s+)?instructors?\b",
    re.IGNORECASE,
)
_PERMISSION_DEPT_RE = re.compile(
    r"permissions?\s+of\b.*?\bdepartment\b",
    re.IGNORECASE,
)
_STANDING_RE = re.compile(
    r"(freshman|sophomore|junior|senior|graduate)\s+standing\b",
    re.IGNORECASE,
)
_CONC_RE = re.compile(
    r"(?:must have completed or be concurrently enrolled in|"
    r"or concurrent enrollment in|concurrently enrolled in|"
    r"concurrent enrollment in)\b",
    re.IGNORECASE,
)
_GRADE_RE = re.compile(
    r"(?:a )?(?:minimum )?grade(?: of)? ([A-D][+-]?)"
    r"(?: or better| or higher)?(?=\s|[;,.)]|$)",
    re.IGNORECASE,
)
_LEADING_MINIMUM_RE = re.compile(
    r"minimum of ([A-D][+-]?)(?: or better| or higher)?(?=\s|[;,.)]|$)",
    re.IGNORECASE,
)
_TRAILING_GRADE_RE = re.compile(
    r"with a ([A-D][+-]?) or (?:better|higher)\b",
    re.IGNORECASE,
)
_LEVEL_RE = re.compile(r"(\d)00-level\b", re.IGNORECASE)
_OR_HIGHER_RE = re.compile(r"or (?:higher|above)\b", re.IGNORECASE)
_COURSE_RE = re.compile(r"[A-Z]{4}\s?\d{3}[A-Z]?(?![A-Z0-9])")
_DEPT_RE = re.compile(r"\b[A-Z]{4}(?![\d-])\b")
_NUM_RE = re.compile(r"\d+|\b(?:one|two|three|four|five)\b", re.IGNORECASE)
_FROM_RE = re.compile(r"\bfrom\b", re.IGNORECASE)
_AND_RE = re.compile(r"\band\b", re.IGNORECASE)
_OR_RE = re.compile(r"\bor\b", re.IGNORECASE)
_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)

_STANDING_VALUES = {
    "freshman": "FRESH",
    "sophomore": "SOPH",
    "junior": "JUNIOR",
    "senior": "SENIOR",
    "graduate": "GRAD",
}
_NUMBER_VALUES = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
}


def tokenize(text: str) -> list[Token]:
    """Scan prerequisite text into ordered baseline tokens."""
    source = clean_text(text)
    tokens: list[Token] = []
    position = 0

    while position < len(source):
        if source[position].isspace():
            position += 1
            continue

        match = _PROGRAM_RE.match(source, position)
        if match:
            tokens.append(Token("PROGRAM", None, match.group(0)))
            position = match.end()
            continue

        match = _EXAM_RE.match(source, position)
        if match:
            tokens.append(Token("EXAM", None, match.group(0)))
            position = match.end()
            continue

        match = _PERMISSION_INSTR_RE.match(source, position)
        if match:
            tokens.append(Token("PERMISSION", "INSTR", match.group(0)))
            position = match.end()
            continue

        match = _PERMISSION_DEPT_RE.match(source, position)
        if match:
            tokens.append(Token("PERMISSION", "DEPT", match.group(0)))
            position = match.end()
            continue

        match = _STANDING_RE.match(source, position)
        if match:
            value = _STANDING_VALUES[match.group(1).lower()]
            tokens.append(Token("STANDING", value, match.group(0)))
            position = match.end()
            continue

        match = _CONC_RE.match(source, position)
        if match:
            tokens.append(Token("CONC", None, match.group(0)))
            position = match.end()
            continue

        match = _TRAILING_GRADE_RE.match(source, position)
        if match:
            tokens.append(Token("GRADE", match.group(1).upper(), match.group(0)))
            position = match.end()
            continue

        match = _LEADING_MINIMUM_RE.match(source, position)
        if match:
            tokens.append(Token("GRADE", match.group(1).upper(), match.group(0)))
            position = match.end()
            continue

        match = _GRADE_RE.match(source, position)
        if match:
            tokens.append(Token("GRADE", match.group(1).upper(), match.group(0)))
            position = match.end()
            continue

        match = _LEVEL_RE.match(source, position)
        if match:
            tokens.append(Token("LEVEL", int(match.group(1)) * 100, match.group(0)))
            position = match.end()
            continue

        match = _OR_HIGHER_RE.match(source, position)
        if match:
            tokens.append(Token("OR_HIGHER", None, match.group(0)))
            position = match.end()
            continue

        match = _COURSE_RE.match(source, position)
        if match:
            tokens.append(Token("COURSE", match.group(0).replace(" ", ""), match.group(0)))
            position = match.end()
            continue

        match = _DEPT_RE.match(source, position)
        if match:
            tokens.append(Token("DEPT", match.group(0), match.group(0)))
            position = match.end()
            continue

        match = _NUM_RE.match(source, position)
        if match:
            matched_text = match.group(0)
            value = (
                int(matched_text)
                if matched_text.isdigit()
                else _NUMBER_VALUES[matched_text.lower()]
            )
            tokens.append(Token("NUM", value, matched_text))
            position = match.end()
            continue

        keyword_match = None
        for kind, pattern in (("FROM", _FROM_RE), ("AND", _AND_RE), ("OR", _OR_RE)):
            keyword_match = pattern.match(source, position)
            if keyword_match:
                tokens.append(Token(kind, None, keyword_match.group(0)))
                position = keyword_match.end()
                break
        if keyword_match:
            continue

        punctuation = {
            ";": "SEMI",
            ",": "COMMA",
            "(": "LPAREN",
            ")": "RPAREN",
        }
        character = source[position]
        if character in punctuation:
            tokens.append(Token(punctuation[character], None, character))
            position += 1
            continue

        match = _WORD_RE.match(source, position)
        if match:
            tokens.append(Token("WORD", match.group(0).lower(), match.group(0)))
            position = match.end()
            continue

        position += 1

    return tokens


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Tokenize prerequisite sentences.")
    parser.add_argument("--file", type=Path, required=True, help="input JSONL file")
    parser.add_argument("--n", type=int, default=3, help="number of sentences to print")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    with args.file.open(encoding="utf-8") as input_file:
        for index, line in enumerate(input_file):
            if index >= max(args.n, 0):
                break
            sentence = clean_text(json.loads(line)["text"])
            print(sentence)
            for token in tokenize(sentence):
                print(f"{token.kind} {token.value} | {token.text}")
            print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
