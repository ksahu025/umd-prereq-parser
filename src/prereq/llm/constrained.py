"""Grammar-constrained decoding (system 4, lora_cd).

The model can only emit strings in the DSL grammar: Outlines turns the Lark grammar at
prereq.llm.dsl.GRAMMAR_PATH into a token mask (llguidance backend), applied at every step of
greedy decoding. Swap in Keegan's prereq.lark by changing GRAMMAR_PATH; nothing here changes.
A generation cut off by max_new_tokens can still be incomplete, so the output goes through the
same repair step as free generation.
"""

from __future__ import annotations

from prereq.llm.dsl import grammar_text

_GEN = {}


def generator(model, tokenizer, grammar_path=None):
    """An Outlines generator bound to this model and grammar, cached."""
    key = (id(model), str(grammar_path))
    if key not in _GEN:
        try:
            import outlines
            from outlines.types import CFG
        except ImportError as e:  # pragma: no cover - depends on the install
            raise ImportError(
                "constrained decoding needs the llm extra: uv pip install -e '.[llm]' "
                "(outlines and llguidance)"
            ) from e
        om = outlines.from_transformers(model, tokenizer)
        _GEN.clear()
        _GEN[key] = outlines.Generator(om, CFG(grammar_text(grammar_path)))
    return _GEN[key]


def generate(model, tokenizer, prompts, max_new_tokens=160, grammar_path=None):
    gen = generator(model, tokenizer, grammar_path)
    return [gen(p, max_new_tokens=max_new_tokens) for p in prompts]
