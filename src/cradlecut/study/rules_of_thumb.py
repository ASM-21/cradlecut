"""Rules of thumb, tested.

Four things shop people say about the carbon of a machined part, checked against public
factors (worldsteel, mill EPDs, Aluminum Association EPDs, eGRID2023 rev2) and one metered
machining fleet. Every number in docs/FINDINGS.md comes from results/*.json written here.

A  "Machining energy is noise next to the material."
B  "Pick a cleaner grid" versus "pick a cleaner mill": which moves the part more?
C  "Nameplate power is good enough."
D  "Chips are free."
"""

from __future__ import annotations

from ..estimate import estimate
from ..grid import LB_PER_MWH_TO_KG_PER_KWH, Hourly
from ..registry import Registry

FLEET_POWER_KW = 1.135        # author's metered fleet mean, see data/machines
FLEET_UTILIZATION = 0.085     # mean power / nameplate on the same fleet
MATERIALS = [
    ("steel/epd/nucor-frostproof-bar", "EAF bar (Nucor Frostproof EPD)"),
    ("steel/route/scrap_eaf", "scrap EAF route average (worldsteel, crude)"),
    ("steel/epd/nucor-hot-rolled-sheet", "EAF hot-rolled sheet (Nucor EPD avg)"),
    ("steel/epd/aisc-fabricated-plate", "fabricated plate (AISC EPD)"),
    ("steel/epd/cliffs-burns-harbor-hrc", "BF-BOF hot-rolled coil (Cliffs Burns Harbor)"),
    ("steel/route/bf_bof", "BF-BOF route average (worldsteel, crude)"),
    ("aluminum/epd/na-secondary-ingot", "secondary Al ingot (AA EPD)"),
    ("aluminum/epd/na-primary-ingot", "primary Al ingot (AA EPD)"),
]
GRIDS = ["NYUP", "CAMX", "RFCE", "US", "RFCW", "SRMW", "MROE", "HIOA"]
MINUTES_PER_KG = [1, 2, 5, 10, 20, 40, 60]
THRESHOLDS = [0.05, 0.10]


def _grid(reg: Registry, region: str) -> float:
    t = reg.grid_tables[reg.default_grid_table()]
    return float(t["regions"][region]["co2e"]) * LB_PER_MWH_TO_KG_PER_KWH


def breakeven_minutes_per_kg(f: float, g: float, share: float,
                             p_kw: float = FLEET_POWER_KW) -> float:
    """Machine minutes per kg of stock at which machining reaches `share` of the footprint.

    share = E g / (m f + E g) with E = P t, per kg of stock m = 1:
    t[h] = share / (1 - share) * f / (P g)."""
    return share / (1 - share) * f / (p_kw * g) * 60


def rule_a(reg: Registry) -> dict:
    grids = {r: _grid(reg, r) for r in GRIDS}
    rows = []
    for fid, label in MATERIALS:
        f = reg.materials[fid].value.mode
        for r, g in grids.items():
            row = {"factor_id": fid, "material": label, "kg_co2e_per_kg": f, "region": r,
                   "grid_kg_per_kwh": g}
            for s in THRESHOLDS:
                row[f"breakeven_min_per_kg_{int(s * 100)}pct"] = breakeven_minutes_per_kg(f, g, s)
            row["share_at_min_per_kg"] = {
                str(t): (FLEET_POWER_KW * t / 60 * g) / (f + FLEET_POWER_KW * t / 60 * g)
                for t in MINUTES_PER_KG}
            rows.append(row)
    steel = [r for r in rows if r["factor_id"].startswith("steel/")]
    b10 = sorted(r["breakeven_min_per_kg_10pct"] for r in steel)
    return {
        "question": "At what machine time per kg of stock does machining reach 5% or 10% of "
                    "a part's cradle-to-gate footprint?",
        "power_kw": FLEET_POWER_KW, "grid_release": reg.default_grid_table(),
        "grids_kg_per_kwh": grids, "rows": rows,
        "steel_breakeven_10pct_min": b10[0], "steel_breakeven_10pct_max": b10[-1],
        "eaf_bar_srmw_10pct": _pick(rows, "steel/epd/nucor-frostproof-bar", "SRMW"),
        "bfbof_route_nyup_10pct": _pick(rows, "steel/route/bf_bof", "NYUP"),
        "eaf_bar_nyup_10pct": _pick(rows, "steel/epd/nucor-frostproof-bar", "NYUP"),
        "bfbof_hrc_rfcw_10pct": _pick(rows, "steel/epd/cliffs-burns-harbor-hrc", "RFCW"),
        "primary_al_us_10pct": _pick(rows, "aluminum/epd/na-primary-ingot", "US"),
        "secondary_al_srmw_10pct": _pick(rows, "aluminum/epd/na-secondary-ingot", "SRMW"),
    }


