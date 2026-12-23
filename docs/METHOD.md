# Method

## Footprint

    PCF = m_in x f  +  sum over steps ( E_i x g_i )

- m_in: stock mass bought, kg. Finished mass is used only for chip metrics.
- f: material factor, kg CO2e per kg, from the ladder in `materials.py`.
- E_i: electricity of step i, kWh per part, from its energy model.
- g_i: grid rate, kg CO2e per kWh. eGRID values are converted from lb/MWh by 0.45359237/1000.

Cut-off approach: chips leave the boundary with no credit. Same rule as the author's thesis.

## Material ladder

1. user: `kg_co2e_per_kg` in the part file (cite it with `source`).
2. mill_epd: a product EPD whose `mill_match` pattern matches the mill name, and whose
   product form matches when both are given.
3. heatnumber: the factor heatnumber chose (PACT export), with heatnumber's tier.
4. route: worldsteel 2025 route average (crude steel), route given or looked up from the mill
   registry. Aluminum: Aluminum Association primary or secondary ingot, or a linear blend by
   recycled content. Stainless: the world stainless association figure for the melt's scrap
   share (`scrap_share`), linear between the published 30%, 50%, 75% and 85% points and held
   at the end point outside them.
5. default: BF-BOF route average for steel, primary ingot for aluminum, with a warning.
   Stainless: the 50% scrap figure as the mode, with the range running from the 85% scrap
   figure to the 30% scrap figure, flagged. This is a mid value, not a conservative one: the
   30% figure reflects nickel pig iron routes, and the range carries that spread into P95.

**Stainless grades on a steel part.** If `material` is steel but `grade` reads as stainless
(AISI 2xx, 3xx and 4xx such as 304, 316L, 410, 17-4 PH; duplex 2205 and 2507; UNS S2, S3 and
S4 numbers; EN 1.4xxx; prefixes TP, SS, SUS, AISI and F), the part moves to the stainless
ladder, because a carbon-steel factor would usually understate it: the stainless figures run
from 1.95 to 6.80 kg CO2e/kg, the carbon-steel route averages from 0.71 to 2.66. A factor named in
the part file is kept with a warning. A factor heatnumber chose is set aside, since heatnumber
picks carbon-steel factors. Carbon and alloy grades (1018, 4140, 12L14, A36, A105) do not
match.

A heatnumber `flagged_default` is dropped in favor of rung 4 when the certificate names a mill
in the registry, since a route average is better information than a conservative proxy.

## Energy models

| Model | Inputs | Range |
|---|---|---|
| metered | kwh or wh | +/-10% assumed, or `kwh_range_pct` from your repeats |
| power_time | power_kw or machine profile, cycle_time_min | +/-15% for given power; profile's own range |
| idle_plus_cutting | P0 (kW), k (kJ/cm3), cycle time, removed volume or mass | +/-2 SE from `cradlecut fit` (reported), else +/-10% P0, +/-25% k (assumed) |
| nameplate | nameplate_kw, utilization | 0.4x to 2x (assumed) |

E = P0 t + k V is the idle plus specific cutting energy form used by Gutowski and co-workers
for machining. cradlecut ships no literature value for k: it depends on the machine and the
cut, so it is fitted to your runs (least squares through the origin, two parameters).

## Grid

- egrid: annual subregion rate, +/-15% assumed for the gap between an annual average and the
  hours you run. The non-baseload rate is reported as an upper-bound sensitivity.
- hourly: mean of the hourly rates inside the schedule (`hours: [7, 15]` is 07:00 to 14:59 on each
  row's own clock; a shift past midnight such as `[22, 6]` wraps); the range is the P5 to P95 of those
  hours (reported), since the hour a given part runs is not known.
- constant: your number, +/-10% unless you give a range. Cite it with `source_title`
  (`source` selects the grid source, so it cannot carry the citation).

## Ranges and Monte Carlo

Each input is triangular (low, mode, high). The point estimate uses the modes. Monte Carlo
draws every input independently (default 5000 samples, seeded, pure Python), and reports
P5, P50, P95. Steps that share a grid block share one grid draw.

Variance shares are first order: Var(E[y | x_i]) / Var(y), estimated by sorting the samples on
x_i and averaging within 20 equal-count bins. They need not sum to exactly 1.

Range rules for the shipped packs:

- worldsteel route averages: low is the CO2-only value, high is +25% (assumed: a global
  average says little about one mill).
- Nucor hot-rolled sheet average: lowest to highest of the five mills in the EPD (reported).
- Single-mill EPDs: +/-10% (assumed); industry averages +/-15% (assumed).

## Break-even (FINDINGS A)

Per kg of stock, machining share s = P t g / (f + P t g). Solving for t:
t = s / (1 - s) x f / (P g).

## Job lists

`cradlecut jobs list.csv` reads one row per operation, the way a router or traveler lists
them. Rows that share a part number are one part: the first row that has material columns
sets the stock, and every row with an operation column adds a step. The energy model is
picked from the columns present: `kwh` gives metered; `power_kw` or `machine` with
`cycle_time_min` gives power x time; `k_kj_per_cm3` (or `fit`) gives idle plus cutting;
`nameplate_kw` gives nameplate. `cradlecut jobs --template` prints an example. The order total
is the per-part estimate times quantity. The table also sums each order's P5 and P95, which
overstates the spread of the sum because the parts share inputs that are not independent.

## Customer PCF file (PACT)

`--format pact` writes a PACT Technical Specifications 3.0.3 ProductFootprint per part:
declared unit one piece, product mass the finished mass, and the point estimate as
pcfExcludingBiogenicUptake, pcfIncludingBiogenicUptake and fossilGhgEmissions (steel and
aluminum hold no biogenic carbon). The range, the terms, the stock factor and any heatnumber
certificate travel in a data model extension. Five schema-required properties are facts about
the shop's own method that cradlecut cannot know: the reference period, the fossil carbon
content of the piece, the IPCC GWP set, the standard claimed, and the share of emissions
exempted. They come from the part file's `declaration` block; any that are missing are left
out and listed as gaps, the file is marked DRAFT, and the format check says which. The same
rule as heatnumber's PACT export: nothing is guessed.
