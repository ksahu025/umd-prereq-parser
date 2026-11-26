"""A minimal course universe: the set of course codes a WILD node can match.

equiv.py only needs one method from a universe:

    wild(dept, min_level, max_level) -> list[str]

Kshitij's executor needs the same method, so his Universe class can subclass this one
or just implement the same method. The course number is read from the code, so MATH461
is level 461 and falls inside WILD(MATH, 400, 499).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

CODE = re.compile(r"^([A-Z]{4})(\d{3})([A-Z]*)$")


class SimpleUniverse:
    def __init__(self, codes):
        self.codes = sorted(set(codes))

    @classmethod
    def from_jsonl(cls, path):
        codes = []
        with Path(path).open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    codes.append(json.loads(line)["code"])
        return cls(codes)

    def wild(self, dept, min_level, max_level):
        out = []
        for code in self.codes:
            m = CODE.match(code)
            if m and m.group(1) == dept and min_level <= int(m.group(2)) <= max_level:
                out.append(code)
        return out

    def __contains__(self, code):
        return code in self.codes

    def __len__(self):
        return len(self.codes)
