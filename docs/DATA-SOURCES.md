# Data sources

Every value below was read from the source on 2026-12-06 unless the verified column says
otherwise. Values are per kg of product (EPDs declare per metric ton).

## Steel

| Factor id | kg CO2e/kg | Source | Where | Verified |
|---|---:|---|---|---|
| steel/route/bf_bof | 2.66 (CO2 only 2.34) | worldsteel, Sustainability Indicators 2025, data year 2024 | p. 5 | fulltext |
| steel/route/dri_eaf | 1.66 (1.47) | same | p. 5 | fulltext |
| steel/route/scrap_eaf | 0.71 (0.69) | same | p. 5 | fulltext |
| steel/route/global_average | 2.18 (1.92) | same | p. 5 | fulltext |
| steel/epd/nucor-hot-rolled-sheet | 1.24 | Nucor EPD Hot-Rolled Sheet, ASTM EPD 449, issued 2023-04-21 | Table 2 p. 13; Table 6 p. 16 | fulltext |
| steel/epd/nucor-hrs-berkeley | 1.58376 | same, by mill | Table 6 p. 16 | fulltext |
| steel/epd/nucor-hrs-gallatin | 1.20971 | same | Table 6 p. 16 | fulltext |
| steel/epd/nucor-hrs-arkansas | 1.29611 | same | Table 6 p. 16 | fulltext |
| steel/epd/nucor-hrs-indiana | 1.06313 | same | Table 6 p. 16 | fulltext |
| steel/epd/nucor-hrs-decatur | 1.02680 | same | Table 6 p. 16 | fulltext |
| steel/epd/nucor-frostproof-bar | 0.678 | Nucor EPD Rebar and Merchant Bar (Frostproof), ASTM EPD 439, issued 2023-03-10 | Table 2 p. 13, unfabricated | fulltext |
| steel/epd/cliffs-burns-harbor-hrc | 2.04 | Cleveland-Cliffs EPD Steel Coil, SCS-EPD-10189, valid 2024-06-20 to 2029-06-19 | Tables 5 and 6, p. 14 | fulltext |
| steel/epd/cliffs-cleveland-works-hrc | 2.25 | same | Tables 5 and 6, p. 14 | fulltext |
| steel/epd/aisc-fabricated-plate | 1.73 | AISC EPD Fabricated Steel Plate, UL 4789556099.101.1, issued 2021-01-01 | Table 2 p. 8 | fulltext |

worldsteel values stop at crude steel; the expanded figure (CO2, CH4, N2O and upstream mining)
is the factor. EPD values are A1 to A3. GWP methods differ (IPCC AR5 for most; Frostproof is
TRACI 2.1); the difference is small next to the ranges.

## Aluminum

| Factor id | kg CO2e/kg | Source | Where | Verified |
|---|---:|---|---|---|
| aluminum/epd/na-primary-ingot | 8.51 | The Aluminum Association, EPD Primary Aluminum Ingot, UL 4790545973.102.1, issued 2022-09-27 | Table 5 p. 9 | fulltext |
| aluminum/epd/na-secondary-ingot | 0.526 | The Aluminum Association, EPD Secondary Aluminum Ingot, UL 4790545973.101.1 | Table 5 p. 9 | fulltext |

Ingot only: extrusion or rolling to bar or plate adds to both.

## Stainless steel

| Factor id | kg CO2e/kg | Source | Where | Verified |
|---|---:|---|---|---|
| stainless/scrap/85pct | 1.95 | world stainless association, Stainless Steel CO2 Emission Report, September 2024, production year 2022 | Table 2 p. 9 | index |
| stainless/scrap/75pct | 2.45 | same | Table 2 p. 9 | index |
| stainless/scrap/50pct | 3.70 | same | Table 2 p. 9 | index |
| stainless/scrap/30pct | 6.80 | same | Table 2 p. 9 | index |

Each total is scope 1 (0.41) plus scope 2 (0.39) plus scope 3 for that scrap share (1.15,
1.65, 2.90, 6.00); the report gives the scope 1 and 2 averages on p. 7. Scope 3 is mostly
ferroalloys (FeNi, FeCr, FeMo), which is why the scrap share of the melt moves the total so
much. The report calls the figures cradle to gate and labels them CO2; it names no GWP set
and gives no split by grade family or product form. Read on 2026-12-15 through two text
extractions of the published PDF, which agreed; see DATA-GAPS.

## Grid

- eGRID2023 rev2 (default): EPA eGRID2023 Summary Tables rev2, Table 1, subregion output
  emission rates, lb/MWh: CO2, CO2e and non-baseload CO2e for 27 subregions and the US.
  All 84 values rechecked against a fresh read of the table on 2026-12-08.
- eGRID2023 rev1: the original January 2025 release of the same table, kept to reproduce older results.
- Hourly: Open Grid Emissions v0.8.0 (Singularity Energy), MISO balancing area, July 2024,
  consumed CO2e rate for electricity (plain and adjusted). 744 hours. The v0.8.0 dataset
  (2005-2025 early release) is published on Zenodo under CC BY 4.0, checked 2026-12-08.

## Mills

`data/mills/mills.yaml` maps a mill name to its route only where the mill's own EPD states
it: Nucor (EAF), Cleveland-Cliffs Burns Harbor and Cleveland Works (BF-BOF).

## Machine profile

`vmc-3axis-metered-example`: fleet mean 1.135 kW, idle 0.464 kW (window 0.425 to 0.471),
mean power 8.5% of nameplate. From the author's own metered runs (thesis case study, one lab).
It is an example; meter your own machine.
