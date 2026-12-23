# Changelog

## 0.2.0 (unreleased)

- `cradlecut jobs`: estimate a whole job list from a router-style CSV, one row per
  operation. Per-part and per-order totals, flagged defaults listed, CSV, JSON, Markdown or
  PACT out. `cradlecut jobs --template` prints an example.
- Stainless steel: world stainless association cradle-to-gate figures by scrap share (2024
  report, production year 2022), interpolated for a given `scrap_share`, flagged default with
  the full range when it is unknown. A steel part whose grade reads as stainless moves to
  these figures, and a carbon-steel factor from heatnumber is set aside for it.
- `--format pact`: a PACT 3.0.3 ProductFootprint per finished piece, with a `declaration`
  block for the facts only the shop can state, gaps listed and a format check. Extension
  schema in docs/.
- heatnumber hook: reads a job's output folder (`out/` or `out/pact/`, file names
  `<part>.pact.json` and `.pact-draft.json`) and packets with several PO lines, one part file
  each (`--out-dir`). Carries the grade, and warns on values awaiting review, provisional
  certificates and draft PACT files.
- heatnumber stainless factors: a heatnumber PACT file that says `steelFamily: stainless`
  (heatnumber D-58) is read as stainless, and its factor is kept when it is a mill EPD or the
  USITC US stainless average for the form. heatnumber's flagged stainless proxy is dropped in
  favour of the world stainless figure and its full scrap-share range. Files without
  `steelFamily` behave as before.
- Constant grid rates are cited with `source_title`. Before, `source` both picked the grid
  source and was read as its citation, so a constant rate never warned that it had none.
- New CSV columns `order_kg_co2e` and `flagged_default` (appended at the end).
- Material names accept aliases: stainless steel, carbon steel, alloy steel, aluminium.
- Hourly grid schedules that cross midnight, such as a third shift `hours: [22, 6]`, now select
  22:00 to 05:59. Before, they selected no hours and the estimate stopped with an error. Hours
  outside 0 to 24 are refused with a clear message.
- `cradlecut fit` and hourly grid files read a CSV saved by Excel as "CSV UTF-8". Before, the
  byte-order mark Excel writes made the first column name unreadable and both stopped with an
  error. They are also read as UTF-8 on Windows, not the system code page.

## 0.1.0 (2026-12-08)

First release.
