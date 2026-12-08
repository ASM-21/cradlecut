# cradlecut

**Rules of thumb, tested.** Cradle-to-gate carbon of a machined part: the stock you buy, by
mill and route, plus the electricity the machine uses, by grid region. Every input carries a
range and a source, and the answer comes with P5 to P95 and what drives it.

```
$ cradlecut estimate examples/bracket_eaf_bar.yaml
# BRK-100: 1.85 kg CO2e per part
Range P5 to P95: 1.74 to 2.04 kg CO2e (5000 Monte Carlo samples, seed 0).
| material  | 1.627  | 87.8% | ...
| mill      | 0.1928 | 10.4% | ...
```

## Quickstart

```bash
pip install -e .            # Python 3.10+, one dependency (PyYAML)
cradlecut estimate examples/bracket_eaf_bar.yaml
cradlecut factors           # material factors and their ranges
cradlecut grid              # eGRID2023 subregions (rev2 default, --release rev1)
cradlecut fit examples/runs.csv          # idle power and cutting energy from your meter
cradlecut study             # the rules-of-thumb study in FINDINGS.md
```

A part file is a few lines of YAML:

```yaml
part: BRK-100
quantity: 250
material:
  factor: steel/epd/nucor-frostproof-bar   # or: mill: "...", or route: eaf, or kg_co2e_per_kg
  input_mass_kg: 2.4
  finished_mass_kg: 1.1
grid: {source: egrid, region: SRMW}         # or constant, or an hourly CSV with a schedule
process:
  - {name: mill, model: power_time, machine: vmc-3axis-metered-example, cycle_time_min: 18}
```

From Python:

```python
from cradlecut import estimate
r = estimate("examples/bracket_eaf_bar.yaml")
r.kg_co2e, r.p5, r.p95, r.variance_shares
```

## What it does

- **Material, by the best data you have.** Your own factor, then a mill EPD found from the mill
  name, then heatnumber's factor for the heat, then the worldsteel route average, then a
  flagged conservative default. The result names the rung it used and why.
- **Machine energy, four tiers.** Metered kWh; power x time; idle + cutting (E = P0 t + k V)
  fitted to your own runs with `cradlecut fit`; nameplate x utilization as a last resort.
- **Grid carbon.** eGRID2023 subregion rates (rev2, rev1 kept), non-baseload as an upper
  bound, or an hourly file (Open Grid Emissions format) averaged over your shift.
- **Uncertainty you can read.** Each input is a triangular range labeled `reported` (spread
  from the source) or `assumed`. Monte Carlo gives P5, P50, P95, and first-order variance
  shares say which input to improve first.
- **Plug in your own data.** Drop a YAML pack (`--pack my_mill.yaml` or `CRADLECUT_PACKS`) or
  ship a plugin on the `cradlecut.plugins` entry point that adds factors, grid sources or
  energy models. See docs/PLUGINS.md.
- **heatnumber hook.** `cradlecut from-heatnumber cert.json|pact.json|package.zip
  --template part.yaml` takes the mill, route and steel factor from a mill test certificate
  read by heatnumber and adds the machining on top.

## What the study found

See FINDINGS.md. In short: on EAF bar in SERC Midwest, machining passes 10% of the
footprint after 7.0 machine minutes per kg of stock; on BF-BOF steel in upstate NY it takes
141.9. Swapping the mill route moves a steel part 22.6 times more than swapping the grid.
Pricing machining at nameplate turns a 10.4% machining share into 57.7%.

## Boundary

Cradle to gate of one part: stock as bought (input mass x factor) plus electricity of the
listed steps. Cut-off approach, so no credit for chips. Tooling, coolant, compressed air (unless
on the same meter), transport and packaging are outside. Not an ISO 14067 verified PCF; it is
a screening estimate with its sources attached.

## Docs

docs/METHOD.md (equations, ranges), docs/DATA-SOURCES.md (every factor with page and date),
docs/PLUGINS.md, docs/DATA-GAPS.md, CLAIMS.md (every quoted figure, recomputed).

## Independence

This is a personal project, separate from the author's employment. Nothing from any employer
is connected to it or used in it.

## Licence

Apache-2.0. Data packs cite their sources; eGRID is US government data; the MISO hourly
sample is from Open Grid Emissions (CC BY 4.0).