def _pick(rows, fid, region):
    return next(r["breakeven_min_per_kg_10pct"] for r in rows
                if r["factor_id"] == fid and r["region"] == region)


REF_PART = {"stock_kg": 2.0, "cycle_min": 20.0}


def _ref(reg, fid, region):
    spec = {"part": "ref", "material": {"factor": fid, "input_mass_kg": REF_PART["stock_kg"]},
            "grid": {"source": "egrid", "region": region},
            "process": [{"name": "machining", "model": "power_time",
                         "power_kw": FLEET_POWER_KW, "cycle_time_min": REF_PART["cycle_min"]}]}
    return estimate(spec, reg, samples=2000, seed=1)


def rule_b(reg: Registry) -> dict:
    """A 2 kg steel blank machined for 20 minutes. Swap the mill route, then swap the grid."""
    base = _ref(reg, "steel/route/bf_bof", "SRMW")
    route = _ref(reg, "steel/route/scrap_eaf", "SRMW")
    grid = _ref(reg, "steel/route/bf_bof", "NYUP")
    both = _ref(reg, "steel/route/scrap_eaf", "NYUP")
    d_route = base.kg_co2e - route.kg_co2e
    d_grid = base.kg_co2e - grid.kg_co2e
    return {
        "question": "For a 2 kg steel blank machined 20 minutes, does a cleaner mill route or "
                    "a cleaner grid cut more?",
        "reference_part": REF_PART, "power_kw": FLEET_POWER_KW,
        "base_bfbof_srmw": base.kg_co2e, "route_swap_eaf_srmw": route.kg_co2e,
        "grid_swap_bfbof_nyup": grid.kg_co2e, "both_eaf_nyup": both.kg_co2e,
        "cut_from_route_swap": d_route, "cut_from_grid_swap": d_grid,
        "route_to_grid_ratio": d_route / d_grid,
        "route_cut_pct": d_route / base.kg_co2e * 100,
        "grid_cut_pct": d_grid / base.kg_co2e * 100,
        "base_p5_p95": [base.p5, base.p95],
        "base_variance_shares": base.variance_shares,
        "base_material_variance_share": base.variance_shares["material.factor"],
    }


def rule_c(reg: Registry) -> dict:
    """What a nameplate estimate does to the machining share."""
    g = _grid(reg, "RFCW")
    f = reg.materials["steel/epd/nucor-frostproof-bar"].value.mode
    t_h = 20 / 60
    e_meas = FLEET_POWER_KW * t_h
    e_name = FLEET_POWER_KW / FLEET_UTILIZATION * t_h
    s_meas = e_meas * g / (2 * f + e_meas * g)
    s_name = e_name * g / (2 * f + e_name * g)
    return {
        "question": "If you price machining at nameplate power, how wrong is the machining "
                    "share for an EAF bar part on an RFC West grid (2 kg blank, 20 min)?",
        "utilization_of_nameplate": FLEET_UTILIZATION,
        "nameplate_overstatement_factor": 1 / FLEET_UTILIZATION,
        "share_measured": s_meas, "share_nameplate": s_name,
        "author_measured_nameplate_error_pct": 1080.19,
    }


