"""Text normalization shared by baseline prerequisite tools."""

from __future__ import annotations

import re


def clean_text(s: str) -> str:
    """Normalize whitespace and spacing around prerequisite punctuation."""
    text = re.sub(r"\s+", " ", s)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+([),;.])", r"\1", text)
    text = text.strip()
    text = re.sub(r"^Prerequisite:\s*", "", text, flags=re.IGNORECASE)
    if text.endswith("."):
        text = text[:-1]
    return text.strip()
