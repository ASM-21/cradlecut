"""Monte Carlo over triangular inputs, and first-order variance shares by binning."""

from __future__ import annotations

import random
from typing import Callable

from .model import Range


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        raise ValueError("no samples")
    i = p * (len(sorted_vals) - 1)
    lo = int(i)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (i - lo)


def run(inputs: dict[str, Range], fn: Callable[[dict[str, float]], float], n: int = 5000,
        seed: int = 0) -> tuple[list[float], dict[str, list[float]]]:
    rng = random.Random(seed)
    names = sorted(inputs)
    draws: dict[str, list[float]] = {k: [] for k in names}
    out = []
    for _ in range(n):
        x = {k: inputs[k].sample(rng) for k in names}
        for k in names:
            draws[k].append(x[k])
        out.append(fn(x))
    return out, draws


def variance_shares(y: list[float], draws: dict[str, list[float]], bins: int = 20) -> dict:
    """Share of Var(y) explained by each input alone: Var(E[y | x_i]) / Var(y), estimated
    by sorting on x_i and averaging y within equal-count bins. First-order only; shares can
    sum to a little under or over 1 when inputs interact."""
    n = len(y)
    mean = sum(y) / n
    var = sum((v - mean) ** 2 for v in y) / n
    shares = {}
    for k, xs in draws.items():
        if var == 0 or min(xs) == max(xs):
            shares[k] = 0.0
            continue
        order = sorted(range(n), key=xs.__getitem__)
        size = n / bins
        acc = 0.0
        for b in range(bins):
            idx = order[int(b * size):int((b + 1) * size)]
            if not idx:
                continue
            m = sum(y[i] for i in idx) / len(idx)
            acc += len(idx) * (m - mean) ** 2
        shares[k] = acc / n / var
    return shares
