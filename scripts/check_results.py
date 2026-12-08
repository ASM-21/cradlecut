"""Rerun the study and compare with the pinned results/*.json. Exit 1 on any drift."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from cradlecut import Registry
from cradlecut.study import rules_of_thumb

ROOT = Path(__file__).resolve().parents[1]


def diff(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        out = [f"{path}: key set differs" ] if set(a) != set(b) else []
        for k in set(a) & set(b):
            out += diff(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} vs {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in diff(x, y, f"{path}[{i}]")]
    if isinstance(a, float) or isinstance(b, float):
        return [] if math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12) else [f"{path}: {a} vs {b}"]
    return [] if a == b else [f"{path}: {a!r} vs {b!r}"]


def main() -> int:
    fresh = rules_of_thumb.run_all(Registry.default(plugins=False))
    problems = []
    for name, data in fresh.items():
        p = ROOT / "results" / f"{name}.json"
        if not p.exists():
            problems.append(f"missing {p.name}")
            continue
        problems += [f"{name}{d}" for d in diff(json.loads(json.dumps(data)),
                                               json.loads(p.read_text()))]
    for line in problems:
        print(line)
    print("results reproduce" if not problems else f"{len(problems)} differences")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
