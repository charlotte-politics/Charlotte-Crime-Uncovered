"""Hotspot, clearance and seasonal analysis.

Reads incidents.csv and homicide.csv if present, writes patterns.xlsx with
four sheets: Hotspots, Clearance, Seasonal, Weapons.
"""

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils.dataframe import dataframe_to_rows

HERE = Path(__file__).parent
OUT = HERE / "patterns.xlsx"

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
    inc_path = HERE / "incidents.csv"
    if not inc_path.exists():
        raise SystemExit("incidents.csv not found. Run fetch_incidents.py first.")

    inc = pd.read_csv(inc_path)
    if "DATE_REPORTED" in inc.columns:
        inc["DATE_REPORTED"] = pd.to_datetime(inc["DATE_REPORTED"], errors="coerce")

    wb = Workbook()
    wb.remove(wb.active)

    # Hotspots: incident counts by Neighborhood Profile Area.
    if "NPA" in inc.columns:
        hot = (inc.groupby("NPA").size().reset_index(name="incidents")
               .sort_values("incidents", ascending=False))
        hot["share_pct"] = (hot["incidents"] / hot["incidents"].sum() * 100).round(1)
        add_sheet(wb, "Hotspots", hot)

    # Clearance rates by offense.
    if "CLEARANCE_STATUS" in inc.columns and "HIGHEST_NIBRS_DESCRIPTION" in inc.columns:
        cl = (inc.assign(cleared=inc["CLEARANCE_STATUS"].fillna("").str.contains("Cleared", case=False))
              .groupby("HIGHEST_NIBRS_DESCRIPTION")
              .agg(incidents=("cleared", "size"), cleared=("cleared", "sum"))
              .reset_index())
        cl["clearance_pct"] = (cl["cleared"] / cl["incidents"] * 100).round(1)
        cl = cl.sort_values("incidents", ascending=False).head(25)
        add_sheet(wb, "Clearance", cl)

    # Seasonal: incidents by month of year.
    if "DATE_REPORTED" in inc.columns:
        seas = (inc.groupby(inc["DATE_REPORTED"].dt.month).size()
                .reset_index(name="incidents"))
        seas.columns = ["month", "incidents"]
        add_sheet(wb, "Seasonal", seas)

    # Weapons, from the homicide layer if present.
    h_path = HERE / "homicide.csv"
    if h_path.exists():
        h = pd.read_csv(h_path)
        if "WEAPON" in h.columns:
            w = h["WEAPON"].value_counts().reset_index()
            w.columns = ["weapon", "homicides"]
            add_sheet(wb, "Weapons", w)

    if not wb.sheetnames:
        raise SystemExit("No analyzable columns found in incidents.csv.")

    wb.save(OUT)
    print(f"Wrote {OUT.name} with sheets: {', '.join(wb.sheetnames)}")


if __name__ == "__main__":
    main()
