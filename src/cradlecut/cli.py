"""cradlecut command line."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from . import __version__, export
from .energy import fit_runs
from .estimate import estimate, load_part
from .hooks import heatnumber
from .registry import Registry


def _reg(args) -> Registry:
    return Registry.default(extra_packs=args.pack or [], plugins=not args.no_plugins)


def cmd_estimate(args) -> int:
    reg = _reg(args)
    results = [estimate(p, reg, samples=args.samples, seed=args.seed) for p in args.parts]
    if args.format == "json":
        out = (export.to_json(results[0]) if len(results) == 1
               else json.dumps([r.to_dict() for r in results], indent=2) + "\n")
    elif args.format == "csv":
        out = export.to_csv(results)
    else:
        out = "\n".join(export.to_markdown(r) for r in results)
    _write(out, args.out)
    return 0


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


def cmd_from_heatnumber(args) -> int:
    got = heatnumber.load(args.source)
    part = {"part": args.part or got.get("part") or "part", "quantity": 1,
            "material": {k: v for k, v in got["material"].items()}}
    if args.template:
        t = load_part(args.template)
        t.pop("_base", None)
        mass = t.get("material", {}).get("input_mass_kg")
        fin = t.get("material", {}).get("finished_mass_kg")
        part = {**t, "part": part["part"], "material": part["material"]}
        part["material"].setdefault("input_mass_kg", mass)
        if fin is not None:
            part["material"].setdefault("finished_mass_kg", fin)
    _write(yaml.safe_dump(part, sort_keys=False), args.out)
    return 0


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
    e.add_argument("--format", choices=["md", "json", "csv"], default="md")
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
    h.add_argument("source", help="certificate.json, pact-*.json or a package .zip")
    h.add_argument("--template", help="part file to copy process and grid blocks from")
    h.add_argument("--part")
    h.add_argument("--out")
    h.set_defaults(fn=cmd_from_heatnumber)

    s = sub.add_parser("study", help="run the rules-of-thumb study")
    s.add_argument("--out", default="results")
    s.set_defaults(fn=cmd_study)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
