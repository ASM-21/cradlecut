"""estimate(part) -> Result. The one function most callers need."""

from __future__ import annotations

import copy
from pathlib import Path

import yaml

from . import materials
from .model import Contribution, Range, Result
from .registry import Registry
from .uncertainty import percentile, run, variance_shares

BOUNDARY = ("Cradle to gate of one machined part: the stock material as bought (input mass x "
            "factor) plus the electricity of the listed process steps. Cut-off approach: no "
            "credit for chips sent to recycling. Excludes tooling, coolant, compressed air "
            "unless metered with the machine, transport and packaging.")


def load_part(path: str | Path) -> dict:
    p = Path(path)
    spec = yaml.safe_load(p.read_text(encoding="utf-8"))
    spec.setdefault("_base", str(p.parent))
    return spec


def _mass(m: dict) -> Range:
    v = m["input_mass_kg"]
    if isinstance(v, dict):
        return Range.from_spec(float(v["mode"]), v)
    return Range.exact(float(v), "input (stock) mass as given")


def _resolve_paths(spec: dict) -> dict:
    """Make relative file paths in grid blocks and fit files relative to the part file."""
    base = Path(spec.get("_base", "."))

    def fix(block: dict, key: str) -> None:
        v = block.get(key)
        if v and not str(v).startswith("builtin:") and not Path(v).is_absolute():
            block[key] = str(base / v)

    if isinstance(spec.get("grid"), dict):
        fix(spec["grid"], "path")
    for s in spec.get("process", []) or []:
        fix(s, "fit")
        if isinstance(s.get("grid"), dict):
            fix(s["grid"], "path")
    return spec


def estimate(part: dict | str | Path, registry: Registry | None = None, samples: int = 5000,
             seed: int = 0) -> Result:
    spec = load_part(part) if isinstance(part, (str, Path)) else copy.deepcopy(part)
    spec = _resolve_paths(spec)
    reg = registry or Registry.default()
    name = str(spec.get("part", "part"))
    qty = int(spec.get("quantity", 1))
    warnings: list[str] = []
    inputs: dict[str, Range] = {}
    terms: list[tuple[str, str, list[str]]] = []  # (name, stage, input keys)
    contributions: list[Contribution] = []

    m = spec["material"]
    choice = materials.choose(m, reg)
    warnings += choice.warnings
    inputs["material.mass_kg"] = _mass(m)
    inputs["material.factor"] = choice.value
    prov = {"tier": choice.tier, "reason": choice.reason, **choice.provenance}
    contributions.append(Contribution("material", "material",
                                      inputs["material.mass_kg"].mode * choice.value.mode,
                                      {"mass_kg": inputs["material.mass_kg"],
                                       "kg_co2e_per_kg": choice.value}, prov))
    terms.append(("material", "material", ["material.mass_kg", "material.factor"]))

    grid_cache: dict[str, tuple[Range, dict]] = {}
    labels: dict[str, str] = {}
    default_grid = spec.get("grid")
    for i, step in enumerate(spec.get("process", []) or []):
        sname = step.get("name", f"step{i + 1}")
        model = step.get("model", "metered")
        if model not in reg.energy_models:
            raise KeyError(f"no energy model {model!r}; have {sorted(reg.energy_models)}")
        e, eprov, ew = reg.energy_models[model](step, reg)
        warnings += [f"{sname}: {w}" for w in ew]
        g_spec = step.get("grid", default_grid)
        if g_spec is None:
            raise ValueError(f"step {sname!r} has no grid block and the part has none")
        gkey = "grid:" + yaml.safe_dump(g_spec, sort_keys=True).strip().replace("\n", "; ")
        if gkey not in grid_cache:
            src = g_spec.get("source", "egrid")
            if src not in reg.grid_sources:
                raise KeyError(f"no grid source {src!r}; have {sorted(reg.grid_sources)}")
            g, gprov, gw = reg.grid_sources[src].factor(g_spec, reg)
            warnings += gw
            grid_cache[gkey] = (g, gprov)
            labels[gkey] = "grid " + ":".join(str(x) for x in (
                gprov.get("source"), gprov.get("region") or Path(gprov.get("path", "")).name)
                if x)
        g, gprov = grid_cache[gkey]
        ekey = f"{sname}.energy_kwh"
        inputs[ekey] = e
        inputs[gkey] = g
        contributions.append(Contribution(sname, "process", e.mode * g.mode,
                                          {"energy_kwh": e, "grid_kg_per_kwh": g},
                                          {"energy": eprov, "grid": gprov}))
        terms.append((sname, "process", [ekey, gkey]))

    def total(x: dict[str, float]) -> float:
        s = 0.0
        for _, _, keys in terms:
            p = 1.0
            for k in keys:
                p *= x[k]
            s += p
        return s

    point = sum(c.kg_co2e for c in contributions)
    ys, draws = run(inputs, total, samples, seed)
    srt = sorted(ys)
    vs = variance_shares(ys, draws)
    vs = {labels.get(k, k): round(v, 4) for k, v in sorted(vs.items(), key=lambda kv: -kv[1])}
    shares = {c.name: round(c.kg_co2e / point, 4) if point else 0.0 for c in contributions}
    proc = sum(c.kg_co2e for c in contributions if c.stage == "process")
    metrics = {"process_share": round(proc / point, 4) if point else 0.0,
               "material_kg_co2e": contributions[0].kg_co2e,
               "process_kg_co2e": proc}
    fin = m.get("finished_mass_kg")
    if fin is not None:
        mass = inputs["material.mass_kg"].mode
        chip = 1 - float(fin) / mass
        metrics["chip_fraction"] = round(chip, 4)
        metrics["chips_kg_co2e"] = chip * contributions[0].kg_co2e
        metrics["kg_co2e_per_finished_kg"] = point / float(fin)
        if chip > 0.5:
            warnings.append(f"{chip:.0%} of the stock leaves as chips; near-net stock would "
                            f"cut the material term more than any machine change")
    nb = [c for c in contributions if c.stage == "process"
          and c.provenance["grid"].get("nonbaseload_kg_per_kwh")]
    if nb:
        alt = contributions[0].kg_co2e + sum(
            c.inputs["energy_kwh"].mode * c.provenance["grid"]["nonbaseload_kg_per_kwh"]
            for c in nb) + sum(c.kg_co2e for c in contributions[1:] if c not in nb)
        metrics["kg_co2e_if_grid_at_nonbaseload_rate"] = alt
    return Result(part=name, quantity=qty, kg_co2e=point, p5=percentile(srt, 0.05),
                  p50=percentile(srt, 0.5), p95=percentile(srt, 0.95),
                  contributions=contributions, variance_shares=vs, shares=shares,
                  metrics=metrics, warnings=list(dict.fromkeys(warnings)), boundary=BOUNDARY,
                  samples=samples, seed=seed)

