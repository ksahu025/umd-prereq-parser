"""Sentences, splits and labels for the LLM systems.

Labels come from data/gold/gold_v1.jsonl (field `gold`) once Keegan merges it. Until then the
few-shot system can take its examples from Madhur's drafted formulas
(data/interim/drafts_madhur.jsonl, field `draft`), restricted to the train split like any other
label source. Nothing here ever returns a dev or test sentence as a training example:
`train_examples` checks every id against the train list in splits.json.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SENTENCES = ROOT / "data/interim/sentences_v1.jsonl"
SPLITS = ROOT / "data/gold/splits.json"
GOLD = ROOT / "data/gold/gold_v1.jsonl"
DRAFTS = ROOT / "data/interim/drafts_madhur.jsonl"
SPLIT_NAMES = ("train", "dev", "test")
RUN_SIZES = (50, 100, 200, 259)


class MissingGold(RuntimeError):
    """The gold labels a step needs are not in the repo yet."""


@dataclass(frozen=True)
class Example:
    id: str
    text: str
    formula: str


def read_jsonl(path):
    rows = []
    with Path(path).open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{lineno}: not valid JSON ({e})") from e
    return rows


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path


def load_splits(path=SPLITS):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: list(data[k]) for k in SPLIT_NAMES}


def load_sentences(path=SENTENCES):
    return {r["id"]: r for r in read_jsonl(path)}


def split_rows(split, sentences_path=SENTENCES, splits_path=SPLITS, limit=None):
    """Sentence rows for one split, in splits.json order."""
    if split not in SPLIT_NAMES:
        raise ValueError(f"unknown split {split!r}, expected one of {SPLIT_NAMES}")
    sentences = load_sentences(sentences_path)
    ids = load_splits(splits_path)[split]
    missing = [i for i in ids if i not in sentences]
    if missing:
        raise ValueError(f"{len(missing)} {split} ids are not in {sentences_path}: {missing[:5]}")
    rows = [sentences[i] for i in ids]
    return rows[:limit] if limit else rows


def load_labels(source="auto", gold_path=GOLD, drafts_path=DRAFTS):
    """id -> formula. source is gold, drafts, or auto (gold if it exists, else drafts)."""
    gold_path, drafts_path = Path(gold_path), Path(drafts_path)
    if source == "auto":
        source = "gold" if gold_path.exists() else "drafts"
    if source == "gold":
        if not gold_path.exists():
            raise MissingGold(
                f"{gold_path} does not exist yet. Gold labels come from Keegan's labelling "
                "(gold_v1.jsonl); until they are merged only the few-shot system can run, "
                "with examples from the drafts (--labels drafts)."
            )
        return {r["id"]: r["gold"] for r in read_jsonl(gold_path) if r.get("gold")}, "gold"
    if source == "drafts":
        return {r["id"]: r["draft"] for r in read_jsonl(drafts_path) if r.get("draft")}, "drafts"
    raise ValueError(f"unknown label source {source!r}")


def subset_ids(ids, n, seed):
    """The first n of a seeded shuffle of ids. For one seed, smaller sizes are nested inside
    larger ones, so a learning curve adds sentences instead of swapping them."""
    ids = sorted(ids)
    random.Random(seed).shuffle(ids)
    if n is None or n >= len(ids):
        return ids
    return ids[:n]


def train_examples(labels, n=None, seed=0, sentences_path=SENTENCES, splits_path=SPLITS):
    """Labelled train-split examples, at most n of them. Never dev or test."""
    split = load_splits(splits_path)
    train = set(split["train"])
    held = set(split["dev"]) | set(split["test"])
    sentences = load_sentences(sentences_path)
    pool = [i for i in labels if i in train]
    leak = [i for i in pool if i in held]
    if leak:  # cannot happen unless splits.json lists an id twice; fail loudly if it does
        raise AssertionError(f"train examples overlap dev/test: {leak[:5]}")
    chosen = subset_ids(pool, n, seed)
    return [Example(i, sentences[i]["text"], labels[i]) for i in chosen]
