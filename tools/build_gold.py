"""Merge everyone's accepted labels into data/gold/gold_v1.jsonl, one row per labelled sentence.

    python tools/build_gold.py                  # writes data/gold/gold_v1.jsonl and prints a report
    python tools/build_gold.py --check          # checks only, writes nothing; exits 1 on a problem

Reads every data/gold/labels_<name>.jsonl except blind second labels (file names containing
"blind"), which are kept apart for the agreement study and never become gold. For each label it
checks that:

- the id is a sentence in data/interim/sentences_v1.jsonl, with the same text,
- its split agrees with data/gold/splits.json,
- the formula parses with prereq.dsl,
- no other file labels the same id.

Any failed check stops the build, so gold is never written from a half-broken set of files. A
sentence nobody has labelled yet is not an error: it is left out of gold and listed in the
report by annotator and split. Rebuild when more labels land; the output is sorted by id, so
the diff shows only the new rows.

Gold rows keep the sentence fields (id, course, dept, text, bucket, split), the annotator, the
formula in printed form (dsl.to_dsl), the ambiguous flag, and the provenance fields from the
review tool (draft_by, edited, reviewed_at, reviewed_by) where present.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from prereq.eval._dsl import dsl  # real dsl.py once merged, the stub until then

ROOT = Path(__file__).resolve().parents[1]
SENTENCES = ROOT / "data/interim/sentences_v1.jsonl"
SPLITS = ROOT / "data/gold/splits.json"
LABEL_DIR = ROOT / "data/gold"
OUT = ROOT / "data/gold/gold_v1.jsonl"

SENTENCE_FIELDS = ("id", "course", "dept", "text", "bucket", "split")
PROVENANCE = ("draft_by", "edited", "reviewed_at", "reviewed_by")
SPLIT_NAMES = ("train", "dev", "test")


def read_jsonl(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def label_files(label_dir: Path) -> list[Path]:
    return sorted(p for p in label_dir.glob("labels_*.jsonl") if "blind" not in p.name)


def build(sentences_path=SENTENCES, splits_path=SPLITS, label_dir=LABEL_DIR):
    """Return (gold rows, problems, report lines)."""
    sentences = {r["id"]: r for r in read_jsonl(Path(sentences_path))}
    splits = json.loads(Path(splits_path).read_text(encoding="utf-8"))
    split_of = {i: name for name in SPLIT_NAMES for i in splits[name]}

    problems, gold, source = [], {}, {}
    files = label_files(Path(label_dir))
    for path in files:
        for row in read_jsonl(path):
            where = f"{path.name} {row.get('id')}"
            sid = row.get("id")
            if sid not in sentences:
                problems.append(f"{where}: id is not in {Path(sentences_path).name}")
                continue
            sent = sentences[sid]
            if row.get("text") is not None and row["text"] != sent["text"]:
                problems.append(f"{where}: text differs from the sentence file")
            label_split = row.get("split", sent["split"])
            if split_of.get(sid) != sent["split"] or label_split != sent["split"]:
                problems.append(f"{where}: split disagrees with splits.json")
            formula = row.get("gold")
            if not isinstance(formula, str) or not dsl.is_valid(formula):
                problems.append(f"{where}: formula does not parse: {formula!r}")
                continue
            if sid in gold:
                problems.append(f"{where}: already labelled in {source[sid]}")
                continue
            out = {k: sent.get(k) for k in SENTENCE_FIELDS}
            out["annotator"] = row.get("annotator") or path.stem.removeprefix("labels_")
            out["gold"] = dsl.to_dsl(dsl.parse(formula))
            out["ambiguous"] = bool(row.get("ambiguous", False))
            out.update({k: row[k] for k in PROVENANCE if k in row})
            out["draft"] = row.get("draft") or ""
            gold[sid] = out
            source[sid] = path.name

    rows = [gold[i] for i in sorted(gold)]
    report = _report(rows, sentences, files)
    return rows, problems, report


def _report(rows, sentences, files):
    have = {r["id"] for r in rows}
    lines = [f"label files: {', '.join(p.name for p in files) or 'none'}"]
    lines.append(f"gold rows: {len(rows)} of {len(sentences)} sentences")
    for name in SPLIT_NAMES:
        total = sum(s["split"] == name for s in sentences.values())
        done = sum(r["split"] == name for r in rows)
        lines.append(f"  {name:<5} {done:>3} / {total}")
    lines.append(f"ambiguous: {sum(r['ambiguous'] for r in rows)}")
    drafted = [r for r in rows if r.get("draft_by") and r.get("draft")]
    lines.append(f"drafted rows: {len(drafted)}, edited after the draft: "
                 f"{sum(bool(r.get('edited')) for r in drafted)}")  # fmt: skip
    lines.append(f"rows with no draft: {len(rows) - len(drafted)}")
    missing = Counter(
        (s.get("annotator", "?"), s["split"]) for i, s in sentences.items() if i not in have
    )
    if missing:
        lines.append("not labelled yet (annotator, split): " + ", ".join(
            f"{a} {sp} {n}" for (a, sp), n in sorted(missing.items())))  # fmt: skip
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--check", action="store_true", help="check only, write nothing")
    args = ap.parse_args(argv)

    rows, problems, report = build()
    print("\n".join(report))
    if problems:
        print(f"\n{len(problems)} problem(s), gold not written:", file=sys.stderr)
        for p in problems:
            print("  " + p, file=sys.stderr)
        return 1
    if not args.check:
        with open(args.out, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
