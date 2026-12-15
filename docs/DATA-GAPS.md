# Data gaps

What is missing or weaker than it looks, and what would close it.

- **eGRID2023 rev2 workbook not diffed cell by cell.** EPA's rev2 workbook
  (egrid2023_data_rev2.xlsx) could not be downloaded from the build environment. On
  2026-12-08 all 84 rev2 values (CO2, CO2e and non-baseload CO2e for 27 subregions and the US)
  were compared with a full fresh read of EPA's rev2 summary tables, Table 1, which EPA builds
  from that workbook: 0 mismatches. A local diff against the xlsx would close this fully.
  Rev1 values match a public copy of the subregion table; EPA no longer links the rev1 files
  (verified level: index), and rev2 is the default.
- **Stainless figures read through text extraction only.** The world stainless report could
  not be downloaded from the build environment. Two separate text extractions of the
  published PDF gave the same Table 2, and the totals equal the sum of their scope figures, so
  the values are marked verified at index, not fulltext. Reading the PDF itself would close
  this. The report gives no GWP set, no grade-family split and no product form, and its
  scope 3 values are scenarios by scrap share rather than a measured average.
- **No stainless mill EPDs yet.** North American Stainless, Outokumpu and Acerinox publish
  EPDs; each would add a mill rung for stainless the way the Nucor and Cliffs EPDs do for
  carbon steel.
- **heatnumber does not recognize stainless.** It picks carbon-steel factors for every heat,
  so a 316L certificate gets a carbon-steel number. cradlecut sets that factor aside when the
  grade reads as stainless; heatnumber itself would need the same check.
- **PACT export claims no standard and no GWP set by default.** Those are the shop's to state
  in the `declaration` block once checked.
- **No literature default for specific cutting energy (k).** A search found no table of k
  that fits arbitrary machines. cradlecut asks users to fit their own runs instead.
- **Route averages are crude steel.** Rolling and finishing are outside worldsteel's values,
  so rung 4 understates a rolled product. More mill and product EPDs close this.
- **Mill registry is small.** Three mills are mapped. Each entry needs a document from the
  mill stating its route. Candidates: other Nucor, Steel Dynamics, CMC, Gerdau and U.S. Steel
  mills with published EPDs.
- **Nucor SBQ EPD (SCS-EPD-10308)** was seen only in an EPD index, not read; not shipped.
- **AISC plate EPD** was issued 2021-01-01 with a five-year validity; check for a successor.
- **Ranges marked assumed** are judgment. A per-mill spread from more EPDs would turn several
  into reported ranges.
- **One metered fleet.** The example machine profile and the nameplate ratio come from one
  lab's machines. More shops' meter data would make Rule C and the break-even table general.
