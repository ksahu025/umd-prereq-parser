"""Which executor the scorer uses, next to which DSL.

Kshitij's src/prereq/executor.py wins as soon as it exists and Keegan's real dsl.py is also
in place. Until both are there, the stand-ins are used together, because the random
transcripts are built from the atom strings that dsl.atoms writes, and the two stand-ins agree
on that format.

When the real executor lands: its `universe` argument will be Kshitij's class, not the
SimpleUniverse that score.py builds from courses.jsonl. Swap the loader in score.run then.
"""

from __future__ import annotations

import importlib.util

from prereq.eval._dsl import USING_STUB

if not USING_STUB and importlib.util.find_spec("prereq.executor") is not None:
    from prereq import executor
else:
    from prereq.eval import executor_stub as executor

USING_EXECUTOR_STUB = executor.__name__.endswith("executor_stub")

__all__ = ["USING_EXECUTOR_STUB", "executor"]
