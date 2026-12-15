"""cradlecut command line."""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

import yaml

from . import __version__, export, pact
from .energy import fit_runs
from .estimate import estimate, load_part
from .hooks import heatnumber
from .registry import Registry


def _reg(args) -> Registry:
    return Registry.default(extra_packs=args.pack or [], plugins=not args.no_plugins)


def cmd_estimate(args) -> int:
    reg = _reg(args)
    results = [estimate(p, reg, samples=args.samples, seed=args.seed) for p in args.parts]
    if args.format == "pact":
        docs = _pact_docs(results, [load_part(p) for p in args.parts], args)
        _write(json.dumps(docs[0] if len(docs) == 1 else docs, indent=2) + "\n", args.out)
        return 0
    if args.format == "json":
        out = (export.to_json(results[0]) if len(results) == 1
               else json.dumps([r.to_dict() for r in results], indent=2) + "\n")
    elif args.format == "csv":
        out = export.to_csv(results)
    else:
        out = "\n".join(export.to_markdown(r) for r in results)
    _write(out, args.out)
    return 0


def cmd_jobs(args) -> int:
    from .jobs import TEMPLATE, read_jobs

    if args.template:
        _write(TEMPLATE, args.out)
        return 0
    if not args.joblist:
        raise SystemExit("give a job-list CSV, or --template to get a blank one")
    reg = _reg(args)
    specs = read_jobs(args.joblist, region=args.region, grid_release=args.release)
    results = [estimate(s, reg, samples=args.samples, seed=args.seed) for s in specs]
    if args.format == "json":
        out = json.dumps([r.to_dict() for r in results], indent=2) + "\n"
    elif args.format == "csv":
        out = export.to_csv(results)
    elif args.format == "pact":
        out = json.dumps(_pact_docs(results, specs, args), indent=2) + "\n"
    else:
        out = export.jobs_markdown(results, Path(args.joblist).name)
    _write(out, args.out)
    return 0


def _pact_docs(results, specs, args) -> list[dict]:
    docs = []
    for r, spec in zip(results, specs):
        doc, _ = pact.footprint(r, spec, args.company, args.company_id)
        errors = pact.validate(doc)
        print(f"{r.part}: " + ("PACT 3.0.3 format check passes" if not errors else
                               f"DRAFT, {len(errors)} format gap(s): " + "; ".join(errors)),
              file=sys.stderr)
        docs.append(doc)
    return docs


def cmd_factors(args) -> int:
    reg = _reg(args)
    for f in sorted(reg.materials.values(), key=lambda f: (f.material, f.id)):
        if args.material and f.material != args.material:
            continue
        print(f"{f.id:42s} {f.value.mode:7.3f} kg/kg  [{f.value.low:.3f} to {f.value.high:.3f},"
              f" {f.value.kind}]  {f.boundary}")
    return 0


def cmd_grid(args) -> int:
    reg = _reg(args)
    name = args.release or reg.default_grid_table()
    if name in ("rev1", "rev2"):
        name = f"egrid2023-{name}"
    t = reg.grid_tables[name]
    print(f"{t.get('title')} ({name}), kg CO2e/kWh; non-baseload in brackets")
    for code, row in t["regions"].items():
        k = 0.45359237 / 1000
        print(f"{code:5s} {float(row['co2e']) * k:6.4f}  [{float(row['nonbaseload_co2e']) * k:6.4f}]"
              f"  {row.get('name', '')}")
    print(f"Grid sources: {', '.join(sorted(reg.grid_sources))}")
    return 0


def cmd_machines(args) -> int:
    reg = _reg(args)
    for m in reg.machines.values():
        print(f"{m['id']}: mean {m.get('mean_power_kw')} kW, idle {m.get('idle_power_kw')} kW."
              f" {m.get('title', '')}")
    print(f"Energy models: {', '.join(sorted(reg.energy_models))}")
    return 0


def cmd_fit(args) -> int:
    r = fit_runs(args.runs)
    _write(json.dumps(r, indent=2) + "\n", args.out)
    if args.out:
        print(f"P0 {r['p0_kw']:.3f} kW, k {r['k_kj_per_cm3']:.3f} kJ/cm3, R2 {r['r2']:.3f}, "
              f"mean abs error {r['mean_abs_pct_error']:.1f}% over {r['runs']} runs",
              file=sys.stderr)
    return 0


def _part_from_heatnumber(got: dict, template: dict | None, name: str | None) -> dict:
    part = {"part": name or got.get("part") or "part", "quantity": 1,
            "material": dict(got["material"])}
    if template:
        t = copy.deepcopy(template)
        t.pop("_base", None)
        mass = t.get("material", {}).get("input_mass_kg")
        fin = t.get("material", {}).get("finished_mass_kg")
        part = {**t, "part": part["part"], "material": part["material"]}
        part["material"].setdefault("input_mass_kg", mass)
        if fin is not None:
            part["material"].setdefault("finished_mass_kg", fin)
    return part


