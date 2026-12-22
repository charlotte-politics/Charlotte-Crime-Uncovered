"""Pull monthly FBI UCR Part I violent crime counts for the CMPD jurisdiction.

Writes violent_crime.csv next to this script. No API key required.
"""

import sys
from pathlib import Path

import pandas as pd
import requests

ENDPOINT = "https://gis.charlottenc.gov/arcgis/rest/services/ODP/ViolentCrimeData/MapServer/0/query"
FIELDS = "ROW_TYPE,GEOGRAPHY,GEOGRAPHY_ID,CALENDAR_YEAR,CALENDAR_MONTH,OFFENSE_DESCRIPTION,OFFENSE_COUNT"
PAGE = 2000
OUT = Path(__file__).with_name("violent_crime.csv")


def fetch(where="1=1"):
    rows, offset = [], 0
    while True:
        r = requests.get(ENDPOINT, params={
            "where": where,
            "outFields": FIELDS,
            "f": "json",
            "resultOffset": offset,
            "resultRecordCount": PAGE,
            "returnGeometry": "false",
        }, timeout=60)
        r.raise_for_status()
        payload = r.json()
        if "error" in payload:
            sys.exit(f"ArcGIS error: {payload['error']}")
        batch = payload.get("features", [])
        rows += [f["attributes"] for f in batch]
        if len(batch) < PAGE:
            return pd.DataFrame(rows)
        offset += PAGE


def main():
    probe = fetch("OFFENSE_DESCRIPTION='Violent Crime'")
    if probe.empty:
        sys.exit("No rows returned. Check the endpoint and field names.")

    probe["OFFENSE_COUNT"] = pd.to_numeric(probe["OFFENSE_COUNT"], errors="coerce")

    # Rank every geography by total offense count. The citywide row is the
    # largest by a wide margin; the numbered NPAs are small.
    totals = (probe.groupby("GEOGRAPHY")["OFFENSE_COUNT"].sum()
              .sort_values(ascending=False))

    print("Top geographies by total violent offenses:")
    for geo, total in totals.head(10).items():
        print(f"  {geo!r:35} {total:,.0f}")

    citywide = totals.index[0]
    print(f"\nUsing geography: {citywide!r}")

    df = probe[probe["GEOGRAPHY"] == citywide].copy()
    df = df.sort_values(["CALENDAR_YEAR", "CALENDAR_MONTH"])
    df.to_csv(OUT, index=False)

    print(f"\nWrote {len(df)} rows to {OUT.name}")
    print(df.tail(12).to_string(index=False))


if __name__ == "__main__":
    main()
