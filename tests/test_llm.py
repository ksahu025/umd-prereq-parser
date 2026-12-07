"""prereq.llm without a model: no torch, no download. tests/test_llm_tiny.py runs a real
(tiny, random) model when the llm extra is installed."""

import inspect
import json

import pytest
from lark import Lark

from prereq.eval.curve import NAME
from prereq.llm import data, prompts
from prereq.llm.dsl import SPEC, grammar_text, is_valid
from prereq.llm.postprocess import clean, extract
from prereq.llm.run import predict, predict_records, preds_filename, run_split
from prereq.llm.train_lora import main as train_main

SETTINGS = {"labels": "drafts", "k": 3, "n_train": None, "max_new_tokens": 40, "batch_size": 4}


class FakeBackend:
    """Echoes a fixed generation per prompt and records what it was asked."""

    def __init__(self, outputs=None):
        self.outputs = outputs
        self.prompts = []
        self.constrained = None

    def render(self, messages):
        return prompts.plain_render(messages)

    def generate(self, prompts_, max_new_tokens, batch_size, constrained):
        self.prompts.extend(prompts_)
        self.constrained = constrained
        if self.outputs is None:
            return ["Formula: AND(COURSE(CMSC330,C-), COURSE(CMSC351))\nmore text"] * len(prompts_)
        return self.outputs[: len(prompts_)]


# --- the agreed interface ---------------------------------------------------------------


def test_predict_signature_is_the_agreed_one():
    sig = inspect.signature(predict)
    assert list(sig.parameters) == ["texts", "system", "model", "adapter", "constrained", "seed"]
    assert sig.parameters["adapter"].default is None
    assert sig.parameters["constrained"].default is False
    assert sig.parameters["seed"].default == 0


def test_preds_filename_matches_the_scorer_pattern():
    name = preds_filename("fewshot", "qwen2.5-coder-1.5b", 259, 0, "dev")
    assert name == "fewshot__qwen2.5-coder-1.5b__n259__s0__dev.jsonl"
    m = NAME.match(name.removesuffix(".jsonl"))
    assert m and m["system"] == "fewshot" and m["model"] == "qwen2.5-coder-1.5b"
    assert m["n_train"] == "259" and m["split"] == "dev"
    for system in ("lora", "lora_cd"):
        assert NAME.match(preds_filename(system, "llama-3.2-1b", 50, 2, "test")[:-6])
    # a path or HF id is reduced to its last part
    assert preds_filename("lora", "/models/Qwen2.5-0.5B-Instruct/", 50, 1, "test").startswith(
        "lora__Qwen2.5-0.5B-Instruct__n50__s1"
    )


def test_preds_filename_rejects_bad_names():
    with pytest.raises(ValueError):
        preds_filename("zeroshot", "m", 0, 0, "dev")
    with pytest.raises(ValueError):
        preds_filename("lora", "bad__name", 0, 0, "dev")


# --- post-processing and repair ---------------------------------------------------------


A2 = "AND(COURSE(CMSC330,C-), COURSE(CMSC351,C-))"
NOF = "NOF(2, COURSE(BSCI330), COURSE(BSCI331), WILD(BSCI,400,499))"
CUT = "OR(COURSE(CMSC330,C-), AND(COURSE(MATH140), COURSE(MATH1"


@pytest.mark.parametrize(
    "raw, want",
    [
        (A2, A2),
        ("Formula: COURSE(MATH140,CONC)\nExplanation: ...", "COURSE(MATH140,CONC)"),
        ("```\nOR(COURSE(MATH140), COURSE(MATH130))\n```", "OR(COURSE(MATH140), COURSE(MATH130))"),
        ("and(course(cmsc 330,c-), course(math141))", "AND(COURSE(CMSC330,C-), COURSE(MATH141))"),
        ("AND(COURSE(CMSC330))", "COURSE(CMSC330)"),
        ("PERMISSION(instructor)", "PERMISSION(INSTR)"),
        ("STANDING(Sophomore)", "STANDING(SOPH)"),
        ("and (COURSE(CMSC216), COURSE(CMSC250))", "AND(COURSE(CMSC216), COURSE(CMSC250))"),
        (CUT, "OR(COURSE(CMSC330,C-), COURSE(MATH140))"),
        (NOF + ") trailing", NOF),
    ],
)
def test_clean_repairs_to_a_valid_formula(raw, want):
    pred, valid = clean(raw)
    assert (pred, valid) == (want, True)


