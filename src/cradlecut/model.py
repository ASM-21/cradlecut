"""Small value types: a triangular range, one contribution, one result."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

KINDS = ("exact", "reported", "assumed")


@dataclass(frozen=True)
class Range:
    """A triangular distribution (low, mode, high) with where its spread came from.

    kind is 'reported' when the spread comes from the source itself (for example the lowest
    and highest mill in an EPD), 'assumed' when cradlecut or the user set it, and 'exact'
    when there is no spread.
    """

    low: float
    mode: float
    high: float
    kind: str = "assumed"
    note: str = ""

    def __post_init__(self) -> None:
        if not self.low <= self.mode <= self.high:
            raise ValueError(f"need low <= mode <= high, got {self.low}, {self.mode}, {self.high}")
        if self.kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {self.kind!r}")

    @classmethod
    def exact(cls, value: float, note: str = "") -> Range:
        return cls(value, value, value, "exact", note)

    @classmethod
    def pct(cls, mode: float, low_pct: float, high_pct: float | None = None,
            kind: str = "assumed", note: str = "") -> Range:
        high_pct = low_pct if high_pct is None else high_pct
        return cls(mode * (1 - low_pct / 100), mode, mode * (1 + high_pct / 100), kind, note)

    @classmethod
    def from_spec(cls, mode: float, spec: dict | None, default: Range | None = None) -> Range:
        """Build from a YAML range spec: {low, high} absolute or {low_pct, high_pct}."""
        if not spec:
            return default if default is not None else cls.exact(mode)
        kind = spec.get("kind", "assumed")
        note = spec.get("note", "")
        if "low" in spec or "high" in spec:
            lo = float(spec.get("low", mode))
            hi = float(spec.get("high", mode))
            return cls(min(lo, mode), mode, max(hi, mode), kind, note)
        return cls.pct(mode, float(spec.get("low_pct", 0)), spec.get("high_pct"), kind, note)

    def scaled(self, k: float) -> Range:
        return Range(self.low * k, self.mode * k, self.high * k, self.kind, self.note)

    def sample(self, rng: random.Random) -> float:
        if self.low == self.high:
            return self.mode
        return rng.triangular(self.low, self.high, self.mode)

    @property
    def mean(self) -> float:
        return (self.low + self.mode + self.high) / 3

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Contribution:
    """One term of the footprint: material, or one process step."""

    name: str
    stage: str  # 'material' or 'process'
    kg_co2e: float  # point estimate: product of the modes
    inputs: dict[str, Range]
    provenance: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"name": self.name, "stage": self.stage, "kg_co2e": self.kg_co2e,
                "inputs": {k: v.to_dict() for k, v in self.inputs.items()},
                "provenance": self.provenance}


@dataclass
class Result:
    part: str
    quantity: int
    kg_co2e: float  # point estimate per part
    p5: float
    p50: float
    p95: float
    contributions: list[Contribution]
    variance_shares: dict[str, float]
    shares: dict[str, float]
    metrics: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    boundary: str = ""
    samples: int = 0
    seed: int = 0

    def to_dict(self) -> dict:
        return {
            "part": self.part, "quantity": self.quantity, "boundary": self.boundary,
            "per_part": {"kg_co2e": self.kg_co2e, "p5": self.p5, "p50": self.p50,
                         "p95": self.p95},
            "batch": {"kg_co2e": self.kg_co2e * self.quantity, "p5": self.p5 * self.quantity,
                      "p50": self.p50 * self.quantity, "p95": self.p95 * self.quantity},
            "shares": self.shares, "variance_shares": self.variance_shares,
            "metrics": self.metrics,
            "contributions": [c.to_dict() for c in self.contributions],
            "warnings": self.warnings, "monte_carlo": {"samples": self.samples,
                                                       "seed": self.seed},
        }
