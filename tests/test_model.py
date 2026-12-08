import random

import pytest

from cradlecut import Range


def test_range_order_enforced():
    with pytest.raises(ValueError):
        Range(2, 1, 3)


def test_pct_and_sample_bounds():
    r = Range.pct(10, 20, 30)
    assert (r.low, r.mode, r.high) == pytest.approx((8, 10, 13))
    rng = random.Random(0)
    xs = [r.sample(rng) for _ in range(2000)]
    assert min(xs) >= 8 and max(xs) <= 13


def test_from_spec_absolute_and_exact():
    assert Range.from_spec(1.24, {"low": 1.0268, "high": 1.58376, "kind": "reported"}).kind == \
        "reported"
    assert Range.from_spec(5.0, None).kind == "exact"
