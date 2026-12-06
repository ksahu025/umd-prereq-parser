"""Load a local causal LM (plus an optional LoRA adapter) and decode greedily.

torch and transformers are imported inside the functions, so `import prereq.llm.run` works and
the unit tests run without the llm extra. Loading honours HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE:
set them after the first download and nothing reaches the network.
"""

from __future__ import annotations

from prereq.llm.prompts import plain_render

_CACHE = {}


def seed_everything(seed):
    import random

    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed)
    except ImportError:
        pass
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except ImportError:
        pass


def device_and_dtype(dtype="auto"):
    import torch

    device = "cuda" if torch.cuda.is_available() else "cpu"
    if dtype == "auto":
        # T4 has no bfloat16 support worth using; float16 there, float32 on CPU.
        return device, torch.float16 if device == "cuda" else torch.float32
    return device, getattr(torch, dtype)


def load(path, adapter=None, dtype="auto"):
    """(model, tokenizer), cached per (path, adapter, dtype)."""
    key = (str(path), str(adapter) if adapter else None, dtype)
    if key in _CACHE:
        return _CACHE[key]
    from transformers import AutoModelForCausalLM, AutoTokenizer

    device, torch_dtype = device_and_dtype(dtype)
    tok = AutoTokenizer.from_pretrained(path)
    tok.padding_side = "left"
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(path, dtype=torch_dtype)
    if adapter:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, str(adapter))
        model = model.merge_and_unload()
    model.to(device).eval()
    _CACHE.clear()  # one model in memory at a time; a T4 has 15 GB
    _CACHE[key] = (model, tok)
    return model, tok


def render(tokenizer, messages, add_generation_prompt=True):
    if getattr(tokenizer, "chat_template", None):
        return tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=add_generation_prompt
        )
    return plain_render(messages, add_generation_prompt)


def generate(model, tokenizer, prompts, max_new_tokens=160, batch_size=8):
    """Greedy decoding. Returns only the new text for each prompt."""
    import torch

    out = []
    for i in range(0, len(prompts), batch_size):
        batch = prompts[i:i + batch_size]
        enc = tokenizer(batch, return_tensors="pt", padding=True, add_special_tokens=False)
        enc = {k: v.to(model.device) for k, v in enc.items()}
        with torch.inference_mode():
            ids = model.generate(
                **enc, max_new_tokens=max_new_tokens, do_sample=False, num_beams=1,
                pad_token_id=tokenizer.pad_token_id,
            )  # fmt: skip
        new = ids[:, enc["input_ids"].shape[1]:]
        out.extend(tokenizer.batch_decode(new, skip_special_tokens=True))
    return out
