"""Read configs/*.yaml. PyYAML comes with the llm extra (transformers needs it)."""

from __future__ import annotations

from pathlib import Path

from prereq.llm.data import ROOT

CONFIGS = ROOT / "configs"
SYSTEMS = ("fewshot", "lora", "lora_cd")


def _yaml(path):
    import yaml

    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def system_config(system, configs=CONFIGS):
    if system not in SYSTEMS:
        raise ValueError(f"unknown system {system!r}, expected one of {SYSTEMS}")
    return _yaml(Path(configs) / f"{system}.yaml")


def model_registry(configs=CONFIGS):
    return _yaml(Path(configs) / "models.yaml")


def model_name(model):
    """The name used in filenames: the registry key, or the last part of a path or HF id."""
    name = str(model).rstrip("/").split("/")[-1]
    if "__" in name:
        raise ValueError(f"model name {name!r} must not contain '__' (it splits filenames)")
    return name


def resolve_model(model, configs=CONFIGS):
    """HF id or local path to load. Registry keys map to their local_dir or hf_id."""
    try:
        reg = model_registry(configs)
    except (FileNotFoundError, ImportError):
        reg = {}
    entry = reg.get(model)
    if entry:
        return entry.get("local_dir") or entry["hf_id"]
    return str(model)
