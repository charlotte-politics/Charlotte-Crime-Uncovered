"""Compute year-over-year change, per-100,000 rates and offense breakdowns.

Reads violent_crime.csv, incidents.csv, homicide.csv and fbi_compare.csv if
present, and writes analysis_summary.csv plus analysis_detail.csv.

Rate denominator is the CMPD service area (City of Charlotte plus
unincorporated Mecklenburg County), not the city population alone.
"""

from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
SERVICE_AREA_POP = 1_100_000  # CMPD service area, approximate
SUMMARY = HERE / "analysis_summary.csv"
DETAIL = HERE / "analysis_detail.csv"


def load(name):
    p = HERE / name
    return pd.read_csv(p) if p.exists() else None


def rate(count, pop=SERVICE_AREA_POP):
    return round(count / pop * 100_000, 1) if pd.notna(count) else None


def main():
    v = load("violent_crime.csv")
    if v is None:
        raise SystemExit("violent_crime.csv not found. Run fetch_violent.py first.")

    v["OFFENSE_COUNT"] = pd.to_numeric(v["OFFENSE_COUNT"], errors="coerce")
    v["CALENDAR_YEAR"] = v["CALENDAR_YEAR"].astype(str)

    # Annual totals for the combined offense row only. Summing across offense
    # types double-counts because homicide, rape and aggravated assault are
    # victim counts while robbery is an incident count.
    combined = v[v["OFFENSE_DESCRIPTION"].str.contains("Violent", case=False, na=False)]
    annual = combined.groupby("CALENDAR_YEAR")["OFFENSE_COUNT"].sum().reset_index()
    annual.columns = ["year", "violent_count"]
    annual["violent_rate_per_100k"] = annual["violent_count"].apply(rate)
    annual["yoy_pct"] = annual["violent_count"].pct_change().mul(100).round(1)

    # Offense breakdown by year.
    detail = (v.groupby(["CALENDAR_YEAR", "OFFENSE_DESCRIPTION"])["OFFENSE_COUNT"]
              .sum().reset_index()
              .rename(columns={"CALENDAR_YEAR": "year",
                               "OFFENSE_DESCRIPTION": "offense",
                               "OFFENSE_COUNT": "count"}))
    detail["rate_per_100k"] = detail["count"].apply(rate)
    detail.to_csv(DETAIL, index=False)

    # Homicides, if the layer was pulled.
    h = load("homicide.csv")
    if h is not None and "DATE_REPORTED" in h.columns:
        h["DATE_REPORTED"] = pd.to_datetime(h["DATE_REPORTED"], errors="coerce")
        hy = h.groupby(h["DATE_REPORTED"].dt.year).size()
        annual["homicides_layer"] = annual["year"].map(hy).astype("Int64")

    annual.to_csv(SUMMARY, index=False)

    print("Annual violent crime, CMPD jurisdiction:")
    print(annual.to_string(index=False))
    print(f"\nWrote {SUMMARY.name} and {DETAIL.name}")
    print(f"Rate denominator: {SERVICE_AREA_POP:,} (CMPD service area)")


if __name__ == "__main__":
    main()
