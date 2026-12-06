"""Prompt construction.

Few-shot: the DSL spec, then k worked examples from the train split, then the sentence. The
examples are the k train sentences most similar to the query (word overlap after course codes
are masked), with the most similar one last, next to the query. Selection is deterministic.

LoRA (with or without the grammar): a one-line instruction and the sentence, no spec and no
examples. The adapter learns the format, which keeps prompts short on a T4.

Prompts are chat messages. models.render() applies the tokenizer's chat template.
"""

from __future__ import annotations

import math
import re
from collections import Counter

from prereq.llm.dsl import SPEC

LORA_INSTRUCTION = "Translate this course prerequisite into a prerequisite formula."
_CODE = re.compile(r"\b[A-Za-z]{4}\s?\d{3}[A-Za-z]?\b")
_WORD = re.compile(r"[a-z]+[+-]?|\d+|<c>")


def features(text):
    """Bag of unigrams and bigrams of the masked, lower-cased sentence."""
    words = _WORD.findall(_CODE.sub(" <c> ", text).lower())
    return Counter(words) + Counter(zip(words, words[1:], strict=False))


def _cosine(a, b):
    dot = sum(v * b[k] for k, v in a.items() if k in b)
    if not dot:
        return 0.0
    return dot / math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))


def select_examples(text, pool, k):
    """The k most similar examples, least similar first. Ties break on id."""
    if k <= 0 or not pool:
        return []
    q = features(text)
    scored = sorted(pool, key=lambda e: (-_cosine(q, features(e.text)), e.id))[:k]
    return scored[::-1]


def user_turn(text):
    return f"Prerequisite: {text.strip()}"


def fewshot_messages(text, examples):
    msgs = [{"role": "system", "content": SPEC}]
    for e in examples:
        msgs.append({"role": "user", "content": user_turn(e.text)})
        msgs.append({"role": "assistant", "content": e.formula})
    msgs.append({"role": "user", "content": user_turn(text)})
    return msgs


def lora_messages(text, formula=None):
    msgs = [
        {"role": "system", "content": LORA_INSTRUCTION},
        {"role": "user", "content": user_turn(text)},
    ]
    if formula is not None:
        msgs.append({"role": "assistant", "content": formula})
    return msgs


def plain_render(messages, add_generation_prompt=True):
    """Fallback when a tokenizer has no chat template (and for tests)."""
    tags = {"system": "", "user": "Input: ", "assistant": "Formula: "}
    parts = []
    for m in messages:
        parts.append(f"{tags[m['role']]}{m['content']}")
    out = "\n\n".join(parts)
    if add_generation_prompt:
        out += "\n\nFormula: "
    return out
