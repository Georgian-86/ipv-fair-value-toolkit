# Excel sign-off pack

```bash
ipv export-pack --as-of 2026-08-04
```

writes `out/ipv_signoff_YYYYMMDD.xlsx`:

| Sheet | Contents |
|---|---|
| Summary | adjustment totals by asset class with running totals across runs |
| IPV_Results | per-instrument consensus, deviation, hierarchy level and adjustments, breaches first |
| Findings | the checks' findings, severity-ranked and colour-coded |
| Sign_Off | prepared / reviewed / signed-off block, filled by the macro |

Import `IPVPack.bas` (Alt+F11, File > Import File), save as `.xlsm`. Macros:

- `BuildBreachSummary` extracts tolerance breaches to a dedicated sheet so sign-off happens against an explicit list.
- `SignOff` stamps reviewer + timestamp and protects the sheet; refuses a second stamp.
- `ExportSummaryPDF` prints the Summary sheet to PDF.

Excel presents; the pipeline calculates. A workbook typo can never move a valuation adjustment.
