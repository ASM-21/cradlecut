"""Pick a material factor. The ladder, best first:

1. user        a factor you give (your mill's EPD, a supplier declaration)
2. mill_epd    a product EPD whose mill matches the mill named on the part or its cert
3. heatnumber  the factor heatnumber chose for the heat (PACT export)
4. route       the worldsteel route average for the route, given or looked up from the mill;
               for stainless, the world stainless figure for the melt's scrap share
5. default     a flagged default when nothing above is known

A steel part whose grade reads as stainless (304, 316L, 17-4, 2205, UNS S3xxxx...) is moved to
the stainless ladder unless a factor was named for it, because a carbon-steel factor would
understate it by a factor of two or more.

Every result says which rung it came from and why.
"""

from __future__ import annotations

import re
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
MATERIAL_ALIASES = {"stainless_steel": "stainless", "ss": "stainless", "inox": "stainless",
                    "carbon_steel": "steel", "alloy_steel": "steel", "aluminium": "aluminum"}
STAINLESS_DEFAULT = "stainless/scrap/50pct"

_STAINLESS_GRADE = re.compile(
    r"stainless|duplex|\binox\b"
    r"|\b(?:20[1-2]|30[1-9]|31[0-79]|321|32[39]|34[078]|38[45]|40[39]|41[06]|420|43[0-9]|"
    r"44[0-4][abc]?|446)(?:l|h|ln|lmn|s|f|se|ti|cb)?\b"
    r"|\b(?:17|15|13)-[4-8](?:\s*ph|ph)?\b|\b(?:22|25)0[57]\b|\b(?:ss|tp|sus|aisi|f)\s*-?[234]\d\d(?:l|h|ln)?\b"
    r"|\buns\s*s[234]\d{4}\b|\bs[34]\d{4}\b|\b1\.4\d{3}\b", re.I)


def looks_stainless(grade: str | None) -> bool:
    """True when a grade string names a stainless steel: AISI 2xx, 3xx and 4xx series
    (304, 316L, 410, 17-4 PH), duplex 2205 and 2507, UNS S2/S3/S4 numbers, EN 1.4xxx.
    Carbon and alloy grades such as 1018, 4140, A36 or A105 do not match."""
    return bool(grade) and bool(_STAINLESS_GRADE.search(str(grade)))


def norm_material(material: str | None) -> str:
    key = str(material or "steel").strip().lower().replace(" ", "_").replace("-", "_")
    return MATERIAL_ALIASES.get(key, key)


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
    material = norm_material(spec.get("material"))
    grade = spec.get("grade")
    named = "factor" in spec or ("kg_co2e_per_kg" in spec and not
                                 str(spec.get("tier", "user")).startswith("heatnumber:"))
    pre: list[str] = list((spec.get("_heatnumber") or {}).get("warnings", []))
    if material == "steel" and looks_stainless(grade):
        if named:
            pre.append(f"grade {grade!r} reads as stainless but a factor was named; check that "
                       "the factor is for stainless, not carbon steel")
        else:
            if "kg_co2e_per_kg" in spec:  # a heatnumber factor, chosen for carbon steel
                pre.append(f"grade {grade!r} reads as stainless, so heatnumber's carbon-steel "
                           f"factor ({spec['kg_co2e_per_kg']} kg/kg) was set aside")
                spec = {k: v for k, v in spec.items()
                        if k not in ("kg_co2e_per_kg", "range", "tier", "source", "source_url")}
            else:
                pre.append(f"grade {grade!r} reads as stainless, so the stainless factors apply")
            material = "stainless"
    c = _choose(spec, material, reg)
    c.warnings = pre + c.warnings
    if grade:
        c.provenance.setdefault("grade", str(grade))
    return c


def _choose(spec: dict, material: str, reg: Registry) -> Choice:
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

    if material == "stainless":
        share = spec.get("scrap_share", spec.get("recycled_content"))
        if share is not None:
            return _stainless_by_scrap(float(share), reg)
        f = reg.materials[STAINLESS_DEFAULT]
        lo = min(x.value.mode for x in _stainless_points(reg))
        hi = max(x.value.mode for x in _stainless_points(reg))
        val = Range(lo, f.value.mode, hi, "assumed",
                    "scrap share unknown: mode at 50% scrap, range from 85% to 30% scrap")
        c = Choice("default", val, f.provenance(),
                   "stainless with no mill factor or scrap share, so the 50% scrap figure applies",
                   [f"FLAGGED DEFAULT: {f.id} with the full scrap-share range; give the mill's "
                    "EPD or the melt's scrap share (scrap_share: 0.8)"])
        return c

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
    return bool(re.search(pattern, text, re.I))


def _stainless_points(reg: Registry) -> list[MaterialFactor]:
    pts = [f for f in reg.materials.values()
           if f.material == "stainless" and "scrap_share" in f.extra]
    if not pts:
        raise KeyError("no stainless scrap-share factors loaded")
    return sorted(pts, key=lambda f: float(f.extra["scrap_share"]))


def _stainless_by_scrap(share: float, reg: Registry) -> Choice:
    """Piecewise-linear between the published scrap-share points (CO2 falls as scrap
    rises). Outside the published span the nearest end point is used, with a warning."""
    if not 0 <= share <= 1:
        raise ValueError("scrap_share is a fraction from 0 to 1")
    pts = _stainless_points(reg)
    xs = [float(f.extra["scrap_share"]) for f in pts]
    warnings = []
    if share < xs[0] or share > xs[-1]:
        warnings.append(f"scrap share {share:.0%} is outside the published {xs[0]:.0%} to "
                        f"{xs[-1]:.0%}; the nearest end point is used")
        share = min(max(share, xs[0]), xs[-1])
    for a, b in zip(pts, pts[1:]):
        xa, xb = float(a.extra["scrap_share"]), float(b.extra["scrap_share"])
        if xa <= share <= xb:
            w = 0 if xb == xa else (share - xa) / (xb - xa)
            val = Range(a.value.low + w * (b.value.low - a.value.low),
                        a.value.mode + w * (b.value.mode - a.value.mode),
                        a.value.high + w * (b.value.high - a.value.high), "assumed",
                        "linear between the two nearest published scrap shares; +/-15% assumed")
            exact = a if w == 0 else b if w == 1 else None
            prov = (exact.provenance() if exact else
                    {**a.provenance(), "factor_id": f"interp({a.id},{b.id};scrap={share:g})"})
            return Choice("route", val, prov, f"stainless, {share:.0%} scrap in the melt",
                          warnings + ["stainless factors are industry scenarios labeled CO2; "
                                      "a mill EPD is better"])
    raise AssertionError("unreachable")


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
