"""Fetch each department's approved course page once. Rules: docs/scrape_policy.md.

python -m prereq.data.scrape CMSC MATH STAT ...
"""

import csv
import hashlib
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.robotparser import RobotFileParser

import requests

BASE = "https://academiccatalog.umd.edu"
UA = "umd-prereq-parser/0.1 (MSML 641 course project; ksahu@umd.edu)"
DELAY_S = 2.0
RAW = Path("data/raw/catalog")
LOG = Path("data/raw/scrape_log.csv")


def dept_url(dept):
    return f"{BASE}/undergraduate/approved-courses/{dept.lower()}/"


def scrape(depts):
    robots = RobotFileParser(f"{BASE}/robots.txt")
    robots.read()
    RAW.mkdir(parents=True, exist_ok=True)
    new_log = not LOG.exists()
    with LOG.open("a", newline="") as f:
        log = csv.writer(f)
        if new_log:
            log.writerow(["url", "status", "time", "sha256"])
        for dept in depts:
            out = RAW / f"{dept.upper()}.html"
            if out.exists():
                print(f"skip {dept}: already saved")
                continue
            url = dept_url(dept)
            if not robots.can_fetch(UA, url):
                sys.exit(f"robots.txt disallows {url}; stop and switch to umd.io")
            r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
            log.writerow(
                [
                    url,
                    r.status_code,
                    datetime.now(timezone.utc).isoformat(),
                    hashlib.sha256(r.content).hexdigest(),
                ]
            )
            f.flush()
            if r.ok:
                out.write_bytes(r.content)
                print(f"saved {out} ({len(r.content)} bytes)")
            else:
                print(f"{dept}: HTTP {r.status_code}, not saved")
            time.sleep(DELAY_S)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    scrape(sys.argv[1:])
