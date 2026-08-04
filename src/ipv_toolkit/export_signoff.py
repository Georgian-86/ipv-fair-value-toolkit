"""Excel sign-off pack: Summary, IPV_Results, Findings, Sign_Off.

Excel presents; it never calculates. The companion VBA module
(excel/IPVPack.bas) adds reviewer-side workflow on top.
"""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from .config import output_dir
from .db import read_df

HEADER_FILL = PatternFill("solid", start_color="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10)
BAND_FILLS = {
    "HIGH": PatternFill("solid", start_color="F8CBAD"),
    "MEDIUM": PatternFill("solid", start_color="FFE699"),
    "LOW": PatternFill("solid", start_color="C6E0B4"),
}


def _sheet(ws, df, money_cols=()):
    ws.append(list(df.columns))
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
    for row in df.itertuples(index=False):
        ws.append(list(row))
    for j, col in enumerate(df.columns, start=1):
        longest = df[col].astype(str).str.len().max() if len(df) else len(col)
        if pd.isna(longest):
            longest = len(col)
        ws.column_dimensions[get_column_letter(j)].width = max(
            11, min(60, int(longest) + 2))
        if col in money_cols:
            for i in range(2, len(df) + 2):
                ws.cell(row=i, column=j).number_format = "#,##0.00"
    ws.freeze_panes = "A2"


def export_pack(engine, as_of: str) -> str:
    out = output_dir()
    out.mkdir(parents=True, exist_ok=True)
    path = out / ("ipv_signoff_%s.xlsx" % as_of.replace("-", ""))

    results = read_df(engine,
                      "SELECT * FROM ipv_results WHERE as_of = :d "
                      "ORDER BY breach DESC, ABS(COALESCE(deviation_bps,0)) DESC",
                      {"d": as_of})
    findings = read_df(engine,
                       "SELECT severity_rank, check_name, check_type, severity, "
                       "severity_band, instrument_id, detail "
                       "FROM v_findings_ranked WHERE as_of = :d "
                       "ORDER BY severity_rank", {"d": as_of})
    summary = read_df(engine,
                      "SELECT * FROM v_adjustment_summary WHERE as_of = :d "
                      "ORDER BY asset_class", {"d": as_of})

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "IPV & Fair Value Adjustment Sign-Off"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "As of %s" % as_of
    total = float(results["ipv_adjustment_usd"].sum()
                  + results["closeout_adjustment_usd"].sum()) if len(results) else 0.0
    ws["A3"] = ("Instruments %d | breaches %d | findings %d | "
                "total adjustment %.2f USD"
                % (len(results), int(results["breach"].sum()) if len(results) else 0,
                   len(findings), total))
    ws.append([])
    start = ws.max_row + 1
    if len(summary):
        ws.append(list(summary.columns))
        for cell in ws[ws.max_row]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
        for row in summary.itertuples(index=False):
            ws.append(list(row))
        for j, col in enumerate(summary.columns, start=1):
            ws.column_dimensions[get_column_letter(j)].width = 24
            if col.endswith("_usd"):
                for i in range(start + 1, start + 1 + len(summary)):
                    ws.cell(row=i, column=j).number_format = "#,##0.00"

    _sheet(wb.create_sheet("IPV_Results"), results,
           money_cols={"desk_mark", "consensus", "ipv_adjustment_usd",
                       "closeout_adjustment_usd"})

    ws3 = wb.create_sheet("Findings")
    _sheet(ws3, findings)
    if len(findings):
        band_col = list(findings.columns).index("severity_band") + 1
        for i in range(2, len(findings) + 2):
            fill = BAND_FILLS.get(ws3.cell(row=i, column=band_col).value)
            if fill:
                for j in range(1, len(findings.columns) + 1):
                    ws3.cell(row=i, column=j).fill = fill

    ws4 = wb.create_sheet("Sign_Off")
    ws4["A1"] = "Valuation sign-off"
    ws4["A1"].font = Font(bold=True, size=12)
    for r, label in ((3, "Prepared by"), (4, "Reviewed by"),
                     (5, "Signed off at"), (6, "Comments")):
        ws4.cell(row=r, column=1, value=label).font = Font(bold=True)
    ws4.column_dimensions["A"].width = 16
    ws4.column_dimensions["B"].width = 48

    wb.save(path)
    return str(path)
