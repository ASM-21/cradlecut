"""Machine energy models. Each takes one process step from the part file and returns kWh
per part as a Range, with notes on where the numbers came from.

Tiers, best first: metered kWh, power x time, idle + cutting (E = P0 t + k V, fitted to your
own runs with `cradlecut fit`), nameplate x utilization (a last resort: on the author's
metered fleet, a nameplate estimate was off by +1080%).
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

from .model import Range

ALUMINUM_DENSITY = 2.70  # g/cm3, Al 6061 handbook value
STEEL_DENSITY = 7.85     # g/cm3, carbon steel handbook value


def _num_range(step: dict, key: str, default_pct: float, note: str,
               kind: str = "assumed") -> Range:
    v = step[key]
    if isinstance(v, dict):
        return Range.from_spec(float(v["mode"]), v)
    pct = step.get(f"{key}_range_pct", default_pct)
    return Range.pct(float(v), pct, pct, kind if f"{key}_range_pct" not in step else "assumed",
                     note)


def _machine(step: dict, reg) -> dict | None:
    mid = step.get("machine")
    if mid is None:
        return None
    if mid not in reg.machines:
        raise KeyError(f"no machine profile {mid!r}; run `cradlecut machines`")
    return reg.machines[mid]


def metered(step: dict, reg):
    if "kwh" not in step and "wh" in step:
        step = {**step, "kwh": float(step["wh"]) / 1000}
    r = _num_range(step, "kwh", 10, "run-to-run spread assumed +/-10%; set kwh_range_pct "
                                     "from your own repeat runs")
    return r, {"model": "metered", "tier": 1}, []


def power_time(step: dict, reg):
    t_h = float(step["cycle_time_min"]) / 60
    m = _machine(step, reg)
    if "power_kw" in step:
        p = _num_range(step, "power_kw", 15, "measured power assumed +/-15%")
        src = "power_kw in the part file"
    elif m is not None:
        p = Range.from_spec(float(m["mean_power_kw"]), m.get("range"))
        src = f"machine profile {m['id']}"
    else:
        raise ValueError("power_time needs power_kw or machine")
    warnings = []
    if m is not None and "power_kw" not in step:
        warnings.append(f"power from example profile {m['id']}; meter your own machine")
    return p.scaled(t_h), {"model": "power_time", "tier": 2, "power_source": src,
                           "cycle_time_min": step["cycle_time_min"]}, warnings


def idle_plus_cutting(step: dict, reg):
    """E = P0 * t + k * V. P0 in kW, t in h, k in kJ/cm3, V in cm3."""
    fit = {}
    if "fit" in step:
        fit = json.loads(Path(step["fit"]).read_text())
    m = _machine(step, reg)
    p0_mode = step.get("p0_kw", fit.get("p0_kw", m.get("idle_power_kw") if m else None))
    k_mode = step.get("k_kj_per_cm3", fit.get("k_kj_per_cm3"))
    if p0_mode is None or k_mode is None:
        raise ValueError("idle_plus_cutting needs p0_kw and k_kj_per_cm3 (or a fit file); "
                         "there is no safe literature default for k, so fit it from your runs")
    if "p0_range" in fit and "p0_kw" not in step:
        p0 = Range(*fit["p0_range"], kind="reported", note="+/-2 SE of the fit")
        k = Range(*fit["k_range"], kind="reported", note="+/-2 SE of the fit")
    else:
        p0 = Range.pct(float(p0_mode), 10, 10, "assumed", "idle power assumed +/-10%")
        k = Range.pct(float(k_mode), 25, 25, "assumed", "specific cutting energy assumed +/-25%")
    t_h = float(step["cycle_time_min"]) / 60
    vol = step.get("removed_volume_cm3")
    if vol is None:
        rho = float(step.get("density_g_cm3", ALUMINUM_DENSITY))
        vol = float(step["removed_mass_kg"]) * 1000 / rho
    vol = float(vol)
    lo = p0.low * t_h + k.low * vol / 3600
    mo = p0.mode * t_h + k.mode * vol / 3600
    hi = p0.high * t_h + k.high * vol / 3600
    kind = "reported" if p0.kind == k.kind == "reported" else "assumed"
    return (Range(lo, mo, hi, kind, "P0 t + k V"),
            {"model": "idle_plus_cutting", "tier": 3, "p0_kw": p0.mode,
             "k_kj_per_cm3": k.mode, "removed_volume_cm3": round(vol, 3),
             "idle_share": round(p0.mode * t_h / mo, 4) if mo else None}, [])


def nameplate(step: dict, reg):
    m = _machine(step, reg)
    kw = float(step.get("nameplate_kw", 0))
    if not kw:
        raise ValueError("nameplate needs nameplate_kw")
    u = step.get("utilization", m.get("utilization_of_nameplate") if m else None)
    warnings = ["nameplate x utilization is the weakest tier; meter the machine if you can"]
    if u is None:
        u = 1.0
        warnings.append("no utilization given, so full nameplate is used: expect a large "
                        "overestimate (the author's fleet measured +1080% at nameplate)")
    t_h = float(step["cycle_time_min"]) / 60
    mode = kw * float(u) * t_h
    r = Range(mode * 0.4, mode, mode * 2.0, "assumed",
              "nameplate tier: utilization varies by job; range assumed 0.4x to 2x")
    return r, {"model": "nameplate", "tier": 4, "nameplate_kw": kw, "utilization": u}, warnings


def register_builtins(reg) -> None:
    for name, fn in (("metered", metered), ("power_time", power_time),
                     ("idle_plus_cutting", idle_plus_cutting), ("nameplate", nameplate)):
        reg.add_energy_model(name, fn)


# -- fitting P0 and k from your own runs --------------------------------------------------

def fit_runs(path: str | Path) -> dict:
    """Least squares through the origin for kWh = P0 * hours + k * cm3 / 3600.

    CSV columns: cycle_time_min, removed_volume_cm3 (or removed_mass_kg and density_g_cm3),
    kwh (or wh). One row per metered run or per program.
    """
    xs, ys = [], []
    # utf-8-sig: Excel's "CSV UTF-8" puts a byte-order mark before the first column name.
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(r for r in fh if not r.startswith("#")):
            t = float(row["cycle_time_min"]) / 60
            if row.get("removed_volume_cm3"):
                v = float(row["removed_volume_cm3"])
            else:
                v = float(row["removed_mass_kg"]) * 1000 / float(row.get("density_g_cm3")
                                                                 or ALUMINUM_DENSITY)
            e = float(row["kwh"]) if row.get("kwh") else float(row["wh"]) / 1000
            xs.append((t, v / 3600))
            ys.append(e)
    n = len(ys)
    if n < 3:
        raise ValueError("need at least 3 runs to fit two parameters")
    s11 = sum(a * a for a, _ in xs)
    s12 = sum(a * b for a, b in xs)
    s22 = sum(b * b for _, b in xs)
    s1y = sum(a * y for (a, _), y in zip(xs, ys))
    s2y = sum(b * y for (_, b), y in zip(xs, ys))
    det = s11 * s22 - s12 * s12
    if det <= 0:
        raise ValueError("runs do not separate time from removed volume; vary both")
    p0 = (s22 * s1y - s12 * s2y) / det
    k = (s11 * s2y - s12 * s1y) / det
    resid = [y - (p0 * a + k * b) for (a, b), y in zip(xs, ys)]
    dof = max(n - 2, 1)
    s2 = sum(r * r for r in resid) / dof
    se_p0 = math.sqrt(s2 * s22 / det)
    se_k = math.sqrt(s2 * s11 / det)
    ybar = sum(ys) / n
    ss_tot = sum((y - ybar) ** 2 for y in ys)
    r2 = 1 - sum(r * r for r in resid) / ss_tot if ss_tot else float("nan")
    mape = sum(abs(r) / y for r, y in zip(resid, ys) if y) / n * 100
    return {
        "runs": n, "p0_kw": p0, "k_kj_per_cm3": k,
        "p0_range": [max(p0 - 2 * se_p0, 0.0), p0, p0 + 2 * se_p0],
        "k_range": [max(k - 2 * se_k, 0.0), k, k + 2 * se_k],
        "r2": r2, "mean_abs_pct_error": mape,
        "model": "kWh = P0[kW] * hours + k[kJ/cm3] * cm3 / 3600",
    }
