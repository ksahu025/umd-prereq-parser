"""Write rule-based prerequisite parser predictions to evaluation JSONL."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from prereq.baseline.rules import parse_rules
from prereq.baseline.tokenize import VERSIONS


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write baseline parser predictions.")
    parser.add_argument("--data", type=Path, required=True, help="sentence JSONL file")
    parser.add_argument("--splits", type=Path, help="JSON file containing split ids")
    parser.add_argument(
        "--split",
        choices=("train", "dev", "test", "all"),
        default="all",
        help="split to write (default: all)",
    )
    parser.add_argument(
        "--version",
        default="rules_v1",
        choices=VERSIONS,
        help="rule parser version (default: rules_v1)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("experiments/preds"),
        help="prediction output directory",
    )
    args = parser.parse_args(argv)
    if args.split != "all" and args.splits is None:
        parser.error("--splits is required when --split is train, dev, or test")
    return args


def _row_id(row: dict[str, Any]) -> Any:
    return row["id"] if "id" in row else row["course"]


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    started = time.perf_counter()

    selected_ids: set[Any] | None = None
    if args.split != "all":
        split_data = json.loads(args.splits.read_text(encoding="utf-8"))
        selected_ids = set(split_data[args.split])

    rows: list[dict[str, Any]] = []
    with args.data.open(encoding="utf-8") as input_file:
        for line in input_file:
            source = json.loads(line)
            identifier = _row_id(source)
            if selected_ids is not None and identifier not in selected_ids:
                continue
            prediction = parse_rules(source["text"], args.version)
            rows.append(
                {
                    "id": identifier,
                    "system": "regex",
                    "model": args.version,
                    "n_train": 0,
                    "seed": 0,
                    "pred": prediction,
                    "valid": prediction is not None,
                }
            )

    if not rows:
        raise SystemExit("no rows match the requested split")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    output_path = (
        args.out_dir
        / f"regex__{args.version}__n0__s0__{args.split}.jsonl"
    )
    with output_path.open("w", encoding="utf-8", newline="\n") as output_file:
        for row in rows:
            output_file.write(json.dumps(row, ensure_ascii=False) + "\n")

    valid = sum(row["valid"] for row in rows)
    elapsed = time.perf_counter() - started
    print(f"rows written: {len(rows)}")
    print(f"valid count: {valid}")
    print(f"None count: {len(rows) - valid}")
    print(f"elapsed seconds: {elapsed:.3f}")
    print(f"output path: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
