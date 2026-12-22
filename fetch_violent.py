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
    # First pass: discover the exact geography label for the citywide row
    # rather than trusting a hardcoded string.
    probe = fetch("OFFENSE_DESCRIPTION='Violent Crime'")
    if probe.empty:
        sys.exit("No rows returned. Check the endpoint and field names.")

    geos = sorted(probe["GEOGRAPHY"].dropna().unique())
    print("Geography values found:")
    for g in geos:
        print("  -", g)

    citywide = next((g for g in geos if "jurisdiction" in g.lower()), None)
    if citywide is None:
        sys.exit("Could not identify the citywide geography row. Edit the filter by hand.")

    df = probe[probe["GEOGRAPHY"] == citywide].copy()
    df["OFFENSE_COUNT"] = pd.to_numeric(df["OFFENSE_COUNT"], errors="coerce")
    df = df.sort_values(["CALENDAR_YEAR", "CALENDAR_MONTH"])
    df.to_csv(OUT, index=False)

    print(f"\nWrote {len(df)} rows to {OUT.name}")
    print(f"Geography used: {citywide}")
    print(df.tail(12).to_string(index=False))


if __name__ == "__main__":
    main()