@pytest.mark.parametrize("raw", ["", "I cannot answer that.", "COURSE(", "STANDING(PHD)"])
def test_clean_flags_what_it_cannot_fix(raw):
    pred, valid = clean(raw)
    assert valid is False
    assert isinstance(pred, str)


def test_extract_stops_at_the_closing_parenthesis():
    assert extract("COURSE(CMSC131) COURSE(CMSC132)") == "COURSE(CMSC131)"


# --- prompts and examples ---------------------------------------------------------------


def test_fewshot_examples_come_from_train_only():
    labels, source = data.load_labels("drafts")
    assert source == "drafts"
    split = data.load_splits()
    examples = data.train_examples(labels)
    assert examples, "the drafts cover some train sentences"
    ids = {e.id for e in examples}
    assert ids <= set(split["train"])
    assert not ids & (set(split["dev"]) | set(split["test"]))
    # drafts cover dev and test sentences too; none of them may leak in
    assert set(labels) - set(split["train"])


def test_subsets_are_nested_and_seeded():
    ids = [f"S{i:04d}" for i in range(300)]
    a50, a100 = data.subset_ids(ids, 50, 0), data.subset_ids(ids, 100, 0)
    assert a50 == a100[:50]
    assert data.subset_ids(ids, 50, 1) != a50
    assert data.subset_ids(ids, 50, 0) == a50
    assert len(data.subset_ids(ids, None, 0)) == 300


def test_select_examples_puts_the_closest_last():
    pool = [
        data.Example("A", "Permission of instructor.", "PERMISSION(INSTR)"),
        data.Example("B", "Minimum grade of C- in MATH140 and MATH141.", "AND(...)"),
        data.Example("C", "Junior standing.", "STANDING(JUNIOR)"),
    ]
    chosen = prompts.select_examples("Minimum grade of C- in CMSC216 and CMSC250.", pool, 2)
    assert len(chosen) == 2 and chosen[-1].id == "B"
    assert prompts.select_examples("x", pool, 0) == []


def test_fewshot_prompt_has_spec_examples_then_query():
    ex = [data.Example("A", "Junior standing.", "STANDING(JUNIOR)")]
    msgs = prompts.fewshot_messages("Permission of instructor.", ex)
    assert msgs[0] == {"role": "system", "content": SPEC}
    assert [m["role"] for m in msgs[1:]] == ["user", "assistant", "user"]
    assert msgs[2]["content"] == "STANDING(JUNIOR)"
    assert msgs[-1]["content"].endswith("Permission of instructor.")
    for node in ("COURSE", "AND", "OR", "NOF", "WILD", "PERMISSION", "STANDING", "OTHER"):
        assert node in SPEC


def test_lora_prompt_has_no_examples():
    msgs = prompts.lora_messages("Junior standing.")
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert prompts.lora_messages("x", "STANDING(JUNIOR)")[-1]["role"] == "assistant"


# --- predict and the predictions file ----------------------------------------------------


def test_predict_records_uses_the_backend_and_repairs():
    fake = FakeBackend()
    recs = predict_records(["Minimum grade of C- in CMSC330; and CMSC351."], "fewshot", "m",
                           settings=SETTINGS, backend=fake)  # fmt: skip
    assert recs[0]["pred"] == "AND(COURSE(CMSC330,C-), COURSE(CMSC351))"
    assert recs[0]["valid"] and recs[0]["repaired"]
    assert fake.constrained is False
    assert "Formula syntax" in fake.prompts[0]


def test_lora_needs_an_adapter_and_lora_cd_is_constrained(tmp_path):
    with pytest.raises(ValueError):
        predict_records(["x"], "lora", "m", settings=SETTINGS, backend=FakeBackend())
    fake = FakeBackend(["COURSE(CMSC330)"])
    predict_records(["x"], "lora_cd", "m", adapter="a", settings=SETTINGS, backend=fake)
    assert fake.constrained is True
    assert "Formula syntax" not in fake.prompts[0]  # LoRA prompts carry no spec


