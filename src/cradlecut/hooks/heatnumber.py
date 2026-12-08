"""Read heatnumber output and build a cradlecut material block.

heatnumber reads a mill test certificate and picks a steel factor for the heat. It writes:
  certificate.json   the extracted certificate (fields: mill_name, melt_country, grade, ...)
  pact-*.json        a PACT v3 ProductFootprint with a 'steel input' extension holding the
                     factor, its tier and source, and the part's steel input mass
  a package .zip     holding both

Only the JSON is read; heatnumber does not need to be installed. heatnumber's own boundary
stops at the steel. cradlecut adds the machining energy on top.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

# heatnumber factor tiers -> cradlecut range (assumed: heatnumber reports a point value)
TIER_RANGE = {
    "mill_epd": {"kind": "assumed", "low_pct": 10, "high_pct": 10,
                 "note": "heatnumber mill EPD; +/-10% assumed"},
    "usitc_average": {"kind": "assumed", "low_pct": 25, "high_pct": 25,
                      "note": "heatnumber US product average; +/-25% assumed"},
    "flagged_default": {"kind": "assumed", "low_pct": 50, "high_pct": 0,
                        "note": "heatnumber conservative default; true value likely lower"},
}


def _field(cert: dict, name: str):
    f = (cert.get("fields") or {}).get(name)
    if isinstance(f, dict):
        return f.get("value")
    return f


def from_certificate(cert: dict) -> dict:
    """Material block from a heatnumber certificate.json. The mill sets the route through
    cradlecut's mill registry; no factor is taken from the certificate itself."""
    block = {"material": "steel"}
    mill = _field(cert, "mill_name")
    loc = _field(cert, "mill_location")
    if mill:
        block["mill"] = f"{mill} {loc}".strip() if loc else str(mill)
    meta = {k: _field(cert, k) for k in ("heat_number", "grade", "melt_country")}
    meta["certificate_file"] = cert.get("file")
    block["_heatnumber"] = {k: v for k, v in meta.items() if v}
    return block


def _ext(doc: dict) -> dict:
    for e in doc.get("extensions", []):
        d = e.get("data", {})
        if "factor" in d and "steelInputMassKg" in d:
            return d
    raise ValueError("no heatnumber steel-input extension in this PACT document")


def from_pact(doc: dict) -> dict:
    """Material block from a heatnumber PACT export: its chosen factor and input mass."""
    d = _ext(doc)
    f = d["factor"]
    tier = str(f.get("tier", "flagged_default"))
    block = {
        "material": "steel",
        "kg_co2e_per_kg": float(f["kgCO2ePerKg"]),
        "range": TIER_RANGE.get(tier, TIER_RANGE["flagged_default"]),
        "tier": f"heatnumber:{tier}",
        "source": f.get("sourceTitle") or f"heatnumber factor {f.get('id')}",
        "source_url": f.get("sourceUrl") or "",
        "input_mass_kg": float(d["steelInputMassKg"]),
        "_heatnumber": {"factor_id": f.get("id"), "tier": tier,
                        "quality_flag": d.get("qualityFlag"),
                        "provisional": d.get("provisional"),
                        "certificate": d.get("certificate", {}),
                        "melt_country": doc.get("pcf", {}).get("geographyCountry")},
    }
    return {"part": d.get("partNumber"), "material": block}


def load(path: str | Path) -> dict:
    """Return {'part': ..., 'material': {...}} from a certificate.json, a PACT json or a
    heatnumber package zip."""
    p = Path(path)
    if p.suffix == ".zip":
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            pact = next((n for n in names if Path(n).name.startswith("pact")
                         and n.endswith(".json")), None)
            cert = next((n for n in names if Path(n).name == "certificate.json"), None)
            out: dict = {}
            if pact:
                out = from_pact(json.loads(z.read(pact)))
            if cert:
                c = from_certificate(json.loads(z.read(cert)))
                if out:
                    out["material"]["mill"] = c.get("mill")
                    out["material"]["_heatnumber"].update(c["_heatnumber"])
                    _prefer_route_over_default(out["material"])
                else:
                    out = {"part": None, "material": c}
            if not out:
                raise ValueError(f"{p} holds no certificate.json or pact*.json")
            return out
    doc = json.loads(p.read_text(encoding="utf-8"))
    if "extensions" in doc and "pcf" in doc:
        return from_pact(doc)
    if "fields" in doc:
        return {"part": None, "material": from_certificate(doc)}
    raise ValueError(f"{p} is neither a heatnumber certificate.json nor a PACT export")


def _prefer_route_over_default(block: dict) -> None:
    """heatnumber falls back to a conservative default when it has no mill EPD and the heat
    is not US-melted. If the certificate names a mill, a route average (rung 4) beats that
    default (rung 5), so drop the default and let cradlecut's ladder pick."""
    if block.get("tier") == "heatnumber:flagged_default" and block.get("mill"):
        block["_heatnumber"]["dropped_default_kg_co2e_per_kg"] = block.pop("kg_co2e_per_kg")
        for k in ("range", "tier", "source", "source_url"):
            block.pop(k, None)
