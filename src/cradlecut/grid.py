"""Grid carbon sources. Each source turns the part file's ``grid`` block into kg CO2e per kWh
as a Range.

Built-ins:
  constant  a number you give (a utility's published rate, a supplier contract)
  egrid     EPA eGRID2023 subregion annual output rate (rev2 by default, rev1 kept)
  hourly    an hourly CSV (Open Grid Emissions format, or datetime + kg_co2e_per_kwh),
            averaged over the hours you machine
"""

from __future__ import annotations

import csv
from datetime import datetime
from importlib import resources
from pathlib import Path

from .model import Range

LB_PER_MWH_TO_KG_PER_KWH = 0.45359237 / 1000
ANNUAL_SPREAD_PCT = 15


class Constant:
    name = "constant"

    def factor(self, spec: dict, reg):
        v = float(spec["kg_co2e_per_kwh"])
        r = Range.from_spec(v, spec.get("range"),
                            Range.pct(v, 10, 10, "assumed", "constant rate; +/-10% assumed"))
        # `source` selects this grid source, so the rate's own citation is `source_title`.
        title = spec.get("source_title")
        prov = {"source": "constant", "source_title": title or "user supplied"}
        return r, prov, [] if title else ["grid rate has no source named (set source_title)"]


class Egrid:
    name = "egrid"

    def factor(self, spec: dict, reg):
        table_name = spec.get("release")
        if table_name is None:
            table_name = reg.default_grid_table()
        elif table_name in ("rev1", "rev2"):
            table_name = f"egrid2023-{table_name}"
        t = reg.grid_tables[table_name]
        region = str(spec.get("region", "US")).upper().replace(".", "").replace(" ", "")
        if region in ("USA", "USTOTAL"):
            region = "US"
        if region not in t["regions"]:
            raise KeyError(f"no eGRID subregion {region!r}; run `cradlecut grid` to list them")
        row = t["regions"][region]
        basis = spec.get("basis", "total")
        key = {"total": "co2e", "co2": "co2", "nonbaseload": "nonbaseload_co2e"}[basis]
        mode = float(row[key]) * LB_PER_MWH_TO_KG_PER_KWH
        nb = float(row["nonbaseload_co2e"]) * LB_PER_MWH_TO_KG_PER_KWH
        r = Range.pct(mode, ANNUAL_SPREAD_PCT, ANNUAL_SPREAD_PCT, "assumed",
                      "annual average stands in for the hours you run; +/-15% assumed")
        prov = {"source": "egrid", "pack": table_name, "region": region,
                "region_name": row.get("name", ""), "basis": basis,
                "source_title": t.get("title", ""), "source_url": t.get("source_url", ""),
                "locator": t.get("locator", ""), "checked_on": str(t.get("checked_on", "")),
                "nonbaseload_kg_per_kwh": nb}
        return r, prov, []


def _rows(path: str | Path):
    p = str(path)
    if p.startswith("builtin:"):
        text = (resources.files("cradlecut") / "data" / "grid" / p[8:]).read_text(encoding="utf-8")
    else:
        text = Path(p).read_text(encoding="utf-8-sig")  # Excel CSV UTF-8 adds a byte-order mark
    return list(csv.DictReader(line for line in text.splitlines() if not line.startswith("#")))


def _parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.strip().replace("Z", "+00:00"))


class Hourly:
    """Columns accepted: OGE (datetime_local plus a consumed_co2e_rate_lb_per_mwh_* column) or
    any file with a datetime column and kg_co2e_per_kwh. Times are read with their offset;
    the schedule filter uses each row's own local clock."""

    name = "hourly"

    def factor(self, spec: dict, reg):
        rows = _rows(spec["path"])
        if not rows:
            raise ValueError("hourly grid file is empty")
        cols = rows[0].keys()
        col = spec.get("column")
        if col is None:
            for c in ("kg_co2e_per_kwh",
                      "consumed_co2e_rate_lb_per_mwh_for_electricity_adjusted",
                      "consumed_co2e_rate_lb_per_mwh_for_electricity"):
                if c in cols:
                    col = c
                    break
        if col is None:
            raise ValueError(f"no rate column found in {spec['path']}; set grid.column")
        k = LB_PER_MWH_TO_KG_PER_KWH if "lb_per_mwh" in col else 1.0
        tcol = spec.get("time_column") or next(
            c for c in ("datetime_local", "datetime", "timestamp", "datetime_utc") if c in cols)
        sched = spec.get("schedule", {})
        h0, h1 = (int(h) for h in sched.get("hours", [0, 24]))
        if not (0 <= h0 <= 24 and 0 <= h1 <= 24):
            raise ValueError(f"schedule hours {[h0, h1]} must be between 0 and 24")
        # A shift that runs past midnight, such as [22, 6], wraps: 22:00 to 05:59.
        wraps = h0 > h1
        weekdays = sched.get("weekdays_only", False)
        start = sched.get("start")
        end = sched.get("end")
        vals = []
        for r in rows:
            ts = _parse_ts(r[tcol])
            day = ts.date().isoformat()
            if start and day < str(start):
                continue
            if end and day > str(end):
                continue
            if weekdays and ts.weekday() >= 5:
                continue
            in_shift = (ts.hour >= h0 or ts.hour < h1) if wraps else h0 <= ts.hour < h1
            if not in_shift:
                continue
            vals.append(float(r[col]) * k)
        if not vals:
            raise ValueError("schedule selects no hours from the grid file")
        vals.sort()
        mean = sum(vals) / len(vals)

        def q(p):
            return vals[min(len(vals) - 1, max(0, round(p * (len(vals) - 1))))]

        r = Range(min(q(0.05), mean), mean, max(q(0.95), mean), "reported",
                  "P5 to P95 of the hourly rates in the schedule: the hour a part runs in "
                  "is not known")
        prov = {"source": "hourly", "path": str(spec["path"]), "column": col,
                "hours_used": len(vals), "schedule": sched,
                "min_kg_per_kwh": vals[0], "max_kg_per_kwh": vals[-1]}
        return r, prov, []


def register_builtins(reg) -> None:
    for s in (Constant(), Egrid(), Hourly()):
        reg.add_grid_source(s.name, s)