def cmd_from_heatnumber(args) -> int:
    found = heatnumber.load_all(args.source)
    template = load_part(args.template) if args.template else None
    if args.template:  # keep the template's relative paths pointing where they did
        template = _resolve_template_paths(template)
    if len(found) > 1 and args.part:
        raise SystemExit("--part names one part, but this source holds "
                         f"{len(found)}; leave it out")
    parts = [_part_from_heatnumber(g, template, args.part) for g in found]
    if args.out_dir:
        d = Path(args.out_dir)
        d.mkdir(parents=True, exist_ok=True)
        seen: dict[str, int] = {}
        for p in parts:
            stem = re.sub(r"[^A-Za-z0-9._-]+", "_", str(p["part"])) or "part"
            seen[stem] = seen.get(stem, 0) + 1
            if seen[stem] > 1:
                stem = f"{stem}-{seen[stem]}"
            (d / f"{stem}.yaml").write_text(yaml.safe_dump(p, sort_keys=False),
                                            encoding="utf-8")
        print(f"wrote {len(parts)} part file(s) to {d}", file=sys.stderr)
        return 0
    if len(parts) > 1 and args.out:
        raise SystemExit(f"this source holds {len(parts)} parts; use --out-dir")
    _write(yaml.safe_dump_all(parts, sort_keys=False), args.out)
    return 0


def _resolve_template_paths(t: dict) -> dict:
    from .estimate import _resolve_paths

    return _resolve_paths(t)


def cmd_study(args) -> int:
    from .study import rules_of_thumb

    res = rules_of_thumb.run_all(_reg(args))
    Path(args.out).mkdir(parents=True, exist_ok=True)
    for name, data in res.items():
        (Path(args.out) / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")
    print(rules_of_thumb.summary(res))
    return 0


def _write(text: str, out: str | None) -> None:
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cradlecut", description=(
        "Cradle-to-gate carbon of a machined part: stock material by mill route plus "
        "machining electricity by grid region, with uncertainty ranges."))
    ap.add_argument("--version", action="version", version=f"cradlecut {__version__}")
    ap.add_argument("--pack", action="append", help="extra YAML data pack (repeatable)")
    ap.add_argument("--no-plugins", action="store_true", help="skip entry-point plugins")
    sub = ap.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("estimate", help="estimate one or more part files")
    e.add_argument("parts", nargs="+")
    e.add_argument("--format", choices=["md", "json", "csv", "pact"], default="md",
                   help="pact: a PACT 3.0.3 ProductFootprint per part, for customers")
    e.add_argument("--company", default="", help="your company name (for --format pact)")
    e.add_argument("--company-id", default="", help="a URN for your company (for --format pact)")
    e.add_argument("--samples", type=int, default=5000)
    e.add_argument("--seed", type=int, default=0)
    e.add_argument("--out")
    e.set_defaults(fn=cmd_estimate)

    f = sub.add_parser("factors", help="list material factors")
    f.add_argument("--material")
    f.set_defaults(fn=cmd_factors)

    g = sub.add_parser("grid", help="list eGRID subregions and grid sources")
    g.add_argument("--release", help="rev1 or rev2 (default rev2)")
    g.set_defaults(fn=cmd_grid)

    m = sub.add_parser("machines", help="list machine profiles and energy models")
    m.set_defaults(fn=cmd_machines)

    ft = sub.add_parser("fit", help="fit idle power and specific cutting energy to your runs")
    ft.add_argument("runs", help="CSV: cycle_time_min, removed_volume_cm3, kwh")
    ft.add_argument("--out")
    ft.set_defaults(fn=cmd_fit)

    h = sub.add_parser("from-heatnumber", help="make a part file from heatnumber output")
    h.add_argument("source", help="certificate.json, a PACT json, a packet .zip, or a "
                                  "folder of heatnumber output (one part per PACT file)")
    h.add_argument("--template", help="part file to copy process and grid blocks from")
    h.add_argument("--part", help="part number to use (single-part sources only)")
    h.add_argument("--out", help="write one part file here")
    h.add_argument("--out-dir", help="write one part file per PACT file into this folder")
    h.set_defaults(fn=cmd_from_heatnumber)

    j = sub.add_parser("jobs", help="estimate every part on a job-list CSV (one row per "
                                     "operation, like a router)")
    j.add_argument("joblist", nargs="?")
    j.add_argument("--template", action="store_true", help="print a filled-in example CSV")
    j.add_argument("--region", help="eGRID subregion for rows without a region column")
    j.add_argument("--release", help="eGRID release, rev1 or rev2 (default rev2)")
    j.add_argument("--format", choices=["md", "csv", "json", "pact"], default="md")
    j.add_argument("--company", default="", help="your company name (for --format pact)")
    j.add_argument("--company-id", default="", help="a URN for your company, e.g. "
                   "urn:uuid:... or urn:lei:... (for --format pact)")
    j.add_argument("--samples", type=int, default=2000)
    j.add_argument("--seed", type=int, default=0)
    j.add_argument("--out")
    j.set_defaults(fn=cmd_jobs)

    s = sub.add_parser("study", help="run the rules-of-thumb study")
    s.add_argument("--out", default="results")
    s.set_defaults(fn=cmd_study)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
