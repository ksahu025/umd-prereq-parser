"""Count coded errors by category and system, and compare two codings of the same rows.

    python -m prereq.eval.error_counts --csv experiments/results/errors.csv

`prereq.eval.errors` writes the CSV. Whoever codes the errors fills in its `category` column
with a number from 1 to 9, as listed in docs/error_taxonomy.md; the name ("Scope") or number
and name ("3 Scope") are accepted too. The output is that document's counts table as Markdown,
one row per category and one column per system, so nobody adds the table up by hand. Rows with
an empty category are not counted, and how many there were goes to stderr.

    --sample-only   count only rows whose `in_sample` column is 1, the ten per system that
                    docs/error_taxonomy.md asks for. The CSV needs that column.
    --second FILE   a second coder's CSV with `system`, `id` and `category` columns. Reports on
                    how many of the rows both coded they chose the same category, and lists the
                    rows where they differ. The rows are matched on system and id.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys

CATEGORIES = [
    "Invalid output",
    "Gold problem",
    "Scope",
    "Missing or extra course",
    "Grade",
    "Concurrent",
    "Count or range",
    "Non-course condition",
    "Other",
]
SYSTEMS = ("regex", "fewshot", "lora", "lora_cd")


def parse_category(value):
    """1 to 9 for a number, a number with a name, or a category name; None for blank."""
    text = str(value or "").strip()
    if not text:
        return None
    m = re.match(r"(\d+)\b", text)
    if m:
        n = int(m.group(1))
        if 1 <= n <= len(CATEGORIES):
            return n
        raise ValueError(f"category {n} is not between 1 and {len(CATEGORIES)}")
    for i, name in enumerate(CATEGORIES, 1):
        if text.lower() == name.lower():
            return i
    raise ValueError(f"unknown category {value!r}")


def read_coded(path, sample_only=False):
    """(rows with a category, number of rows left uncoded). Each row is a small dict."""
    rows, uncoded = [], 0
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if sample_only and "in_sample" not in (reader.fieldnames or []):
            raise ValueError(f"{path} has no in_sample column, so --sample-only cannot be used")
        for r in reader:
            if sample_only and str(r.get("in_sample", "")).strip() != "1":
                continue
            try:
                category = parse_category(r.get("category"))
            except ValueError as e:
                raise ValueError(f"{path}, id {r.get('id')}: {e}") from None
            if category is None:
                uncoded += 1
                continue
            rows.append({"system": r["system"], "id": r["id"], "category": category})
    return rows, uncoded


def counts_table(rows):
    """The counts table from docs/error_taxonomy.md, for the systems that have coded rows."""
    present = {r["system"] for r in rows}
    systems = [s for s in SYSTEMS if s in present] + sorted(present - set(SYSTEMS))
    count = {(r["category"], r["system"]): 0 for r in rows}
    for r in rows:
        count[(r["category"], r["system"])] += 1
    lines = ["| Category | " + " | ".join(systems) + " | Total |",
             "| --- |" + " --- |" * (len(systems) + 1)]  # fmt: skip
    for i, name in enumerate(CATEGORIES, 1):
        cells = [count.get((i, s), 0) for s in systems]
        lines.append(f"| {i} {name} | " + " | ".join(map(str, cells)) + f" | {sum(cells)} |")
    totals = [sum(1 for r in rows if r["system"] == s) for s in systems]
    lines.append("| Total coded | " + " | ".join(map(str, totals)) + f" | {sum(totals)} |")
    return "\n".join(lines)


def compare(first, second):
    """(rows both coded, rows with the same category, the rows that differ)."""
    other = {(r["system"], r["id"]): r["category"] for r in second}
    shared = [(r, other[(r["system"], r["id"])]) for r in first if (r["system"], r["id"]) in other]
    differ = [(r["system"], r["id"], r["category"], c) for r, c in shared if r["category"] != c]
    return len(shared), len(shared) - len(differ), differ


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", required=True, help="the coded errors CSV")
    ap.add_argument("--sample-only", action="store_true", help="only rows with in_sample = 1")
    ap.add_argument("--second", help="a second coder's CSV, to compare category choices")
    ap.add_argument("--out", help="also write the counts table to this file")
    args = ap.parse_args(argv)

    rows, uncoded = read_coded(args.csv, args.sample_only)
    table = counts_table(rows)
    print(table)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(table + "\n")
    if uncoded:
        print(f"{uncoded} row(s) have no category and are not counted", file=sys.stderr)

    if args.second:
        second, _ = read_coded(args.second)
        n, same, differ = compare(rows, second)
        print(f"\nBoth coded {n} rows; same category on {same}.")
        for system, id_, a, b in differ:
            print(f"  {system} {id_}: {a} {CATEGORIES[a - 1]} vs {b} {CATEGORIES[b - 1]}")


if __name__ == "__main__":
    main()