def test_run_split_writes_the_named_file(tmp_path):
    fake = FakeBackend()
    path = run_split("fewshot", "qwen2.5-0.5b", "dev", limit=5, out_dir=tmp_path,
                     settings=SETTINGS, backend=fake)  # fmt: skip
    labels, _ = data.load_labels("drafts")
    n = len(data.train_examples(labels))
    assert path.name == f"fewshot__qwen2.5-0.5b__n{n}__s0__dev-first5.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    dev = data.split_rows("dev", limit=5)
    assert [r["id"] for r in rows] == [r["id"] for r in dev]
    for r in rows:
        assert set(r) >= {"id", "system", "model", "n_train", "seed", "pred", "valid", "raw"}
        assert r["system"] == "fewshot" and r["n_train"] == n and r["seed"] == 0
    # no dev sentence may appear as a worked example in its own prompt or any other
    dev_texts = {r["text"] for r in data.split_rows("dev")}
    for p in fake.prompts:
        shown = p.split("\n\n")[1:-2]
        assert not any(t in s for s in shown for t in dev_texts)


def test_run_split_full_split_name_and_adapter_size(tmp_path):
    adapter = tmp_path / "ad"
    adapter.mkdir()
    (adapter / "run_info.json").write_text(json.dumps({"n_train": 100}))
    path = run_split("lora", "qwen2.5-0.5b", "dev", adapter=str(adapter), seed=2,
                     out_dir=tmp_path, settings=SETTINGS, backend=FakeBackend())  # fmt: skip
    assert path.name == "lora__qwen2.5-0.5b__n100__s2__dev.jsonl"
    assert len(path.read_text().splitlines()) == 80


# --- gold handling --------------------------------------------------------------------------


def test_missing_gold_is_a_clear_error(tmp_path, capsys):
    missing = tmp_path / "gold_v1.jsonl"
    with pytest.raises(data.MissingGold, match="does not exist yet"):
        data.load_labels("gold", gold_path=missing)
    assert train_main(["--model", "qwen2.5-0.5b", "--gold", str(missing)]) == 2
    assert "gold labels" in capsys.readouterr().err


def test_auto_labels_fall_back_to_drafts(tmp_path):
    labels, source = data.load_labels("auto", gold_path=tmp_path / "none.jsonl")
    assert source == "drafts" and labels


# --- grammar ------------------------------------------------------------------------------


def test_grammar_accepts_the_drafts_and_rejects_bad_formulas():
    g = Lark(grammar_text(), parser="earley")
    drafts = [r["draft"] for r in data.read_jsonl(data.DRAFTS)]
    for d in drafts:
        g.parse(d)
        assert is_valid(d)
    for bad in ["AND(COURSE(CMSC330))", "COURSE(cmsc330)", "STANDING(PHD)", "COURSE(CMSC330) x",
                "OR(COURSE(A), COURSE(B))", "COURSE(CMSC330,C-,CONC,CONC)"]:  # fmt: skip
        with pytest.raises(Exception):  # noqa: B017
            g.parse(bad)
        assert not is_valid(bad)


def test_configs_load():
    pytest.importorskip("yaml")
    from prereq.llm import config

    reg = config.model_registry()
    assert {"qwen2.5-coder-1.5b", "qwen2.5-0.5b", "llama-3.2-1b"} <= set(reg)
    assert config.resolve_model("qwen2.5-0.5b") == "Qwen/Qwen2.5-0.5B-Instruct"
    assert config.resolve_model("/some/dir") == "/some/dir"
    for system in config.SYSTEMS:
        assert config.system_config(system)["system"] == system
    assert config.system_config("lora")["train"]["sizes"] == list(data.RUN_SIZES)


def test_check_drafts_scores_only_drafted_sentences(tmp_path, capsys):
    from prereq.llm.check_drafts import main as check_main

    labels, _ = data.load_labels("drafts")
    dev = data.load_splits()["dev"]
    drafted = [i for i in dev if i in labels]
    rows = [{"id": i, "pred": labels.get(i, "COURSE(CMSC131)")} for i in dev]
    wrong = next(r for r in rows if r["id"] == drafted[0])
    wrong["pred"] = "COURSE(XXXX100)"
    data.write_jsonl(tmp_path / "p.jsonl", rows)
    assert check_main([str(tmp_path / "p.jsonl"), "--timeout", "0"]) == 0
    out = capsys.readouterr().out
    assert f"{len(drafted)} of {len(dev)} sentences have a draft" in out
    assert drafted[0] in out and "XXXX100" in out
