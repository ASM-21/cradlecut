import pytest

from cradlecut.energy import fit_runs, idle_plus_cutting, metered, nameplate, power_time
from cradlecut.grid import LB_PER_MWH_TO_KG_PER_KWH, Egrid, Hourly

from .conftest import FIX, ROOT


def test_metered_wh(reg):
    r, prov, _ = metered({"wh": 328.7}, reg)
    assert r.mode == pytest.approx(0.3287)


def test_power_time_profile(reg):
    r, _, w = power_time({"machine": "vmc-3axis-metered-example", "cycle_time_min": 60}, reg)
    assert r.mode == pytest.approx(1.135)
    assert w


def test_nameplate_without_utilization_warns(reg):
    r, _, w = nameplate({"nameplate_kw": 15, "cycle_time_min": 60}, reg)
    assert r.mode == 15 and any("1080" in x for x in w)


def test_fit_recovers_known_parameters(tmp_path):
    p0, k = 0.45, 1.8
    rows = ["cycle_time_min,removed_volume_cm3,kwh"]
    for t, v in [(10, 20), (20, 200), (30, 80), (15, 300), (40, 150)]:
        rows.append(f"{t},{v},{p0 * t / 60 + k * v / 3600}")
    f = tmp_path / "runs.csv"
    f.write_text("\n".join(rows))
    out = fit_runs(f)
    assert out["p0_kw"] == pytest.approx(p0) and out["k_kj_per_cm3"] == pytest.approx(k)


def test_fit_needs_variation(tmp_path):
    f = tmp_path / "runs.csv"
    f.write_text("cycle_time_min,removed_volume_cm3,kwh\n10,10,0.1\n20,20,0.2\n30,30,0.3\n")
    with pytest.raises(ValueError):
        fit_runs(f)


def test_idle_plus_cutting_from_fit_file(reg):
    r, prov, _ = idle_plus_cutting({"fit": str(ROOT / "examples" / "runs_fit.json"),
                                    "cycle_time_min": 30, "removed_volume_cm3": 100}, reg)
    assert r.kind == "reported" and 0 < prov["idle_share"] < 1


def test_idle_plus_cutting_refuses_without_k(reg):
    with pytest.raises(ValueError, match="no safe literature default"):
        idle_plus_cutting({"p0_kw": 0.4, "cycle_time_min": 10, "removed_volume_cm3": 5}, reg)


def test_egrid_rev2_default_and_rev1(reg):
    r2, prov, _ = Egrid().factor({"region": "RFCE"}, reg)
    assert prov["pack"] == "egrid2023-rev2"
    assert r2.mode == pytest.approx(599.2 * LB_PER_MWH_TO_KG_PER_KWH)
    r1, _, _ = Egrid().factor({"region": "RFCE", "release": "rev1"}, reg)
    assert r1.mode == pytest.approx(597.00 * LB_PER_MWH_TO_KG_PER_KWH)
    with pytest.raises(KeyError):
        Egrid().factor({"region": "XXXX"}, reg)


def test_egrid_tables_cover_same_regions(reg):
    a = set(reg.grid_tables["egrid2023-rev1"]["regions"])
    b = set(reg.grid_tables["egrid2023-rev2"]["regions"])
    assert a == b and len(a) == 28
    for t in (reg.grid_tables["egrid2023-rev1"], reg.grid_tables["egrid2023-rev2"]):
        for row in t["regions"].values():
            assert row["co2"] <= row["co2e"]


def test_hourly_schedule(reg):
    path = str(FIX / "hourly_small.csv")
    r, prov, _ = Hourly().factor({"path": path, "schedule": {"hours": [7, 15],
                                                             "weekdays_only": True}}, reg)
    assert prov["hours_used"] == 3 and r.mode == pytest.approx(0.5)
    r_all, _, _ = Hourly().factor({"path": path}, reg)
    assert r_all.mode == pytest.approx(0.54)


def test_hourly_schedule_overnight_shift_wraps_midnight(reg):
    # A third shift written as [22, 6] runs 22:00 to 05:59. Only the 02:00 row (0.30) is in it.
    path = str(FIX / "hourly_small.csv")
    r, prov, _ = Hourly().factor({"path": path, "schedule": {"hours": [22, 6]}}, reg)
    assert prov["hours_used"] == 1 and r.mode == pytest.approx(0.30)
    with pytest.raises(ValueError, match="between 0 and 24"):
        Hourly().factor({"path": path, "schedule": {"hours": [22, 30]}}, reg)


def test_hourly_builtin_oge(reg):
    r, prov, _ = Hourly().factor({"path": "builtin:oge_miso_2024-07.csv"}, reg)
    assert prov["hours_used"] == 744
    assert "adjusted" in prov["column"]


def test_csv_saved_by_excel_with_byte_order_mark(tmp_path, reg):
    # Excel's "CSV UTF-8 (Comma delimited)" starts the file with a byte-order mark. Before, the
    # first column name came through as "\ufeffcycle_time_min" and both readers failed.
    bom = b"\xef\xbb\xbf"
    runs = tmp_path / "runs.csv"
    runs.write_bytes(bom + (ROOT / "examples" / "runs.csv").read_bytes())
    assert fit_runs(runs)["runs"] == fit_runs(ROOT / "examples" / "runs.csv")["runs"]
    hourly = tmp_path / "hourly.csv"
    hourly.write_bytes(bom + (FIX / "hourly_small.csv").read_bytes())
    r, _, _ = Hourly().factor({"path": str(hourly)}, reg)
    assert r.mode == pytest.approx(0.54)
