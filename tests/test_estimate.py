import json
import subprocess
import sys

import pytest

from cradlecut import estimate
from cradlecut.export import to_csv, to_markdown

from .conftest import ROOT

EX = ROOT / "examples"


@pytest.mark.parametrize("name", ["bracket_eaf_bar", "flange_bfbof_plate",
                                  "unknown_route_steel", "pump_lid_aluminum",
                                  "pump_body_fitted"])
def test_examples_run_and_bracket_point(name, reg):
    r = estimate(EX / f"{name}.yaml", reg, samples=2000)
    assert r.p5 <= r.p50 <= r.p95
    assert r.p5 <= r.kg_co2e * 1.05 and r.kg_co2e <= r.p95 * 1.05
    assert sum(r.shares.values()) == pytest.approx(1, abs=1e-3)
    assert "Boundary" in to_markdown(r)


def test_point_estimate_is_hand_checkable(reg):
    spec = {"part": "x", "material": {"factor": "steel/route/bf_bof", "input_mass_kg": 2.0},
            "grid": {"source": "constant", "kg_co2e_per_kwh": 0.5, "source": "constant"},
            "process": [{"name": "m", "model": "metered", "kwh": 1.0}]}
    spec["grid"] = {"source": "constant", "kg_co2e_per_kwh": 0.5}
    r = estimate(spec, reg, samples=500)
    assert r.kg_co2e == pytest.approx(2.0 * 2.66 + 0.5)


def test_seeded_monte_carlo_is_reproducible(reg):
    a = estimate(EX / "bracket_eaf_bar.yaml", reg, samples=1000, seed=7)
    b = estimate(EX / "bracket_eaf_bar.yaml", reg, samples=1000, seed=7)
    assert a.p95 == b.p95


def test_material_dominates_variance_for_bfbof(reg):
    r = estimate(EX / "flange_bfbof_plate.yaml", reg, samples=3000)
    top = next(iter(r.variance_shares))
    assert top == "material.factor" and r.variance_shares[top] > 0.9


def test_chip_metrics(reg):
    r = estimate(EX / "pump_lid_aluminum.yaml", reg, samples=500)
    assert r.metrics["chip_fraction"] == pytest.approx(1 - 0.070 / 0.518, abs=1e-4)
    assert any("chips" in w for w in r.warnings)


def test_csv_export(reg):
    rows = to_csv([estimate(EX / "bracket_eaf_bar.yaml", reg, samples=300)]).splitlines()
    assert rows[0].startswith("part,") and rows[1].startswith("BRK-100,")


def test_cli_json(tmp_path):
    out = tmp_path / "r.json"
    subprocess.run([sys.executable, "-m", "cradlecut", "--no-plugins", "estimate",
                    str(EX / "bracket_eaf_bar.yaml"), "--format", "json", "--samples", "300",
                    "--out", str(out)], check=True)
    d = json.loads(out.read_text())
    assert d["part"] == "BRK-100" and d["batch"]["kg_co2e"] == pytest.approx(
        d["per_part"]["kg_co2e"] * 250)
