"""PACT v3 ProductFootprint for one finished, machined part.

What is declared: one piece of the part as shipped, cradle to the shop's gate: the stock as
bought plus the electricity of the listed operations (see estimate.BOUNDARY). The breakdown,
range and sources travel in a data model extension. heatnumber declares the steel per kg at
the mill gate; this declares the part, so a shop can answer a customer's PCF request with one
file per part number.

PACT "technical conformance" is about format. Several schema-required properties are
methodology facts cradlecut cannot know (which IPCC GWP set the factors use, which standard
the shop claims, the reference period, the product's fossil carbon content, how much was
exempted). They come from the part file's ``declaration`` block. Missing ones are left out and
listed as gaps, and the document is a draft that does not validate. Nothing is guessed.

Property names and required lists follow PACT Technical Specifications 3.0.3
(https://wbcsd.github.io/tr/2025/data-exchange-protocol-20251118/), the same version
heatnumber writes.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timezone

from . import __version__
from .model import Result

PACT_SPEC_VERSION = "3.0.3"
EXTENSION_SCHEMA = ("https://raw.githubusercontent.com/ASM-21/cradlecut/main/docs/"
                    "pact-extension-machined-part-0.1.0.schema.json")
NAMESPACE = uuid.UUID("2b7c1f0e-4d1a-5c8e-9a3b-63726164636c")

PF_REQUIRED = ("id", "specVersion", "created", "status", "companyName", "companyIds",
               "productDescription", "productIds", "productNameCompany", "pcf")
PCF_REQUIRED = ("declaredUnitOfMeasurement", "declaredUnitAmount", "productMassPerDeclaredUnit",
                "referencePeriodStart", "referencePeriodEnd", "pcfExcludingBiogenicUptake",
                "pcfIncludingBiogenicUptake", "fossilGhgEmissions", "fossilCarbonContent",
                "ipccCharacterizationFactors", "crossSectoralStandards",
                "exemptedEmissionsPercent")
UNITS = ("liter", "kilogram", "cubic meter", "kilowatt hour", "megajoule", "ton kilometer",
         "square meter", "piece", "hour", "megabit second")
STANDARDS = ("ISO14067", "ISO14083", "ISO14040-44", "GHGP-Product", "PEF", "PACT-1.0",
             "PACT-2.0", "PACT-3.0", "PAS2050")
_DEC = re.compile(r"^-?\d+(\.\d+)?$")


def _dec(x: float, places: int = 6) -> str:
    s = f"{x:.{places}f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def _iso(d, end: bool = False) -> str:
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    t = datetime(d.year, d.month, d.day, 23 if end else 0, 59 if end else 0, 59 if end else 0,
                 tzinfo=timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def footprint(r: Result, spec: dict, company_name: str = "", company_id: str = "",
              created: date | None = None) -> tuple[dict, list[str]]:
    """Return (document, gaps) for one estimated part. ``spec`` is the part file as a dict
    (its ``material`` and ``declaration`` blocks are read). An empty gap list means the
    document has every PACT-required property in the right shape."""
    created = created or date.today()
    decl = dict(spec.get("declaration") or {})
    gaps: list[str] = []
    mat = spec.get("material", {})
    mc = r.contributions[0]

    if not company_name:
        gaps.append("companyName: pass --company")
    if not str(company_id).startswith("urn:"):
        gaps.append("companyIds: pass --company-id as a URN (urn:uuid:..., urn:lei:...)")

    pcf: dict = {
        "declaredUnitOfMeasurement": "piece",
        "declaredUnitAmount": "1",
        "pcfExcludingBiogenicUptake": _dec(r.kg_co2e),
        "pcfIncludingBiogenicUptake": _dec(r.kg_co2e),
        "fossilGhgEmissions": _dec(r.kg_co2e),
        "boundaryProcessesDescription": r.boundary,
        "exemptedEmissionsDescription": (
            "Not quantified by cradlecut: tooling, coolant, compressed air not on the machine "
            "meter, transport and packaging are outside the boundary."),
        "packagingEmissionsIncluded": False,
        "ccsTechnologicalCO2CaptureIncluded": False,
    }
    fin = mat.get("finished_mass_kg")
    if fin is not None:
        pcf["productMassPerDeclaredUnit"] = _dec(float(fin))
    else:
        gaps.append("productMassPerDeclaredUnit: give finished_mass_kg for the part")
    rp = decl.get("reference_period") or {}
    if rp.get("start") and rp.get("end"):
        pcf["referencePeriodStart"] = _iso(rp["start"])
        pcf["referencePeriodEnd"] = _iso(rp["end"], end=True)
    else:
        gaps.append("referencePeriodStart/End: set declaration.reference_period {start, end}")
    if decl.get("fossil_carbon_content_kg") is not None:
        pcf["fossilCarbonContent"] = _dec(float(decl["fossil_carbon_content_kg"]))
    else:
        gaps.append("fossilCarbonContent: set declaration.fossil_carbon_content_kg (kg of "
                    "carbon in one piece, e.g. carbon wt% x finished mass)")
    if decl.get("ipcc_characterization_factors"):
        pcf["ipccCharacterizationFactors"] = [str(x) for x in
                                              decl["ipcc_characterization_factors"]]
    else:
        gaps.append("ipccCharacterizationFactors: the material and grid sources do not share "
                    "one stated GWP set; set declaration.ipcc_characterization_factors once "
                    "you have checked them")
    if decl.get("cross_sectoral_standards"):
        pcf["crossSectoralStandards"] = [str(x) for x in decl["cross_sectoral_standards"]]
    else:
        gaps.append("crossSectoralStandards: a screening estimate claims no standard; set "
                    "declaration.cross_sectoral_standards only if your method meets one")
    if decl.get("exempted_emissions_percent") is not None:
        pcf["exemptedEmissionsPercent"] = _dec(float(decl["exempted_emissions_percent"]))
    else:
        gaps.append("exemptedEmissionsPercent: the excluded items are not quantified; set "
                    "declaration.exempted_emissions_percent once you have estimated them")
    country = decl.get("country")
    if country is None and all(c.provenance.get("grid", {}).get("source") == "egrid"
                               for c in r.contributions[1:]) and r.contributions[1:]:
        country = "US"
    if country:
        pcf["geographyCountry"] = str(country)
    sources = []
    if mc.provenance.get("source_title"):
        sources.append({"name": mc.provenance["source_title"],
                        "version": f"checked {mc.provenance['checked_on']}"
                        if mc.provenance.get("checked_on") else "n/a"})
    for c in r.contributions[1:]:
        g = c.provenance.get("grid", {})
        if g.get("source_title") and all(s["name"] != g["source_title"] for s in sources):
            sources.append({"name": g["source_title"], "version": str(g.get("pack") or "n/a")})
    if sources:
        pcf["secondaryEmissionFactorSources"] = sources

    flagged = [w for w in r.warnings if w.startswith("FLAGGED DEFAULT")]
    comment = (f"Screening estimate by cradlecut {__version__}, per piece of part {r.part}: "
               f"{r.kg_co2e:.4g} kg CO2e, P5 to P95 {r.p5:.4g} to {r.p95:.4g}. Stock material "
               f"{r.shares.get('material', 0):.0%}, machining electricity "
               f"{r.metrics['process_share']:.0%}. Not a verified PCF."
               + (" Uses a FLAGGED DEFAULT material factor." if flagged else "")
               + (" DRAFT: required properties are missing; see extension gaps." if gaps else ""))
    hn = mat.get("_heatnumber") or {}
    material = {"tier": mc.provenance.get("tier"),
                "factorId": mc.provenance.get("factor_id"),
                "kgCO2ePerKg": _dec(mc.inputs["kg_co2e_per_kg"].mode),
                "inputMassKg": _dec(mc.inputs["mass_kg"].mode),
                "sourceTitle": mc.provenance.get("source_title"),
                "sourceUrl": mc.provenance.get("source_url"),
                "grade": mat.get("grade")}
    if hn:
        material["heatnumber"] = {k: hn.get(k) for k in ("factor_id", "tier", "heat_number",
                                                          "certificate", "certificate_file")
                                  if hn.get(k)}
    key = f"{company_id}:{r.part}:{_dec(r.kg_co2e)}:{created.isoformat()}"
    product_ids = decl.get("product_ids") or [
        f"urn:cradlecut:part:{re.sub(r'[^A-Za-z0-9._-]+', '-', str(r.part))}"]
    doc = {
        "id": str(uuid.uuid5(NAMESPACE, key)),
        "specVersion": PACT_SPEC_VERSION,
        "created": _iso(created),
        "status": "Active",
        "companyName": company_name,
        "companyIds": [company_id] if company_id else [],
        "productDescription": decl.get("product_description")
        or f"Machined part {r.part}" + (f", {mat.get('grade')}" if mat.get("grade") else ""),
        "productIds": [str(x) for x in product_ids],
        "productNameCompany": decl.get("product_name") or str(r.part),
        "comment": comment,
        "pcf": {k: v for k, v in pcf.items() if v is not None},
        "extensions": [{
            "specVersion": "0.1.0",
            "dataSchema": EXTENSION_SCHEMA,
            "data": {
                "partNumber": str(r.part),
                "orderQuantity": r.quantity,
                "perPartKgCO2e": {"point": _dec(r.kg_co2e), "p5": _dec(r.p5),
                                  "p50": _dec(r.p50), "p95": _dec(r.p95)},
                "terms": [{"name": c.name, "stage": c.stage, "kgCO2e": _dec(c.kg_co2e),
                           "share": _dec(r.shares[c.name], 4)} for c in r.contributions],
                "material": {k: v for k, v in material.items() if v},
                "varianceShares": r.variance_shares,
                "warnings": r.warnings,
                "gaps": gaps,
                "tool": f"cradlecut {__version__}",
            },
        }],
    }
    return doc, gaps


def validate(doc: dict) -> list[str]:
    """Format check against the PACT 3.0.3 required properties and value shapes."""
    errors = [f"missing ProductFootprint.{k}" for k in PF_REQUIRED if k not in doc]
    pcf = doc.get("pcf", {})
    errors += [f"missing pcf.{k}" for k in PCF_REQUIRED if k not in pcf]
    try:
        uuid.UUID(doc.get("id", ""))
    except ValueError:
        errors.append("id is not a UUID")
    if not doc.get("companyName"):
        errors.append("companyName is empty")
    for k in ("companyIds", "productIds"):
        v = doc.get(k)
        if not (isinstance(v, list) and v and all(str(x).startswith("urn:") for x in v)):
            errors.append(f"{k} must be a non-empty list of URNs")
    if pcf.get("declaredUnitOfMeasurement") not in UNITS:
        errors.append("pcf.declaredUnitOfMeasurement is not an allowed unit")
    for k in ("declaredUnitAmount", "productMassPerDeclaredUnit", "pcfExcludingBiogenicUptake",
              "pcfIncludingBiogenicUptake", "fossilGhgEmissions", "fossilCarbonContent",
              "exemptedEmissionsPercent"):
        if k in pcf and not (isinstance(pcf[k], str) and _DEC.match(pcf[k])):
            errors.append(f"pcf.{k} must be a decimal string")
    ar = pcf.get("ipccCharacterizationFactors")
    if ar is not None and not (ar and all(re.fullmatch(r"AR\d+", x) for x in ar)):
        errors.append("pcf.ipccCharacterizationFactors must be a non-empty list like ['AR6']")
    std = pcf.get("crossSectoralStandards")
    if std is not None and not (std and all(x in STANDARDS for x in std)):
        errors.append("pcf.crossSectoralStandards has a value outside the PACT list")
    return errors
