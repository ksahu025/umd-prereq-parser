"""Build Table 1 of the report (dataset statistics by split) from the gold file.

    python tools/make_table1.py            # print the table
    python tools/make_table1.py --write    # replace Table 1 in report/sections/4_data_splits.md
    python tools/make_table1.py --src data/interim/sentences_v1.jsonl   # all 539, before labels

Rerun with --write after tools/build_gold.py, so the numbers in Section 4 always come from the
data. Templates are counted with the sampler's own template() function.
"""

import argparse
import json
from pathlib import Path

from prereq.data.sample import template

ROOT = Path(__file__).resolve().parent.parent
SECTION = ROOT / "report/sections/4_data_splits.md"
HEADER = ["Split", "Sentences", "Easy", "Medium", "Hard", "Templates", "Depts"]


def table(rows, heldout):
    groups = [
        ("Train", [r for r in rows if r["split"] == "train"]),
        ("Dev", [r for r in rows if r["split"] == "dev"]),
        ("Test, seen", [r for r in rows if r["split"] == "test" and r["dept"] not in heldout]),
        ("Test, held out", [r for r in rows if r["split"] == "test" and r["dept"] in heldout]),
        ("Total", rows),
    ]
    lines = ["| " + " | ".join(HEADER) + " |", "| --- |" + " ---: |" * (len(HEADER) - 1)]
    for name, rs in groups:
        cells = [len(rs), *(sum(r["bucket"] == b for r in rs) for b in ("easy", "medium", "hard")),
                 len({template(r["text"]) for r in rs}), len({r["dept"] for r in rs})]
        lines.append(f"| {name} | " + " | ".join(str(c) for c in cells) + " |")
    return "\n".join(lines)


def block(rows, heldout, src):
    return (f"**Table 1.** Dataset statistics by split, from `{src}`. Totals count distinct "
            f"templates and departments.\n\n{table(rows, heldout)}\n")


def replace_table1(md, new_block):
    """Swap the caption line and the table under it; everything else stays as written."""
    lines = md.split("\n")
    start = next(i for i, ln in enumerate(lines) if ln.startswith("**Table 1.**"))
    end = next(i for i in range(start + 2, len(lines)) if not lines[i].startswith("|"))
    return "\n".join(lines[:start] + new_block.rstrip("\n").split("\n") + lines[end:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/gold/gold_v1.jsonl")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    rows = [json.loads(ln) for ln in (ROOT / a.src).read_text().splitlines() if ln.strip()]
    heldout = set(json.loads((ROOT / "data/gold/splits.json").read_text())["heldout_depts"])
    new = block(rows, heldout, a.src)
    if a.write:
        SECTION.write_text(replace_table1(SECTION.read_text(), new))
        print(f"Table 1 in {SECTION.relative_to(ROOT)} now comes from {a.src} ({len(rows)} rows).")
    else:
        print(new)


if __name__ == "__main__":
    main()
