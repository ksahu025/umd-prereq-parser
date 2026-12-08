"""Saved department pages -> data/catalog/courses.jsonl and data/interim/sentences_v0.jsonl.

python -m prereq.data.extract
"""

import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

from prereq.baseline.textnorm import clean_text  # same cleaning as hard_cases.jsonl, so texts match

RAW = Path("data/raw/catalog")
COURSES = Path("data/catalog/courses.jsonl")
SENTENCES = Path("data/interim/sentences_v0.jsonl")

TITLE = re.compile(r"^([A-Z]{4}\d{3}[A-Z]?)\s+(.+?)\s*\((\d+(?:-\d+)?)\s+Credits?\)")
# Labels that can follow a Prerequisite line inside one course block (seen on the CMSC page).
NEXT_LABEL = (
    r"Corequisite|Restriction|Credit Only Granted for|Cross-listed with|Formerly|"
    r"Jointly offered with|Repeatable to|Recommended|Additional Information|Also offered as"
)
PREREQ = re.compile(
    # The catalog sometimes writes the cross listing labels without a colon, or as "w ith".
    rf"Prerequisites?:\s*(.*?)\s*(?=(?:{NEXT_LABEL}):|Cross-listed with\b|Jointly offered w ?ith\b|$)",
    re.IGNORECASE | re.DOTALL,
)


def extract(html):
    """One row per course block: code, dept, title, credits, prereq_text (None if no Prerequisite line)."""
    blocks = BeautifulSoup(html, "html.parser").select("div.courseblock")
    if not blocks:
        raise ValueError("no div.courseblock found; the page markup changed, check extract.py")
    rows = []
    for b in blocks:
        text = clean_text(b.get_text(" "))
        m = TITLE.match(text)
        if not m:
            raise ValueError(f"unparsed course title: {text[:80]!r}")
        p = PREREQ.search(text)
        rows.append(
            {
                "code": m.group(1),
                "dept": m.group(1)[:4],
                "title": m.group(2),
                "credits": m.group(3),
                "prereq_text": clean_text(p.group(1)) if p and p.group(1) else None,
            }
        )
    return rows


def main():
    pages = sorted(RAW.glob("*.html"))
    if not pages:
        # Without this, a clone that has no raw pages writes empty files over the tracked catalog.
        raise SystemExit(
            f"No saved pages in {RAW}. Download raw/ from the shared Drive folder first. "
            "Nothing was written."
        )
    seen = {}
    for page in pages:
        for row in extract(page.read_text(encoding="utf-8")):
            seen.setdefault(row["code"], row)  # cross-listed courses can show up on two pages
    COURSES.parent.mkdir(parents=True, exist_ok=True)
    SENTENCES.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(seen.values(), key=lambda r: r["code"])
    COURSES.write_text("".join(json.dumps(r) + "\n" for r in rows))
    sents = [
        {"course": r["code"], "dept": r["dept"], "text": r["prereq_text"]}
        for r in rows
        if r["prereq_text"]
    ]
    SENTENCES.write_text("".join(json.dumps(s) + "\n" for s in sents))
    by_dept = {}
    for s in sents:
        by_dept[s["dept"]] = by_dept.get(s["dept"], 0) + 1
    print(f"{len(rows)} courses, {len(sents)} prerequisite sentences")
    for d, n in sorted(by_dept.items()):
        print(f"  {d}: {n}")


if __name__ == "__main__":
    main()
