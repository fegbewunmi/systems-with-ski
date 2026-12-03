#!/usr/bin/env python3
"""Print the measured results of the last test run (results.json) as a table."""
import json
from pathlib import Path

res = json.loads((Path(__file__).parent / "results.json").read_text())
print(f"{'scenario':<46} {'naive':>11} {'resilient':>11}")
print("-" * 70)
for name in sorted(res, key=lambda s: (int(s.split('.')[0].rstrip('b')), s)):
    n, r = res[name].get("naive"), res[name].get("resilient")
    f = lambda x: "-" if x is None else f"{x['charges']} charge{'s' if x['charges'] != 1 else ''}"
    print(f"{name:<46} {f(n):>11} {f(r):>11}")
