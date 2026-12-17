import json
import subprocess
import sys
from datetime import date

import pytest

from cradlecut import estimate
from cradlecut.pact import footprint, validate

from .conftest import ROOT

SPEC = {"part": "BRK-100", "quantity": 250,
        "material": {"factor": "steel/epd/nucor-frostproof-bar", "input_mass_kg": 2.4,
                     "finished_mass_kg": 1.1},
        "grid": {"source": "egrid", "region": "SRMW"},
        "process": [{"name": "mill", "model": "power_time", "power_kw": 1.2,
                     "cycle_time_min": 18}]}
DECL = {"reference_period": {"start": "2026-01-01", "end": "2026-12-31"},
        "fossil_carbon_content_kg": 0.0020, "ipcc_characterization_factors": ["AR5"],
        "cross_sectoral_standards": ["GHGP-Product"], "exempted_emissions_percent": 3}
CO = ("Example Machine Co", "urn:uuid:00000000-0000-4000-8000-000000000001")


def test_complete_declaration_passes_format_check(reg):
    spec = {**SPEC, "declaration": DECL}
    r = estimate(spec, reg, samples=300)
    doc, gaps = footprint(r, spec, *CO, created=date(2026, 12, 15))
    assert gaps == [] and validate(doc) == []
    pcf = doc["pcf"]
    assert pcf["declaredUnitOfMeasurement"] == "piece"
    assert float(pcf["pcfExcludingBiogenicUptake"]) == pytest.approx(r.kg_co2e, rel=1e-5)
    assert pcf["productMassPerDeclaredUnit"] == "1.1"
    assert pcf["referencePeriodEnd"] == "2026-12-31T23:59:59Z"
    assert pcf["geographyCountry"] == "US"
    data = doc["extensions"][0]["data"]
    assert data["orderQuantity"] == 250 and data["terms"][0]["name"] == "material"
    again, _ = footprint(r, spec, *CO, created=date(2026, 12, 15))
    assert again["id"] == doc["id"]


def test_missing_methodology_facts_are_gaps_not_guesses(reg):
    r = estimate(SPEC, reg, samples=300)
    doc, gaps = footprint(r, SPEC, "", "", created=date(2026, 12, 15))
    errors = validate(doc)
    for k in ("ipccCharacterizationFactors", "crossSectoralStandards", "fossilCarbonContent",
              "exemptedEmissionsPercent", "referencePeriodStart"):
        assert k not in doc["pcf"]
        assert any(k in g for g in gaps)
        assert any(k in e for e in errors)
    assert any("companyIds" in e for e in errors)
    assert "DRAFT" in doc["comment"]


def test_cli_estimate_pact(tmp_path):
    out = tmp_path / "brk.json"
    res = subprocess.run([sys.executable, "-m", "cradlecut", "--no-plugins", "estimate",
                          str(ROOT / "examples" / "bracket_customer_pcf.yaml"), "--format",
                          "pact", "--company", CO[0], "--company-id", CO[1], "--samples",
                          "200", "--out", str(out)], check=True, capture_output=True, text=True)
    doc = json.loads(out.read_text())
    assert doc["specVersion"] == "3.0.3" and validate(doc) == []
    assert "format check passes" in res.stderr
