# Plugging in your own data

Three ways, from least to most work.

## 1. A YAML pack

Write a file in the same shape as `src/cradlecut/data/materials/*.yaml` and pass it:

```yaml
pack: acme-mill-epds
boundary: product_a1_a3
quality: product_epd
checked_on: 2026-12-01
factors:
  - id: steel/epd/acme-bar
    material: steel
    route: scrap_eaf
    product_form: bar
    kg_co2e_per_kg: 0.61
    range: {kind: reported, low: 0.58, high: 0.66, note: "EPD sensitivity table"}
    mill_match: "acme"
    source_title: "ACME Steel EPD, bar"
    source_url: https://example.com/acme-epd.pdf
    locator: "Table 3"
```

```bash
cradlecut --pack acme.yaml estimate part.yaml
export CRADLECUT_PACKS=/path/acme.yaml:/path/machines.yaml   # or set it once
```

For a stainless mill EPD use `material: stainless`; a `mill_match` hit then beats the
scrap-share figures. A pack can also hold `mills:` (name pattern to route), `machines:` (power profiles) or
`regions:` (a grid table in the eGRID shape).

## 2. A Python plugin

Expose a function on the `cradlecut.plugins` entry point:

```toml
# your package's pyproject.toml
[project.entry-points."cradlecut.plugins"]
myshop = "myshop.cradlecut_plugin:register"
```

```python
# myshop/cradlecut_plugin.py
from cradlecut import Range

class MeterAPI:
    """Grid source: a part file uses grid: {source: meter_api, site: plant-2}."""
    def factor(self, spec, reg):
        g = fetch_rate(spec["site"])            # your code
        return Range.pct(g, 5), {"source": "meter_api", "site": spec["site"]}, []

def spindle_log(step, reg):
    """Energy model: model: spindle_log in a process step."""
    kwh = read_log(step["log"])               # your code
    return Range.pct(kwh, 5, kind="reported"), {"model": "spindle_log"}, []

def register(reg):
    reg.add_pack("/path/to/our_epds.yaml")
    reg.add_grid_source("meter_api", MeterAPI())
    reg.add_energy_model("spindle_log", spindle_log)
```

A grid source returns `(Range kg/kWh, provenance dict, warnings)`. An energy model returns
`(Range kWh per part, provenance dict, warnings)`.

## 3. heatnumber

`cradlecut from-heatnumber` reads heatnumber's `certificate.json`, `pact-*.json` or its
package zip and writes a part file. Nothing from heatnumber needs to be installed.