def rule_d(reg: Registry) -> dict:
    """Buy-to-fly. The author's pump housing: Al6061 body 1.880 -> 0.443 kg, lid 0.518 ->
    0.070 kg (thesis case study). The chips carry their share of the material term."""
    parts = {"body": (1.880, 0.443), "lid": (0.518, 0.070)}
    out = {}
    for name, (stock, fin) in parts.items():
        chip = 1 - fin / stock
        out[name] = {"stock_kg": stock, "finished_kg": fin, "chip_fraction": chip,
                     "buy_to_fly": stock / fin}
    stock = sum(v[0] for v in parts.values())
    fin = sum(v[1] for v in parts.values())
    out["set"] = {"stock_kg": stock, "finished_kg": fin, "chip_fraction": 1 - fin / stock,
                  "buy_to_fly": stock / fin}
    return {"question": "How much of the material footprint leaves the shop as chips?",
            "parts": out,
            "note": "cut-off approach: chips get no recycling credit inside this boundary"}


def hourly_vs_annual(reg: Registry) -> dict:
    src = Hourly()
    allh, p_all, _ = src.factor({"path": "builtin:oge_miso_2024-07.csv"}, reg)
    shift, p_shift, _ = src.factor({"path": "builtin:oge_miso_2024-07.csv",
                                    "schedule": {"hours": [7, 15], "weekdays_only": True}}, reg)
    night, _, _ = src.factor({"path": "builtin:oge_miso_2024-07.csv",
                              "schedule": {"hours": [0, 6]}}, reg)
    return {
        "question": "For a shop in MISO in July 2024, how much does the hour matter?",
        "source": "Open Grid Emissions v0.8.0, MISO, consumed CO2e (adjusted), July 2024",
        "all_hours_mean": allh.mode, "all_hours_min": p_all["min_kg_per_kwh"],
        "all_hours_max": p_all["max_kg_per_kwh"],
        "day_shift_weekday_mean": shift.mode, "night_0_6_mean": night.mode,
        "max_over_min_pct": (p_all["max_kg_per_kwh"] / p_all["min_kg_per_kwh"] - 1) * 100,
        "egrid_rev2_mrow": _grid(reg, "MROW"), "egrid_rev2_mroe": _grid(reg, "MROE"),
        "egrid_rev2_rfcw": _grid(reg, "RFCW"), "egrid_rev2_srmw": _grid(reg, "SRMW"),
    }


def run_all(reg: Registry | None = None) -> dict:
    reg = reg or Registry.default(plugins=False)
    return {"rule_a_breakeven": rule_a(reg), "rule_b_route_vs_grid": rule_b(reg),
            "rule_c_nameplate": rule_c(reg), "rule_d_chips": rule_d(reg),
            "hourly_vs_annual": hourly_vs_annual(reg)}


def summary(res: dict) -> str:
    a, b, c, d = (res["rule_a_breakeven"], res["rule_b_route_vs_grid"],
                  res["rule_c_nameplate"], res["rule_d_chips"])
    return "\n".join([
        f"A: steel parts need {a['steel_breakeven_10pct_min']:.0f} to "
        f"{a['steel_breakeven_10pct_max']:.0f} machine minutes per kg of stock before "
        f"machining passes 10% of the footprint.",
        f"B: route swap cuts {b['route_cut_pct']:.0f}%, grid swap {b['grid_cut_pct']:.0f}% "
        f"(ratio {b['route_to_grid_ratio']:.1f}x).",
        f"C: nameplate lifts the machining share from {c['share_measured']:.1%} to "
        f"{c['share_nameplate']:.1%}.",
        f"D: the pump set sends {d['parts']['set']['chip_fraction']:.0%} of its stock to chips.",
    ])
