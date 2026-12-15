"""Read a shop's job list (one row per operation, like a router or a traveler) and estimate
every part on it.

Rows that share a part number are one part. Material columns are read from the first row of
each part that has them; every row with an operation adds one process step. Column names are
case-insensitive and unknown columns are ignored, so an export from a job-shop system can be
used after renaming a few headers.

Columns
  part                 part number (required)
  quantity             parts on the order (default 1)
  material             steel, stainless or aluminum (default steel)
  grade                1018, 316L, 6061 ... (a stainless grade moves steel to stainless)
  factor | mill | route | scrap_share | recycled_content | kg_co2e_per_kg (+ source)
                       how the stock factor is chosen; see `cradlecut factors`
  input_mass_kg        stock bought per part (required)
  finished_mass_kg     part as shipped (optional, for chip metrics)
  region               eGRID subregion, e.g. RFCE (or set --region for the whole file)
  grid_kg_per_kwh      a rate of your own instead of eGRID (+ grid_source to cite it)
  op                   operation name, e.g. 10-saw or mill
  kwh                  metered kWh per part                       -> metered
  power_kw | machine   with cycle_time_min                        -> power_time
  p0_kw, k_kj_per_cm3, removed_volume_cm3 with cycle_time_min     -> idle_plus_cutting
  nameplate_kw, utilization with cycle_time_min                   -> nameplate
  model                to force one of the models above
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

MATERIAL_KEYS = ("material", "grade", "factor", "mill", "route", "product_form",
                 "scrap_share", "recycled_content", "kg_co2e_per_kg", "source", "source_url",
                 "input_mass_kg", "finished_mass_kg")
STEP_KEYS = ("kwh", "wh", "power_kw", "machine", "cycle_time_min", "p0_kw", "k_kj_per_cm3",
             "removed_volume_cm3", "removed_mass_kg", "density_g_cm3", "nameplate_kw",
             "utilization", "fit")
NUMERIC = {"scrap_share", "recycled_content", "kg_co2e_per_kg", "input_mass_kg",
           "finished_mass_kg", "kwh", "wh", "power_kw", "cycle_time_min", "p0_kw",
           "k_kj_per_cm3", "removed_volume_cm3", "removed_mass_kg", "density_g_cm3",
           "nameplate_kw", "utilization", "grid_kg_per_kwh"}

TEMPLATE = """\
part,quantity,material,grade,mill,route,input_mass_kg,finished_mass_kg,region,op,machine,power_kw,cycle_time_min,kwh
BRK-100,250,steel,1018,Nucor Steel Marion OH,,2.4,1.1,SRMW,10-saw,,1.5,2,
BRK-100,,,,,,,,,20-mill,vmc-3axis-metered-example,,18,
BRK-100,,,,,,,,,30-drill-tap,,0.9,4,
LID-7,40,aluminum,6061,,,0.9,0.35,SRMW,10-mill,,,,0.42
VLV-316,12,stainless,316L,,,3.1,1.4,SRMW,10-lathe,,7.5,22,
"""


def _num(key: str, v: str):
    if key not in NUMERIC:
        return v
    try:
        return float(v.replace(",", ""))
    except ValueError as e:
        raise ValueError(f"column {key!r}: {v!r} is not a number") from e


def _model(step: dict) -> str:
    if "model" in step:
        return step["model"]
    if "kwh" in step or "wh" in step:
        return "metered"
    if "k_kj_per_cm3" in step or "fit" in step:
        return "idle_plus_cutting"
    if "nameplate_kw" in step:
        return "nameplate"
    if ("power_kw" in step or "machine" in step) and "cycle_time_min" in step:
        return "power_time"
    raise ValueError("an operation row needs kwh, or power_kw or machine with cycle_time_min, "
                     "or nameplate_kw with cycle_time_min")


def read_jobs(source: str | Path | io.TextIOBase, region: str | None = None,
              grid_release: str | None = None) -> list[dict]:
    """Turn a job-list CSV into part specs that ``estimate`` accepts, in file order."""
    if isinstance(source, (str, Path)):
        base = Path(source).parent
        text = Path(source).read_text(encoding="utf-8-sig")
    else:
        base = Path(".")
        text = source.read()
    rows = csv.DictReader(line for line in io.StringIO(text) if not line.startswith("#"))
    parts: dict[str, dict] = {}
    for n, raw in enumerate(rows, start=2):
        row = {str(k).strip().lower(): str(v).strip() for k, v in raw.items()
               if k is not None and v is not None and str(v).strip() != ""}
        if not row:
            continue
        try:
            pn = row.get("part") or row.get("part_number")
            if not pn:
                raise ValueError("no part number")
            spec = parts.setdefault(pn, {"part": pn, "quantity": 1, "material": {},
                                         "process": [], "_base": str(base),
                                         "_rows": []})
            spec["_rows"].append(n)
            if "quantity" in row:
                spec["quantity"] = int(float(row["quantity"]))
            mat = {k: _num(k, row[k]) for k in MATERIAL_KEYS if k in row}
            if mat and not spec["material"]:
                spec["material"] = mat
            elif mat:
                for k, v in mat.items():
                    spec["material"].setdefault(k, v)
            grid = None
            if "grid_kg_per_kwh" in row:
                grid = {"source": "constant",
                        "kg_co2e_per_kwh": _num("grid_kg_per_kwh", row["grid_kg_per_kwh"])}
                if "grid_source" in row:
                    grid["source_title"] = row["grid_source"]
            elif "region" in row:
                grid = {"source": "egrid", "region": row["region"]}
            if grid is not None:
                spec.setdefault("grid", grid)
            step = {k: _num(k, row[k]) for k in STEP_KEYS if k in row}
            if "model" in row:
                step["model"] = row["model"]
            if step:
                step["name"] = row.get("op") or row.get("operation") or \
                    f"op{len(spec['process']) + 1}"
                step["model"] = _model(step)
                spec["process"].append(step)
        except ValueError as e:
            raise ValueError(f"row {n}: {e}") from e
    out = []
    for spec in parts.values():
        if "input_mass_kg" not in spec["material"]:
            raise ValueError(f"part {spec['part']} (rows {spec['_rows']}): no input_mass_kg")
        if "grid" not in spec:
            if region is None:
                raise ValueError(f"part {spec['part']}: no region column and no --region")
            spec["grid"] = {"source": "egrid", "region": region}
        if grid_release and spec["grid"].get("source") == "egrid":
            spec["grid"]["release"] = grid_release
        spec["material"].setdefault("material", "steel")
        spec.pop("_rows")
        out.append(spec)
    if not out:
        raise ValueError("the job list has no rows")
    return out
