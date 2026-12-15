import csv
import io
import subprocess
import sys

import pytest

from cradlecut import estimate
from cradlecut.jobs import TEMPLATE, read_jobs


def test_template_groups_rows_into_parts():
    specs = read_jobs(io.StringIO(TEMPLATE))
    assert [s["part"] for s in specs] == ["BRK-100", "LID-7", "VLV-316"]
    brk = specs[0]
    assert brk["quantity"] == 250
    assert [p["name"] for p in brk["process"]] == ["10-saw", "20-mill", "30-drill-tap"]
    assert [p["model"] for p in brk["process"]] == ["power_time"] * 3
    assert specs[1]["process"][0]["model"] == "metered"
    assert brk["material"]["mill"].startswith("Nucor")
    assert brk["grid"] == {"source": "egrid", "region": "SRMW"}


def test_job_row_matches_the_same_part_file(reg):
    rows = ("part,quantity,factor,input_mass_kg,region,op,power_kw,cycle_time_min\n"
            "P1,10,steel/route/bf_bof,2.0,RFCE,mill,1.2,15\n")
    spec = read_jobs(io.StringIO(rows))[0]
    a = estimate(spec, reg, samples=300)
    b = estimate({"part": "P1", "quantity": 10,
                  "material": {"factor": "steel/route/bf_bof", "input_mass_kg": 2.0},
                  "grid": {"source": "egrid", "region": "RFCE"},
                  "process": [{"name": "mill", "model": "power_time", "power_kw": 1.2,
                               "cycle_time_min": 15}]}, reg, samples=300)
    assert a.kg_co2e == pytest.approx(b.kg_co2e)


def test_region_flag_and_constant_grid():
    rows = ("part,input_mass_kg,kwh,grid_kg_per_kwh,grid_source\n"
            "A,1,0.5,,\n"
            "B,1,0.5,0.3,my utility 2025 tariff sheet\n")
    with pytest.raises(ValueError, match="no region"):
        read_jobs(io.StringIO(rows))
    a, b = read_jobs(io.StringIO(rows), region="SRMW", grid_release="rev1")
    assert a["grid"] == {"source": "egrid", "region": "SRMW", "release": "rev1"}
    assert b["grid"] == {"source": "constant", "kg_co2e_per_kwh": 0.3,
                         "source_title": "my utility 2025 tariff sheet"}


def test_errors_name_the_row():
    with pytest.raises(ValueError, match="row 2"):
        read_jobs(io.StringIO("part,input_mass_kg,region,kwh\nA,two,RFCE,1\n"))
    with pytest.raises(ValueError, match="no input_mass_kg"):
        read_jobs(io.StringIO("part,region,kwh\nA,RFCE,1\n"))
    with pytest.raises(ValueError, match="operation row needs"):
        read_jobs(io.StringIO("part,input_mass_kg,region,cycle_time_min\nA,1,RFCE,5\n"))


def test_headers_are_case_insensitive_and_extra_columns_ignored():
    rows = ("Part,Qty Note,Input_Mass_kg,Region,KWH\n"
            "A,ignore me,1.5,RFCE,0.4\n")
    s = read_jobs(io.StringIO(rows))[0]
    assert s["material"]["input_mass_kg"] == 1.5 and s["process"][0]["kwh"] == 0.4


def test_cli_jobs_csv_and_markdown(tmp_path):
    jl = tmp_path / "jobs.csv"
    subprocess.run([sys.executable, "-m", "cradlecut", "--no-plugins", "jobs", "--template",
                    "--out", str(jl)], check=True)
    out = subprocess.run([sys.executable, "-m", "cradlecut", "--no-plugins", "jobs", str(jl),
                          "--format", "csv", "--samples", "200"],
                         check=True, capture_output=True, text=True).stdout
    rows = list(csv.DictReader(io.StringIO(out)))
    assert [r["part"] for r in rows] == ["BRK-100", "LID-7", "VLV-316"]
    assert float(rows[0]["order_kg_co2e"]) == pytest.approx(
        250 * float(rows[0]["kg_co2e_per_part"]), rel=1e-3)
    assert rows[2]["flagged_default"] == "1"
    md = subprocess.run([sys.executable, "-m", "cradlecut", "--no-plugins", "jobs", str(jl),
                         "--samples", "200"], check=True, capture_output=True, text=True).stdout
    assert "All orders:" in md and "VLV-316" in md and "stock factor" in md
