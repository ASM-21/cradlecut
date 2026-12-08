# Data gaps

What is missing or weaker than it looks, and what would close it.

- **eGRID2023 rev2 workbook not read.** Rev2 values were typed from EPA's rev2 summary-table
  PDF and spot-checked twice; the xlsx could not be downloaded from this environment. Rev1
  values match a public copy of the subregion output rate table, but EPA no longer links the
  rev1 PDF (verified level: index). Close it: diff both tables against the EPA workbook.
- **Open Grid Emissions licence for v0.8.0.** The Zenodo release of the dataset is CC BY 4.0;
  the v0.8.0 file bundled here came from the project's public bucket and is assumed to carry
  the same licence. Confirm before a public release.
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
