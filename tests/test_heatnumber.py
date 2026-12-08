import subprocess
import sys

import pytest
import yaml

from cradlecut import estimate
from cradlecut.hooks import heatnumber

from .conftest import FIX, ROOT


def test_certificate_sets_mill_and_route(reg):
    got = heatnumber.load(FIX / "certificate.json")
    m = got["material"]
    assert m["mill"] == "Nucor Steel Marion, OH"
    assert m["_heatnumber"]["heat_number"] == "H12345"
    r = estimate({"material": {**m, "input_mass_kg": 2.0},
                  "grid": {"region": "RFCE"},
                  "process": [{"model": "metered", "kwh": 0.3}]}, reg, samples=300)
    assert r.contributions[0].provenance["tier"] == "route"


def test_pact_carries_factor_and_mass():
    got = heatnumber.load(FIX / "pact-PO1-1.json")
    assert got["part"] == "BRK-100"
    m = got["material"]
    assert m["kg_co2e_per_kg"] == 1.43 and m["input_mass_kg"] == 2.4
    assert m["tier"] == "heatnumber:usitc_average"


def test_zip_drops_flagged_default_when_mill_known(reg):
    got = heatnumber.load(FIX / "package_default.zip")
    m = got["material"]
    assert "kg_co2e_per_kg" not in m
    assert m["_heatnumber"]["dropped_default_kg_co2e_per_kg"] == 2.62
    r = estimate({"material": m, "grid": {"region": "RFCE"},
                  "process": [{"model": "metered", "kwh": 0.3}]}, reg, samples=300)
    assert r.contributions[0].inputs["kg_co2e_per_kg"].mode == pytest.approx(0.71)


def test_bad_input(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{}")
    with pytest.raises(ValueError):
        heatnumber.load(p)


def test_cli_from_heatnumber(tmp_path):
    out = tmp_path / "part.yaml"
    subprocess.run([sys.executable, "-m", "cradlecut", "--no-plugins", "from-heatnumber",
                    str(FIX / "pact-PO1-1.json"), "--template",
                    str(ROOT / "examples" / "heatnumber_template.yaml"), "--out", str(out)],
                   check=True)
    spec = yaml.safe_load(out.read_text())
    assert spec["part"] == "BRK-100" and spec["process"][0]["name"] == "mill"
    assert estimate(out, samples=200).kg_co2e > 0
