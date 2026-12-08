import hashlib
import random
import sys
from collections import Counter

import pytest

from prereq.data import sample as sample_module
from prereq.data.sample import bucket, sample, template

DEPTS = [
    "CMSC",
    "MATH",
    "STAT",
    "ENEE",
    "PHYS",
    "BMGT",
    "INST",
    "AMSC",
    "BSCI",
    "CHEM",
    "ECON",
    "PSYC",
]
HELDOUT = ["BMGT", "ECON", "PSYC", "CHEM"]
BASELINE = ("CMSC", "MATH", "STAT", "ENEE", "PHYS")
PATTERNS = {
    "easy": "{a} or {b}. Note {k}.",
    "medium": "Minimum grade of C- in {a}. Note {k}.",
    "hard": "2 courses from {a}, {b}. Note {k}.",
}


def fake_v0(seed=1):
    rng = random.Random(seed)
    out = []
    for d in DEPTS:
        for k in range(45):
            b = ["easy", "medium", "hard"][k % 3]
            for _ in range(rng.randint(1, 7)):  # some templates repeat more than the cap of 5
                a, c = (f"{d}{rng.randint(100, 499)}" for _ in range(2))
                out.append(
                    {
                        "course": f"{d}{rng.randint(100, 499)}",
                        "dept": d,
                        "text": PATTERNS[b].format(a=a, b=c, k=f"{d.lower()}{k}"),
                    }
                )
    return out


def test_template_and_bucket():
    assert (
        template("Minimum grade of C- in CMSC330 and CMSC351H.")
        == "minimum grade of c- in <C> and <C>"
    )
    # near twins that differ only in case, punctuation or a spaced code share a template
    assert template("ENST233 or permission of instructor") == template(
        "PHYS276 or Permission of Instructor."
    )
    assert template("BMGT302, BMGT402 and BMGT403") == template("ENES115, ENES116, and ENES215")
    semicolon = template("PSYC100; or permission of instructor")
    assert semicolon == template("PSYC100 or permission of instructor")
    assert template("PHYS 274 and MATH141") == "<C> and <C>"
    assert template("Minimum grade of C- in (BSCI222 or HLSC322)") == template(
        "Minimum grade of C- in STAT400 or STAT410"
    )
    assert template("C+ in MATH140") != template("C- in MATH140")
    assert bucket("CMSC131.") == "easy"
    assert bucket("Minimum grade of C- in CMSC250 and CMSC216.") == "medium"
    assert bucket("Must have completed MATH115 or higher.") == "hard"
    assert bucket("a 400-level MATH course") == "hard"


def test_sample_invariants():
    v0 = fake_v0()
    hard = [s["text"] for s in v0 if s["dept"] == "INST"][:40]
    rows, splits, removed = sample(v0, hard, HELDOUT, seed=0, baseline_depts=BASELINE)
    by = Counter(r["split"] for r in rows)
    assert (len(rows), by["test"], by["dev"], by["train"] + by["dev"]) == (
        600,
        200,
        80,
        400,
    )
    test = [r for r in rows if r["split"] == "test"]
    pool = [r for r in rows if r["split"] != "test"]
    assert Counter(r["dept"] for r in test if r["dept"] in HELDOUT) == {d: 20 for d in HELDOUT}
    assert not {r["dept"] for r in pool} & set(HELDOUT)
    assert not {r["dept"] for r in test} & set(BASELINE)
    tt = {template(r["text"]) for r in test}
    assert not tt & {template(r["text"]) for r in pool}
    assert not tt & {template(t) for t in hard}
    assert not {template(r["text"]) for r in rows if r["split"] == "dev"} & {
        template(r["text"]) for r in rows if r["split"] == "train"
    }
    assert max(Counter(template(r["text"]) for r in rows).values()) <= 5
    assert Counter(r["bucket"] for r in test) == {"easy": 60, "medium": 80, "hard": 60}
    assert Counter(r["annotator"] for r in rows) == {
        "keegan": 150,
        "madhur": 150,
        "kshitij": 150,
        "dhruv": 100,
        "monark": 50,
    }
    agree = [r for r in rows if r["agreement"]]
    assert len(agree) == 100 and {r["annotator"] for r in agree} == {"keegan"}
    assert all(r["split"] != "test" for r in agree)
    assert all(r["annotator"] not in ("monark", "dhruv") for r in test)
    assert (
        splits["sha256"]
        == hashlib.sha256("\n".join(sorted(r["id"] for r in test)).encode()).hexdigest()
    )
    assert sum(removed.values()) > 0


def test_same_seed_same_split():
    v0 = fake_v0()
    assert sample(v0, [], HELDOUT, seed=3)[1] == sample(v0, [], HELDOUT, seed=3)[1]


def test_heldout_cannot_be_a_baseline_dept():
    import pytest

    with pytest.raises(ValueError):
        sample(fake_v0(), [], ["CMSC", "ECON", "PSYC", "CHEM"], baseline_depts=BASELINE)


def test_shared_text_follows_every_department_it_appears_under():
    # The kept copy of a shared text is the first course; its other departments must still count.
    base_twin = "Zeta clause in AMSC101 or AMSC102"  # also under CMSC, which the baseline saw
    heldout_twin = "Omega clause in INST101 and INST102"  # also under BMGT, a held out department
    v0 = fake_v0() + [
        {"course": "AMSC499", "dept": "AMSC", "text": base_twin},
        {"course": "CMSC499", "dept": "CMSC", "text": base_twin},
        {"course": "INST499", "dept": "INST", "text": heldout_twin},
        {"course": "BMGT499", "dept": "BMGT", "text": heldout_twin},
    ]
    for seed in range(10):
        rows = {r["text"]: r for r in sample(v0, [], HELDOUT, seed, baseline_depts=BASELINE)[0]}
        assert rows.get(base_twin, {}).get("split") != "test"
        assert rows.get(heldout_twin, {}).get("split") in (None, "test")


def test_empty_input_leaves_the_splits_alone(tmp_path, monkeypatch):
    v0, v1, splits = tmp_path / "v0.jsonl", tmp_path / "v1.jsonl", tmp_path / "splits.json"
    v0.write_text("")
    v1.write_text("tracked sentences\n")
    splits.write_text("tracked splits\n")
    monkeypatch.setattr(sample_module, "V0", v0)
    monkeypatch.setattr(sample_module, "V1", v1)
    monkeypatch.setattr(sample_module, "SPLITS", splits)
    monkeypatch.setattr(sys, "argv", ["sample", "--heldout", "CHEM,BIOE,ENAE,ECON"])
    with pytest.raises(SystemExit, match="nothing to sample"):
        sample_module.main()
    assert v1.read_text() == "tracked sentences\n"
    assert splits.read_text() == "tracked splits\n"
