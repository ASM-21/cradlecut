# Findings: rules of thumb, tested

Four things shop people say about the carbon of a machined part, checked against public
factors and one metered machining fleet. Every number here is recomputed from
`results/*.json` by `claimledger check`; regenerate with `cradlecut study`.

Setup: machining at the metered fleet mean of 1.135 kW (3-axis VMCs, author's thesis case
study), grid rates from eGRID2023 rev2 total output CO2e, material factors from the data
packs in `src/cradlecut/data`. Footprint is per kg of stock bought, cut-off approach.

## A. "Machining energy is noise next to the material"

Mostly true, and the exceptions are predictable. The useful number is machine minutes per kg
of stock: machining passes 10% of the footprint at

    t = s / (1 - s) x f / (P x g),  with s = 0.10

where f is the material factor (kg CO2e/kg), P the machine's mean power (kW) and g the grid
rate (kg CO2e/kWh). Minutes per kg of stock before machining reaches 10%:

| Stock material | Upstate NY (NYUP) | RFC East | US average | SERC Midwest (SRMW) |
|---|---:|---:|---:|---:|
| EAF merchant bar, Nucor Frostproof EPD | 36 | 15 | 11 | 7 |
| Scrap EAF, worldsteel route average (crude) | 38 | 15 | 12 | 7 |
| EAF hot-rolled sheet, Nucor EPD average | 66 | 27 | 21 | 13 |
| Fabricated plate, AISC EPD | 92 | 37 | 29 | 18 |
| BF-BOF hot-rolled coil, Cliffs Burns Harbor EPD | 109 | 44 | 34 | 21 |
| BF-BOF, worldsteel route average (crude) | 142 | 57 | 45 | 28 |
| Secondary aluminum ingot, Aluminum Association EPD | 28 | 11 | 9 | 5 |
| Primary aluminum ingot, Aluminum Association EPD | 454 | 184 | 143 | 88 |

Across the steel rows and eight eGRID subregions the break-even runs from 5.9 to 141.9
minutes per kg. For EAF bar in SERC Midwest it is 7.0 minutes per kg: a 2 kg blank on the
machine for 15 minutes is already past it.

Rule, tested: on primary aluminum or BF-BOF steel, ignore machining unless the part spends
hours per kg on the machine. On EAF steel or recycled aluminum, measure it once cycle time
passes a few minutes per kg, and more so on coal-heavy grids.

## B. "Pick a cleaner mill" beats "pick a cleaner grid"

True, by a wide margin. A 2 kg steel blank machined for 20 minutes in SERC Midwest, starting
from the BF-BOF route average:

- Switching the steel to the scrap EAF route cuts the part's footprint by 70%.
- Moving the shop to the cleanest subregion in the table (upstate NY) cuts it by 3%.

The route swap is worth 22.6 times the grid swap. Both route values are crude-steel averages,
so a product EPD for your actual stock is the better input; the gap between routes is the
point. The material factor carries 99% of the variance of the base case.

## C. "Nameplate power is good enough"

False. On the metered fleet, mean power was 8.5% of nameplate. Pricing the same EAF bar part
(2 kg blank, 20 minutes, RFC West grid) at nameplate lifts the machining share from 10.4%
to 57.7%. Meter one run, or use cycle time times a measured average power.

## D. "Chips are free"

False within a cradle-to-gate boundary. The aluminum pump housing set from the thesis case
study buys 2.398 kg of stock and ships 0.513 kg: 79% of the stock leaves as chips (body 76%,
lid 86%). With no recycling credit inside the boundary, that share of the material term is
paid for and thrown away. Near-net stock is usually a bigger lever than any change at the
machine.

## The hour of day

Hourly rates for MISO in July 2024 (Open Grid Emissions) ran from 0.370 to 0.551 kg CO2e/kWh,
a 49% spread between the cleanest and dirtiest hour. But a weekday day shift averaged
0.472 against 0.474 for all hours: moving a normal shift around within the day changes the
machining term by well under 1%. The hour matters only for work that can move by days or to
specific low hours, and the machining term is small to begin with (A).

## Limits

One metered fleet sets machine power; another shop can differ, which is why `cradlecut fit`
exists. Route averages from worldsteel stop at crude steel. Grid rates are annual averages
except in the hourly section. Ranges marked "assumed" are judgments, not measurements; see
docs/METHOD.md.
