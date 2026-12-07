"""A tiny random-weight model and tokenizer built on the spot, for smoke tests on CPU.

No download: the byte-level BPE tokenizer is trained on the DSL spec and a few formulas, and
the model is a 2-layer Qwen2 with random weights. Its outputs are nonsense, which is the point:
the pipeline (prompting, batching, decoding, the grammar, repair, writing files) is what gets
tested. Used by tests/test_llm_tiny.py and scripts/smoke_test.py.
"""

from __future__ import annotations

from pathlib import Path

from prereq.llm.dsl import SPEC

_CORPUS = [
    SPEC,
    "AND(COURSE(CMSC330,C-), OR(COURSE(MATH140,CONC), WILD(MATH,400,499)))",
    "NOF(2, COURSE(BSCI330), COURSE(BSCI331L)) PERMISSION(INSTR) STANDING(JUNIOR) OTHER(EXAM)",
    "Prerequisite: Minimum grade of C- in CMSC216 and CMSC250; or permission of instructor.",
    "0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz +-,() ",
]


def build_tiny(out_dir, seed=0):
    """Write a tokenizer and a random tiny Qwen2 model to out_dir. Returns the path."""
    import torch
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    from transformers import PreTrainedTokenizerFast, Qwen2Config, Qwen2ForCausalLM

    out = Path(out_dir)
    if (out / "config.json").exists():
        return out
    out.mkdir(parents=True, exist_ok=True)
    tk = Tokenizer(models.BPE())
    tk.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tk.decoder = decoders.ByteLevel()
    trainer = trainers.BpeTrainer(
        vocab_size=400, special_tokens=["<|endoftext|>"],
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
    )  # fmt: skip
    tk.train_from_iterator(_CORPUS * 5, trainer)
    tok = PreTrainedTokenizerFast(tokenizer_object=tk, eos_token="<|endoftext|>",
                                  pad_token="<|endoftext|>")  # fmt: skip
    tok.save_pretrained(out)
    torch.manual_seed(seed)
    cfg = Qwen2Config(
        vocab_size=len(tok), hidden_size=32, intermediate_size=64, num_hidden_layers=2,
        num_attention_heads=4, num_key_value_heads=2, max_position_embeddings=4096,
        eos_token_id=tok.eos_token_id, pad_token_id=tok.pad_token_id, tie_word_embeddings=True,
    )  # fmt: skip
    Qwen2ForCausalLM(cfg).save_pretrained(out)
    return out
