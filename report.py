"""Write crime_report.xlsx from the analysis outputs.

Reads analysis_summary.csv and analysis_detail.csv, plus incidents.csv if
present, and writes a formatted workbook with three sheets.
"""

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils.dataframe import dataframe_to_rows

HERE = Path(__file__).parent
OUT = HERE / "crime_report.xlsx"

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def add_sheet(wb, name, df):
    ws = wb.create_sheet(name)
    for row in dataframe_to_rows(df, index=False, header=True):
        ws.append(row)
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
    for col in ws.columns:
        width = max(len(str(c.value)) if c.value is not None else 0 for c in col) + 2
        ws.column_dimensions[col[0].column_letter].width = min(width, 42)
    ws.freeze_panes = "A2"
    return ws


def main():
    summary = HERE / "analysis_summary.csv"
    detail = HERE / "analysis_detail.csv"
    if not summary.exists():
        raise SystemExit("analysis_summary.csv not found. Run analyze.py first.")

    wb = Workbook()
    wb.remove(wb.active)

    s = pd.read_csv(summary)
    add_sheet(wb, "Annual", s)

    d = pd.read_csv(detail)
    add_sheet(wb, "By Offense", d)

    inc = HERE / "incidents.csv"
    if inc.exists():
        i = pd.read_csv(inc)
        if "DATE_REPORTED" in i.columns:
            i["DATE_REPORTED"] = pd.to_datetime(i["DATE_REPORTED"], errors="coerce")
            monthly = (i.groupby([i["DATE_REPORTED"].dt.to_period("M"),
                                  "HIGHEST_NIBRS_DESCRIPTION"])
                       .size().reset_index(name="count"))
            monthly.columns = ["month", "offense", "count"]
            monthly["month"] = monthly["month"].astype(str)
            add_sheet(wb, "Incidents Monthly", monthly)

    wb.save(OUT)
    print(f"Wrote {OUT.name} with sheets: {', '.join(wb.sheetnames)}")


if __name__ == "__main__":
    main()
