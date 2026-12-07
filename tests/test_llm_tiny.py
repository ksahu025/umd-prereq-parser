"""End to end on CPU with a tiny random model built on the spot: no download, a few seconds.
Skipped unless the llm extra (torch, transformers, peft, outlines, llguidance) is installed."""

import json

import pytest

pytest.importorskip("torch")
pytest.importorskip("transformers")

from prereq.llm import data  # noqa: E402
from prereq.llm.run import predict, predict_records, run_split  # noqa: E402
from prereq.llm.tiny import build_tiny  # noqa: E402

SETTINGS = {"labels": "drafts", "k": 2, "max_new_tokens": 24, "batch_size": 2, "dtype": "auto"}
TEXTS = ["Minimum grade of C- in CMSC216 and CMSC250.", "Permission of instructor."]


@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    return str(build_tiny(tmp_path_factory.mktemp("tiny")))


def test_fewshot_end_to_end(tiny):
    recs = predict_records(TEXTS, "fewshot", tiny, settings=SETTINGS)
    assert len(recs) == 2 and all(isinstance(r["pred"], str) for r in recs)


def test_predict_returns_strings(tiny, monkeypatch):
    from prereq.llm import config

    monkeypatch.setattr(config, "system_config", lambda system: dict(SETTINGS))
    out = predict(TEXTS, "fewshot", tiny)
    assert len(out) == 2 and all(isinstance(p, str) for p in out)


def test_lora_train_then_constrained_decoding(tiny, tmp_path):
    pytest.importorskip("peft")
    pytest.importorskip("outlines")
    pytest.importorskip("llguidance")
    from prereq.llm import config
    from prereq.llm.train_lora import train_one

    gold = tmp_path / "gold.jsonl"
    data.write_jsonl(gold, [{"id": r["id"], "gold": r["draft"]}
                            for r in data.read_jsonl(data.DRAFTS)])  # fmt: skip
    settings = config.system_config("lora")["train"] | {"epochs": 0, "min_steps": 2}
    adapter = train_one(tiny, 10, 0, settings, gold_path=gold, out_dir=tmp_path / "adapters")
    info = json.loads((adapter / "run_info.json").read_text())
    assert info["n_train"] == 10 and len(info["train_ids"]) == 10
    assert set(info["train_ids"]) <= set(data.load_splits()["train"])
    assert (adapter / "adapter_config.json").exists()
    path = run_split("lora_cd", tiny, "dev", adapter=str(adapter), limit=3, out_dir=tmp_path,
                     settings=SETTINGS | {"batch_size": 1})  # fmt: skip
    assert path.name == f"lora_cd__{adapter.name.split('__')[0]}__n10__s0__dev-first3.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(rows) == 3
    # the grammar only allows valid formulas; a cut-off one is repaired or flagged
    assert sum(r["valid"] for r in rows) >= 2
