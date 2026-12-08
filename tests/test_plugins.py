import pytest

from cradlecut import Range, Registry, estimate


class FlatGrid:
    def factor(self, spec, reg):
        return Range.pct(0.3, 5), {"source": "flat"}, []


def spindle_log(step, reg):
    return Range.pct(float(step["kwh"]), 5, kind="reported"), {"model": "spindle_log"}, []


def test_custom_grid_and_energy_model():
    reg = Registry.default(plugins=False)
    reg.add_grid_source("flat", FlatGrid())
    reg.add_energy_model("spindle_log", spindle_log)
    r = estimate({"material": {"route": "eaf", "input_mass_kg": 1.0},
                  "grid": {"source": "flat"},
                  "process": [{"model": "spindle_log", "kwh": 2.0}]}, reg, samples=200)
    assert r.kg_co2e == pytest.approx(0.71 + 0.6)


def test_unknown_names_fail_clearly():
    reg = Registry.default(plugins=False)
    with pytest.raises(KeyError, match="energy model"):
        estimate({"material": {"route": "eaf", "input_mass_kg": 1},
                  "grid": {"region": "US"}, "process": [{"model": "nope"}]}, reg)
    with pytest.raises(KeyError, match="grid source"):
        estimate({"material": {"route": "eaf", "input_mass_kg": 1},
                  "grid": {"source": "nope"}, "process": [{"model": "metered", "kwh": 1}]}, reg)


def test_env_packs(tmp_path, monkeypatch):
    p = tmp_path / "m.yaml"
    p.write_text("pack: m\nmachines:\n  - {id: my-vmc, mean_power_kw: 2.0}\n")
    monkeypatch.setenv("CRADLECUT_PACKS", str(p))
    assert "my-vmc" in Registry.default(plugins=False).machines
