"""Test-set lock. CI fails if the test ids in splits.json no longer match the stored hash.

Kshitij: when sample.py writes data/gold/splits.json, set
    splits["sha256"] = splits_hash(splits["test"])
Nobody edits the test ids after Tuesday, Dec 1.

    python -m prereq.eval.splits_hash data/gold/splits.json
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def splits_hash(test_ids):
    """sha256 of the sorted test ids joined by newlines."""
    return hashlib.sha256("\n".join(sorted(test_ids)).encode("utf-8")).hexdigest()


def check(path):
    """Return (ok, message). A missing file is fine until Kshitij creates it."""
    p = Path(path)
    if not p.exists():
        return True, f"{path} not found yet, skipping the test-set hash check"
    splits = json.loads(p.read_text(encoding="utf-8"))
    for key in ("test", "sha256"):
        if key not in splits:
            return False, f"{path} has no '{key}' key"
    actual = splits_hash(splits["test"])
    if actual != splits["sha256"]:
        stored = splits["sha256"][:12]
        return False, f"test-set hash mismatch: stored {stored}, actual {actual[:12]}"
    return True, f"test-set hash ok ({actual[:12]}, {len(splits['test'])} ids)"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    path = argv[0] if argv else "data/gold/splits.json"
    ok, msg = check(path)
    print(msg)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
