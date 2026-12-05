"""Collect UMD catalog prerequisite sentences for baseline parser development.

The collector is polite to the catalog server: it checks ``robots.txt`` before
requesting course pages, waits two seconds before every HTTP request, caches
downloaded department HTML, and identifies itself with a project user agent.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.robotparser
from collections import deque
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

from prereq.baseline.textnorm import clean_text

DEFAULT_DEPTS = ("CMSC", "MATH", "STAT", "ENEE", "PHYS")
CATALOG_ROOT = "https://academiccatalog.umd.edu"
ROBOTS_URL = f"{CATALOG_ROOT}/robots.txt"
USER_AGENT = (
    "UMD MSML641 student project (prerequisite parser; contact mdixit12@umd.edu)"
)
REQUEST_DELAY_SECONDS = 2
REQUEST_TIMEOUT_SECONDS = 30

CATALOG_CACHE_DIR = Path("data/raw/catalog")
SENTENCES_PATH = Path("data/raw/baseline_dev/sentences.jsonl")
HARD_CASES_PATH = Path("data/interim/hard_cases.jsonl")

COURSE_CODE_RE = re.compile(r"[A-Z]{4}\d{3}[A-Z]?")
FOLLOWING_FIELD_RE = re.compile(
    r"\b(?:Restriction|Corequisite|Credit only granted for|"
    r"Additional information|Formerly):"
)
HARD_CASE_RE = re.compile(
    r"courses? from|\d00-level|or higher|score|exam|standing|concurrent",
    re.IGNORECASE,
)

def _get(url: str) -> requests.Response:
    time.sleep(REQUEST_DELAY_SECONDS)
    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response


def _read_robots() -> urllib.robotparser.RobotFileParser:
    response = _get(ROBOTS_URL)
    parser = urllib.robotparser.RobotFileParser(ROBOTS_URL)
    parser.parse(response.text.splitlines())
    return parser


def _department_url(dept: str) -> str:
    return f"{CATALOG_ROOT}/undergraduate/approved-courses/{dept.lower()}/"


def _load_department_html(dept: str, url: str) -> str:
    cache_path = CATALOG_CACHE_DIR / f"{dept}.html"
    if cache_path.exists():
        return cache_path.read_text(encoding="utf-8")

    html = _get(url).text
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(html, encoding="utf-8")
    return html


def _prerequisite_text(course_block: Any) -> str | None:
    for element in course_block.find_all(["p", "div", "li", "dd"]):
        text = " ".join(element.get_text(" ", strip=True).split())
        if not text.startswith("Prerequisite:"):
            continue

        prerequisite = text.removeprefix("Prerequisite:").strip()
        following_field = FOLLOWING_FIELD_RE.search(prerequisite)
        if following_field:
            prerequisite = prerequisite[: following_field.start()].strip()
        if prerequisite:
            return clean_text(prerequisite)
    return None


def _parse_department(
    dept: str, url: str, html: str
) -> tuple[int, list[dict[str, str]]]:
    soup = BeautifulSoup(html, "html.parser")
    course_blocks = soup.select("div.courseblock")
    if not course_blocks:
        body = soup.body or soup
        preview = body.get_text(" ", strip=True)[:1500]
        print(
            f"Error: no div.courseblock elements found for {dept}. "
            f"First 1500 characters of the page body:\n{preview}",
            file=sys.stderr,
        )
        raise ValueError(f"catalog structure not recognized for {dept}")

    rows: list[dict[str, str]] = []
    seen_courses: set[str] = set()
    for block in course_blocks:
        title = block.select_one("p.courseblocktitle")
        if title is None:
            continue
        code_match = COURSE_CODE_RE.search(title.get_text(" ", strip=True).upper())
        if code_match is None:
            continue

        course = code_match.group(0)
        if course in seen_courses:
            continue
        prerequisite = _prerequisite_text(block)
        if prerequisite is None:
            continue

        seen_courses.add(course)
        rows.append(
            {
                "dept": dept,
                "course": course,
                "source_url": url,
                "text": prerequisite,
            }
        )

    return len(course_blocks), rows


def _is_hard_candidate(text: str) -> bool:
    lowered = text.lower()
    return bool(
        HARD_CASE_RE.search(text)
        or "(" in text
        or (" and " in lowered and " or " in lowered)
    )


def _select_hard_cases(
    rows_by_dept: dict[str, list[dict[str, str]]],
    departments: list[str],
    limit: int = 40,
) -> list[dict[str, str]]:
    candidates: dict[str, deque[dict[str, str]]] = {}
    for dept in departments:
        department_candidates = [
            row for row in rows_by_dept.get(dept, []) if _is_hard_candidate(row["text"])
        ]
        department_candidates.sort(key=lambda row: len(row["text"]), reverse=True)
        candidates[dept] = deque(department_candidates)

    selected: list[dict[str, str]] = []
    while len(selected) < limit and any(candidates.values()):
        for dept in departments:
            if len(selected) >= limit:
                break
            if candidates[dept]:
                row = candidates[dept].popleft()
                selected.append(
                    {
                        "course": row["course"],
                        "source_url": row["source_url"],
                        "text": row["text"],
                    }
                )
    return selected


def _write_jsonl(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect prerequisite sentences from the UMD course catalog."
    )
    parser.add_argument(
        "--depts",
        nargs="+",
        default=list(DEFAULT_DEPTS),
        metavar="DEPT",
        help="department codes to collect (default: CMSC MATH STAT ENEE PHYS)",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    departments = list(dict.fromkeys(dept.upper() for dept in args.depts))

    try:
        robots = _read_robots()
        rows_by_dept: dict[str, list[dict[str, str]]] = {}
        course_counts: dict[str, int] = {}
        all_rows: list[dict[str, str]] = []

        for dept in departments:
            url = _department_url(dept)
            if not robots.can_fetch(USER_AGENT, url):
                print(f"{dept}: skipped because robots.txt disallows {url}")
                course_counts[dept] = 0
                rows_by_dept[dept] = []
                continue

            html = _load_department_html(dept, url)
            course_count, rows = _parse_department(dept, url, html)
            course_counts[dept] = course_count
            rows_by_dept[dept] = rows
            all_rows.extend(rows)
            print(f"{dept}: {course_count} courses, {len(rows)} prerequisite sentences")
    except (OSError, requests.RequestException, ValueError) as error:
        print(f"Collection failed: {error}", file=sys.stderr)
        return 1

    hard_cases = _select_hard_cases(rows_by_dept, departments)
    _write_jsonl(SENTENCES_PATH, all_rows)
    _write_jsonl(HARD_CASES_PATH, hard_cases)

    print(
        f"Total: {sum(course_counts.values())} courses, "
        f"{len(all_rows)} prerequisite sentences"
    )
    print(f"Hard cases written: {len(hard_cases)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
