"""Write a Result as JSON, CSV rows or a short Markdown report."""

from __future__ import annotations

import csv
import io
import json

from .model import Result


def to_json(r: Result) -> str:
    return json.dumps(r.to_dict(), indent=2, sort_keys=False) + "\n"


def to_csv(results: list[Result]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["part", "quantity", "kg_co2e_per_part", "p5", "p50", "p95", "material_share",
                "process_share", "material_tier", "material_factor_kg_per_kg", "top_driver"])
    for r in results:
        mat = r.contributions[0]
        top = next(iter(r.variance_shares), "")
        w.writerow([r.part, r.quantity, f"{r.kg_co2e:.4f}", f"{r.p5:.4f}", f"{r.p50:.4f}",
                    f"{r.p95:.4f}", f"{1 - r.metrics['process_share']:.4f}",
                    f"{r.metrics['process_share']:.4f}", mat.provenance.get("tier"),
                    f"{mat.inputs['kg_co2e_per_kg'].mode:.4f}", top])
    return buf.getvalue()


def to_markdown(r: Result) -> str:
    mat = r.contributions[0]
    f = mat.inputs["kg_co2e_per_kg"]
    lines = [
        f"# {r.part}: {r.kg_co2e:.3g} kg CO2e per part",
        "",
        f"Range P5 to P95: {r.p5:.3g} to {r.p95:.3g} kg CO2e "
        f"({r.samples} Monte Carlo samples, seed {r.seed}).",
        "",
        "| Term | kg CO2e | Share | Inputs |",
        "|---|---:|---:|---|",
    ]
    for c in r.contributions:
        ins = "; ".join(f"{k} {v.mode:.4g} ({v.low:.4g} to {v.high:.4g}, {v.kind})"
                        for k, v in c.inputs.items())
        lines.append(f"| {c.name} | {c.kg_co2e:.4g} | {r.shares[c.name]:.1%} | {ins} |")
    lines += ["", f"Material factor: {f.mode:.4g} kg CO2e/kg, rung `{mat.provenance.get('tier')}`"
              f" ({mat.provenance.get('reason')})."]
    if mat.provenance.get("source_title"):
        loc = f", {mat.provenance['locator']}" if mat.provenance.get("locator") else ""
        lines.append(f"Source: {mat.provenance['source_title']}{loc}.")
    lines += ["", "What moves the answer (first-order share of variance):", ""]
    lines += [f"- {k}: {v:.0%}" for k, v in r.variance_shares.items() if v >= 0.005]
    m = r.metrics
    if "chip_fraction" in m:
        lines += ["", f"{m['chip_fraction']:.0%} of the stock leaves as chips, carrying "
                      f"{m['chips_kg_co2e']:.3g} kg CO2e of the material term."]
    if "kg_co2e_if_grid_at_nonbaseload_rate" in m:
        lines += ["", f"At eGRID non-baseload rates instead of the average: "
                      f"{m['kg_co2e_if_grid_at_nonbaseload_rate']:.3g} kg CO2e."]
    if r.warnings:
        lines += ["", "Warnings:", ""] + [f"- {w}" for w in r.warnings]
    lines += ["", f"Boundary: {r.boundary}", ""]
    return "\n".join(lines)
