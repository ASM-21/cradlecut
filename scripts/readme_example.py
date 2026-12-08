"""The README's example output, recomputed for claimledger."""

from pathlib import Path

from cradlecut import Registry, estimate

ROOT = Path(__file__).resolve().parents[1]


def run() -> dict:
    r = estimate(ROOT / "examples" / "bracket_eaf_bar.yaml", Registry.default(plugins=False))
    return {"kg_co2e": r.kg_co2e, "p5": r.p5, "p95": r.p95,
            "material": r.contributions[0].kg_co2e, "mill": r.contributions[1].kg_co2e,
            "material_share": r.shares["material"], "mill_share": r.shares["mill"]}
