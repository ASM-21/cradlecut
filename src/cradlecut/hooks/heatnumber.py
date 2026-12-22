"""Read heatnumber output and build a cradlecut material block.

heatnumber reads a mill test certificate and picks a steel factor for the heat. It writes:
  certificate.json        the extracted certificate (fields: mill_name, melt_country, grade)
  pact-<PO>-<line>.json   a PACT v3 ProductFootprint with a 'steel input' extension holding
                          the factor, its tier and source, and the part's steel input mass
                          (certificate packet zip from the web app)
  <part>.pact.json        the same, from a job run (`out/pact/`); `.pact-draft.json` when
                          PACT-required properties are still missing
  a packet .zip           certificate.json plus one PACT file per PO line

``load`` returns the first part found; ``load_all`` returns every part in a zip or folder.

Only the JSON is read; heatnumber does not need to be installed. heatnumber's own boundary
stops at the steel. cradlecut adds the machining energy on top.
"""

from __future__ import annotations

import json
import re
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


def _needs_review(cert: dict, name: str) -> bool:
    f = (cert.get("fields") or {}).get(name)
    return isinstance(f, dict) and f.get("review_status") == "needs_review"


def is_pact_name(name: str) -> bool:
    """heatnumber PACT file names: pact-PO-line.json (packet), part.pact.json and
    part.pact-draft.json (job run)."""
    n = Path(name).name
    return n.endswith(".json") and (n.startswith("pact") or ".pact." in n
                                    or n.endswith(".pact-draft.json"))


def from_certificate(cert: dict) -> dict:
    """Material block from a heatnumber certificate.json. The mill sets the route through
    cradlecut's mill registry; no factor is taken from the certificate itself."""
    block = {"material": "steel"}
    mill = _field(cert, "mill_name")
    loc = _field(cert, "mill_location")
    if mill:
        block["mill"] = f"{mill} {loc}".strip() if loc else str(mill)
    grade = _field(cert, "grade")
    if grade:
        block["grade"] = str(grade)
    meta = {k: _field(cert, k) for k in ("heat_number", "grade", "melt_country")}
    meta["certificate_file"] = cert.get("file")
    block["_heatnumber"] = {k: v for k, v in meta.items() if v}
    waiting = [k for k in ("mill_name", "mill_location", "grade") if _needs_review(cert, k)]
    if waiting:
        block["_heatnumber"]["warnings"] = [
            f"heatnumber: {', '.join(waiting)} still await review on the certificate; the "
            "mill and grade set the steel factor, so review them before quoting this number"]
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
    # heatnumber 0.2.x (its D-58) says whether the heat is stainless. Older files do not, and
    # their factor is always a carbon-steel one, which materials.choose sets aside for a
    # stainless grade.
    stainless = d.get("steelFamily") == "stainless"
    block = {
        "material": "stainless" if stainless else "steel",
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
                        "melt_country": doc.get("pcf", {}).get("geographyCountry"),
                        "steel_family": d.get("steelFamily"),
                        "steel_family_reason": d.get("steelFamilyReason")},
    }
    if stainless and tier == "flagged_default":
        # heatnumber's stainless proxy is the largest US stainless product average; with no
        # better rung known, cradlecut's world stainless figure and its full scrap-share range
        # say more, so drop the proxy and let the stainless ladder pick.
        block["_heatnumber"]["dropped_default_kg_co2e_per_kg"] = block.pop("kg_co2e_per_kg")
        for k in ("range", "tier", "source", "source_url"):
            block.pop(k, None)
    m = re.search(r"grade (.+?), heat ", str(doc.get("productDescription", "")))
    if m and m.group(1) != "unknown":
        block["grade"] = m.group(1)
    warns = []
    if d.get("provisional"):
        warns.append("heatnumber: the certificate behind this factor is PROVISIONAL (fields "
                     "await review)")
    if d.get("gaps"):
        warns.append("heatnumber: this PACT file is a draft; " + "; ".join(map(str, d["gaps"])))
    if warns:
        block["_heatnumber"]["warnings"] = warns
    return {"part": d.get("partNumber"), "material": block}


def load(path: str | Path) -> dict:
    """Return {'part': ..., 'material': {...}} from a certificate.json, a PACT json or a
    heatnumber packet zip (the first PO line when the packet holds several)."""
    return load_all(path)[0]


def load_all(path: str | Path) -> list[dict]:
    """Every part in a certificate.json, a PACT json, a packet zip (one per PO line) or a
    folder of heatnumber output (a job's out/ or out/pact/)."""
    p = Path(path)
    if p.is_dir():
        files = sorted(f for f in p.rglob("*.json") if is_pact_name(f.name))
        cert = next(iter(sorted(p.rglob("certificate.json"))), None)
        docs = [json.loads(f.read_text(encoding="utf-8")) for f in files]
        cdoc = json.loads(cert.read_text(encoding="utf-8")) if cert else None
        return _combine(docs, cdoc, p)
    if p.suffix == ".zip":
        with zipfile.ZipFile(p) as z:
            names = sorted(z.namelist())
            docs = [json.loads(z.read(n)) for n in names if is_pact_name(n)]
            cn = next((n for n in names if Path(n).name == "certificate.json"), None)
            cdoc = json.loads(z.read(cn)) if cn else None
        return _combine(docs, cdoc, p)
    doc = json.loads(p.read_text(encoding="utf-8"))
    if "extensions" in doc and "pcf" in doc:
        return [from_pact(doc)]
    if "fields" in doc:
        return [{"part": None, "material": from_certificate(doc)}]
    raise ValueError(f"{p} is neither a heatnumber certificate.json nor a PACT export")


def _combine(pacts: list[dict], cert: dict | None, origin: Path) -> list[dict]:
    out = [from_pact(d) for d in pacts]
    if cert is not None:
        c = from_certificate(cert)
        for got in out:
            m = got["material"]
            m["mill"] = c.get("mill")
            if c.get("grade") and not m.get("grade"):
                m["grade"] = c["grade"]
            hn = m["_heatnumber"]
            w = hn.get("warnings", []) + c["_heatnumber"].get("warnings", [])
            hn.update(c["_heatnumber"])
            if w:
                hn["warnings"] = list(dict.fromkeys(w))
            _prefer_route_over_default(m)
        if not out:
            out = [{"part": None, "material": c}]
    if not out:
        raise ValueError(f"{origin} holds no certificate.json or heatnumber PACT file")
    return out


def _prefer_route_over_default(block: dict) -> None:
    """heatnumber falls back to a conservative default when it has no mill EPD and the heat
    is not US-melted. If the certificate names a mill, a route average (rung 4) beats that
    default (rung 5), so drop the default and let cradlecut's ladder pick."""
    if block.get("tier") == "heatnumber:flagged_default" and block.get("mill"):
        block["_heatnumber"]["dropped_default_kg_co2e_per_kg"] = block.pop("kg_co2e_per_kg")
        for k in ("range", "tier", "source", "source_url"):
            block.pop(k, None)
