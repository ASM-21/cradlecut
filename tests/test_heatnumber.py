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


def test_heatnumber_file_names():
    for n in ("pact-PO1-1.json", "out/pact/BRK-100.pact.json", "SHAFT-9.pact-draft.json"):
        assert heatnumber.is_pact_name(n)
    for n in ("certificate.json", "summary.json", "pact.csv"):
        assert not heatnumber.is_pact_name(n)


def test_job_output_folder_gives_one_part_per_pact(reg):
    got = heatnumber.load_all(FIX / "heatnumber_job")
    assert [g["part"] for g in got] == ["BRK-100", "SHAFT-9"]
    shaft = got[1]["material"]
    assert shaft["grade"] == "316L" and shaft["input_mass_kg"] == 4.2
    warns = shaft["_heatnumber"]["warnings"]
    assert any("PROVISIONAL" in w for w in warns) and any("draft" in w for w in warns)
    r = estimate({"material": shaft, "grid": {"region": "RFCE"},
                  "process": [{"model": "metered", "kwh": 0.5}]}, reg, samples=300)
    # 316L: heatnumber's carbon-steel factor is set aside for the stainless ladder
    assert r.contributions[0].inputs["kg_co2e_per_kg"].mode == pytest.approx(3.70)
    assert any("PROVISIONAL" in w for w in r.warnings)


def test_packet_zip_with_several_po_lines(tmp_path):
    import json
    import zipfile

    pact = json.loads((FIX / "pact-PO1-1.json").read_text())
    second = json.loads(json.dumps(pact))
    second["extensions"][0]["data"]["partNumber"] = "BRK-200"
    cert = json.loads((FIX / "certificate.json").read_text())
    cert["fields"]["mill_name"]["review_status"] = "needs_review"
    z = tmp_path / "packet.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("certificate.json", json.dumps(cert))
        f.writestr("pact-PO1-1.json", json.dumps(pact))
        f.writestr("pact-PO1-2.json", json.dumps(second))
        f.writestr("record.html", "<html></html>")
    got = heatnumber.load_all(z)
    assert [g["part"] for g in got] == ["BRK-100", "BRK-200"]
    for g in got:
        assert g["material"]["mill"] == "Nucor Steel Marion, OH"
        assert g["material"]["grade"] == "1018"
        assert any("await review" in w for w in g["material"]["_heatnumber"]["warnings"])
    assert heatnumber.load(z)["part"] == "BRK-100"


def test_cli_from_heatnumber_out_dir(tmp_path):
    d = tmp_path / "parts"
    subprocess.run([sys.executable, "-m", "cradlecut", "--no-plugins", "from-heatnumber",
                    str(FIX / "heatnumber_job"), "--template",
                    str(ROOT / "examples" / "heatnumber_template.yaml"), "--out-dir", str(d)],
                   check=True)
    files = sorted(p.name for p in d.iterdir())
    assert files == ["BRK-100.yaml", "SHAFT-9.yaml"]
    res = subprocess.run([sys.executable, "-m", "cradlecut", "--no-plugins", "from-heatnumber",
                          str(FIX / "heatnumber_job"), "--out", str(tmp_path / "x.yaml")],
                         capture_output=True, text=True)
    assert res.returncode != 0 and "--out-dir" in res.stderr
