"""sentences_v0.jsonl -> sentences_v1.jsonl + splits.json.

    python -m prereq.data.sample --heldout CHEM,BIOE,ENAE,ECON [--seed 0]

Rules (handoff, Kshitij's section): mask course codes as <C> (ignoring case and every character but letters, digits, + and -),
group by template, at most 5 per template, each template in one split only. Test = 120 from seen departments + 20 from each of 4
held out departments. Training pool = up to 400 (whatever is left), of which 80 are dev. Mix is about 30/40/30 easy/medium/hard.
The rule baseline was developed on every sentence of its departments (CMSC, MATH, STAT, ENEE,
PHYS) and on data/interim/hard_cases.jsonl, so no template from those ever goes to test. Monark and Dhruv only label training pool sentences, so neither sees test.
"""

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from prereq.baseline.collect import DEFAULT_DEPTS as BASELINE_DEPTS
from prereq.baseline.textnorm import clean_text
from prereq.eval.splits_hash import splits_hash

V0 = Path("data/interim/sentences_v0.jsonl")
HARD = Path("data/interim/hard_cases.jsonl")
V1 = Path("data/interim/sentences_v1.jsonl")
SPLITS = Path("data/gold/splits.json")

CODE = re.compile(r"\b[A-Z]{4} ?\d{3}[A-Z]?\b")  # the catalog sometimes writes "PHYS 274"
CAP = 5
MIX = {"easy": 0.3, "medium": 0.4, "hard": 0.3}
N_TEST_SEEN, N_PER_HELDOUT, N_POOL, N_DEV = 120, 20, 400, 80

# shortcut: keyword heuristic for buckets, copied unchanged into gold; let annotators edit it if it matters
HARD_RE = re.compile(
    r"\(|\bfrom\b|level|or higher|exam|\bAP\b|score|\b(?:two|three|four|\d) courses?\b",
    re.IGNORECASE,
)
MEDIUM_RE = re.compile(
    r"grade|permission|standing|concurrent|;|\band\b.*\bor\b|\bor\b.*\band\b", re.IGNORECASE
)


def template(text):
    """Codes masked; case and every character but letters, digits, + and - ignored."""
    t = re.sub(r"[^\w<>+-]+", " ", clean_text(CODE.sub("<C>", text)))  # keeps C+ and C- grades
    return t.strip().lower().replace("<c>", "<C>")


def bucket(text):
    return "hard" if HARD_RE.search(text) else "medium" if MEDIUM_RE.search(text) else "easy"


def _round_robin(groups, k):
    out = []
    for i in range(CAP):
        for g in groups:
            if len(out) == k:
                return out
            if i < len(g):
                out.append(g[i])
    return out


def _draw(groups, n, rng):
    """n sentences from {template: [sentences]}, spread over templates, close to MIX by bucket."""
    keys = sorted(groups)
    rng.shuffle(keys)
    by_bucket = defaultdict(list)
    for k in keys:
        by_bucket[groups[k][0]["bucket"]].append(groups[k])
    picked = []
    for b, share in MIX.items():
        picked += _round_robin(by_bucket[b], round(n * share))
    if len(picked) < n:  # a bucket ran short: top up from what is left
        taken = {id(s) for s in picked}
        rest = [[s for s in g if id(s) not in taken] for b in MIX for g in by_bucket[b]]
        picked += _round_robin([g for g in rest if g], n - len(picked))
    return picked


def _groups(sents, keep, banned):
    g = defaultdict(list)
    for s in sents:
        if keep(s) and s["template"] not in banned:
            g[s["template"]].append(s)
    return {k: v[:CAP] for k, v in g.items()}


