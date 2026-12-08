"""Pick a material factor. The ladder, best first:

1. user        a factor you give (your mill's EPD, a supplier declaration)
2. mill_epd    a product EPD whose mill matches the mill named on the part or its cert
3. heatnumber  the factor heatnumber chose for the heat (PACT export)
4. route       the worldsteel route average for the route, given or looked up from the mill
5. default     a flagged conservative default when nothing above is known

Every result says which rung it came from and why.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .model import Range
from .registry import MaterialFactor, Registry

ROUTE_ALIASES = {
    "eaf": "scrap_eaf", "scrap-eaf": "scrap_eaf", "scrap_eaf": "scrap_eaf",
    "electric_arc_furnace": "scrap_eaf", "dri-eaf": "dri_eaf", "dri_eaf": "dri_eaf",
    "bof": "bf_bof", "bf-bof": "bf_bof", "bf_bof": "bf_bof", "bof_bf": "bf_bof",
    "basic_oxygen": "bf_bof", "primary": "primary", "secondary": "secondary",
    "recycled": "secondary", "mixed": "mixed", "unknown": "unknown",
}
ROUTE_FACTOR = {"scrap_eaf": "steel/route/scrap_eaf", "dri_eaf": "steel/route/dri_eaf",
                "bf_bof": "steel/route/bf_bof", "unknown": "steel/route/global_average"}
AL_FACTOR = {"primary": "aluminum/epd/na-primary-ingot",
             "secondary": "aluminum/epd/na-secondary-ingot"}
CONSERVATIVE = {"steel": "steel/route/bf_bof", "aluminum": "aluminum/epd/na-primary-ingot"}


@dataclass
class Choice:
    tier: str
    value: Range
    provenance: dict
    reason: str
    warnings: list[str] = field(default_factory=list)


def norm_route(route: str | None) -> str | None:
    if route is None:
        return None
    key = str(route).strip().lower().replace(" ", "_")
    if key not in ROUTE_ALIASES:
        raise ValueError(f"unknown route {route!r}; use one of {sorted(set(ROUTE_ALIASES))}")
    return ROUTE_ALIASES[key]


def _from_factor(f: MaterialFactor, tier: str, reason: str) -> Choice:
    warnings = []
    if f.boundary == "crude_steel":
        warnings.append(f"{f.id} stops at crude steel: rolling and finishing are not in it, "
                        "so a product EPD for your form would be higher")
    if f.boundary == "ingot_a1_a3":
        warnings.append(f"{f.id} is ingot: extrusion or rolling into bar or plate is not in it")
    return Choice(tier, f.value, f.provenance(), reason, warnings)


def choose(spec: dict, reg: Registry) -> Choice:
    """spec is the part file's ``material`` block."""
    material = str(spec.get("material", "steel")).lower()
    if "kg_co2e_per_kg" in spec:
        mode = float(spec["kg_co2e_per_kg"])
        val = Range.from_spec(mode, spec.get("range"),
                              Range.pct(mode, 10, 10, "assumed", "user factor; no range given"))
        prov = {"source_title": spec.get("source", "user supplied"),
                "source_url": spec.get("source_url", "")}
        tier = spec.get("tier", "user")
        warnings = [] if spec.get("source") else ["user factor has no source named"]
        return Choice(tier, val, {k: v for k, v in prov.items() if v},
                      "factor given in the part file", warnings)

    if "factor" in spec:
        fid = spec["factor"]
        if fid not in reg.materials:
            raise KeyError(f"no factor {fid!r}; run `cradlecut factors` to list them")
        return _from_factor(reg.materials[fid], "named", f"factor {fid} named in the part file")

    mill = spec.get("mill")
    form = spec.get("product_form")
    if mill:
        for f in reg.materials.values():
            if f.mill_match and f.material == material and _re_match(f.mill_match, mill) and (
                    form is None or f.product_form is None or f.product_form == form):
                return _from_factor(f, "mill_epd", f"mill {mill!r} matches {f.id}")

    route = norm_route(spec.get("route"))
    rule = None
    if route is None and mill:
        rule = reg.mill_route(mill)
        route = rule.route if rule else None

    if material == "aluminum":
        rc = spec.get("recycled_content")
        if rc is not None:
            return _blend_aluminum(float(rc), reg)
        if route in AL_FACTOR:
            return _from_factor(reg.materials[AL_FACTOR[route]], "route",
                                f"aluminum route {route}")
    elif route in ROUTE_FACTOR and route != "unknown":
        why = (f"route {route} from mill {mill!r} ({rule.evidence})" if rule
               else f"route {route} given in the part file")
        c = _from_factor(reg.materials[ROUTE_FACTOR[route]], "route", why)
        if rule:
            c.provenance["route_evidence"] = rule.evidence
        return c

    fid = CONSERVATIVE.get(material)
    if fid is None:
        raise KeyError(f"no default for material {material!r}; give a factor")
    c = _from_factor(reg.materials[fid], "default",
                     "route and mill unknown, so the conservative default applies")
    c.warnings.append(f"FLAGGED DEFAULT: {fid} is a conservative stand-in; name the mill or route")
    return c


def _re_match(pattern: str, text: str) -> bool:
    import re

    return bool(re.search(pattern, text, re.I))


def _blend_aluminum(rc: float, reg: Registry) -> Choice:
    if not 0 <= rc <= 1:
        raise ValueError("recycled_content is a fraction from 0 to 1")
    p = reg.materials[AL_FACTOR["primary"]].value
    s = reg.materials[AL_FACTOR["secondary"]].value
    val = Range((1 - rc) * p.low + rc * s.low, (1 - rc) * p.mode + rc * s.mode,
                (1 - rc) * p.high + rc * s.high, "assumed",
                "linear blend of primary and secondary ingot by recycled content")
    return Choice("route", val, {"factor_id": f"blend(primary,secondary;rc={rc:g})",
                                 "pack": "na-aluminum-epds"},
                  f"aluminum, {rc:.0%} recycled content (linear blend)",
                  ["recycled-content blend is a simple mix of two ingot averages; "
                   "a supplier EPD is better"])
