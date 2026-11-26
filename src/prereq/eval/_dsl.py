"""One place that decides which DSL module the scorer uses.

Keegan's src/prereq/dsl.py wins as soon as it exists. Until then the stand-in in
dsl_stub.py is used, and USING_STUB tells callers to say so.
"""

from __future__ import annotations

import importlib.util

if importlib.util.find_spec("prereq.dsl") is not None:
    from prereq import dsl
else:
    from prereq.eval import dsl_stub as dsl

USING_STUB = dsl.__name__.endswith("dsl_stub")

__all__ = ["USING_STUB", "dsl"]