def sample(sentences, hard_texts, heldout, seed=0, baseline_depts=()):
    rng = random.Random(seed)
    uniq = {}
    for s in sentences:
        uniq.setdefault(s["text"], s)  # the same line on two courses is one sentence
    depts = defaultdict(set)  # every department a text appears under, not just the kept copy's
    for s in sentences:
        depts[s["text"]].add(s["dept"])
    sents = [
        {**s, "template": template(s["text"]), "bucket": bucket(s["text"])} for s in uniq.values()
    ]
    rng.shuffle(sents)
    heldout = [d.upper() for d in heldout]
    if set(heldout) & set(baseline_depts):
        raise ValueError("a held out department is one the rule baseline was developed on")
    forced = {template(t) for t in hard_texts}
    forced |= {s["template"] for s in sents if depts[s["text"]] & set(baseline_depts)}

    test, used = [], set(forced)
    for dept in heldout:
        got = _draw(_groups(sents, lambda s, d=dept: s["dept"] == d, used), N_PER_HELDOUT, rng)
        test += got
        used |= {s["template"] for s in got}
    seen = [s for s in sents if not depts[s["text"]] & set(heldout)]
    got = _draw(_groups(seen, lambda s: True, used), N_TEST_SEEN, rng)
    test += got
    used |= {s["template"] for s in got}

    pool = _draw(_groups(seen, lambda s: True, used - forced), N_POOL, rng)
    by_t = defaultdict(list)
    for s in pool:
        by_t[s["template"]].append(s)
    dev_keys = sorted(by_t)
    rng.shuffle(dev_keys)
    dev = []
    for k in dev_keys:  # whole templates only, so dev and train never share one
        if len(dev) + len(by_t[k]) <= N_DEV:
            dev += by_t[k]
    dev_ids = {id(s) for s in dev}

    rows = [{**s, "split": "test"} for s in test] + [
        {**s, "split": "dev" if id(s) in dev_ids else "train"} for s in pool
    ]
    rng.shuffle(rows)
    for i, r in enumerate(rows, 1):
        r["id"] = f"S{i:04d}"

    # Annotators. Monark (rule baseline) and Dhruv (LLM) only see training pool sentences.
    pool_ids = [r["id"] for r in rows if r["split"] != "test"]
    test_ids = [r["id"] for r in rows if r["split"] == "test"]
    who = dict.fromkeys(pool_ids[:50], "monark") | dict.fromkeys(pool_ids[50:150], "dhruv")
    agreement = set(pool_ids[150:250])  # Keegan labels these; Monark labels them again blind
    who |= dict.fromkeys(agreement, "keegan")
    rest = pool_ids[250:] + test_ids
    rng.shuffle(rest)
    who |= (
        dict.fromkeys(rest[:50], "keegan")
        | dict.fromkeys(rest[50:200], "madhur")
        | dict.fromkeys(rest[200:], "kshitij")
    )

    out = [
        {
            "id": r["id"],
            "course": r["course"],
            "dept": r["dept"],
            "text": r["text"],
            "bucket": r["bucket"],
            "split": r["split"],
            "annotator": who[r["id"]],
            "agreement": r["id"] in agreement,
        }
        for r in rows
    ]

    # Checks the handoff relies on. A failure here means a leak, so stop instead of writing files.
    t_test = {r["template"] for r in rows if r["split"] == "test"}
    t_pool = {r["template"] for r in rows if r["split"] != "test"}
    assert not t_test & t_pool, "a template is in both test and the training pool"
    assert not t_test & forced, "a template the baseline saw reached test"
    assert not any(depts[r["text"]] & set(heldout) for r in rows if r["split"] != "test"), (
        "a sentence from a held out department is in the training pool"
    )
    assert not {r["dept"] for r in rows if r["split"] != "test"} & set(heldout), (
        "held out dept in training"
    )
    assert all(who[i] not in ("monark", "dhruv") for i in test_ids), (
        "Monark or Dhruv assigned a test sentence"
    )

    splits = {k: sorted(r["id"] for r in out if r["split"] == k) for k in ("train", "dev", "test")}
    splits["heldout_depts"] = heldout
    splits["sha256"] = splits_hash(splits["test"])
    removed = Counter(s["bucket"] for s in sents if s["template"] in forced)
    return out, splits, removed


def _jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--heldout", required=True, help="4 departments, comma separated")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    heldout = a.heldout.split(",")
    if len(heldout) != 4:
        ap.error("need exactly 4 held out departments")
    if not V0.exists() or not _jsonl(V0):
        raise SystemExit(
            f"{V0} is missing or empty, so there is nothing to sample. "
            "Run `python -m prereq.data.extract` on the raw pages first. Nothing was written."
        )
    hard = [h["text"] for h in _jsonl(HARD)] if HARD.exists() else []
    rows, splits, removed = sample(_jsonl(V0), hard, heldout, a.seed, BASELINE_DEPTS)

    V1.write_text("".join(json.dumps(r) + "\n" for r in rows))
    SPLITS.parent.mkdir(parents=True, exist_ok=True)
    SPLITS.write_text(json.dumps(splits, indent=1) + "\n")

    print(f"{len(rows)} sentences (target 600)")
    for split in ("train", "dev", "test"):
        c = Counter(r["bucket"] for r in rows if r["split"] == split)
        print(
            f"  {split:5} {sum(c.values()):3}  easy {c['easy']}  medium {c['medium']}  hard {c['hard']}"
        )
    print(
        f"  held out in test: {dict(Counter(r['dept'] for r in rows if r['dept'] in splits['heldout_depts']))}"
    )
    print(f"  annotators: {dict(Counter(r['annotator'] for r in rows))}")
    print(
        f"  kept out of test, seen by the baseline ({','.join(BASELINE_DEPTS)} + hard_cases): "
        f"{dict(removed)}"
    )
    print(f"  test sha256 {splits['sha256']}")


if __name__ == "__main__":
    main()
