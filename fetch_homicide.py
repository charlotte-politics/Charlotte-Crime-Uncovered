"""Pull CMPD homicide records.

Writes homicide.csv next to this script. No API key required.
Layer: ODP/CMPD_Homicide, updated nightly, January 2015 to present.
"""

import sys
from pathlib import Path

import pandas as pd
import requests

ENDPOINT = "https://gis.charlottenc.gov/arcgis/rest/services/ODP/CMPD_Homicide/MapServer/0/query"
FIELDS = ("OBJECTID,ID,CRIME_REPORT_ID,DATE_REPORTED,DATE_INCIDENT_BEGAN,"
          "AGE,GENDER,RACE_ETHNICITY,CLEARANCE_STATUS,IPV,WEAPON,LOCATION,NPA,"
          "LATITUDE_PUBLIC,LONGITUDE_PUBLIC")
PAGE = 2000
OUT = Path(__file__).with_name("homicide.csv")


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
    df = fetch()
    if df.empty:
        sys.exit("No rows returned. Check the endpoint and field names.")

    for col in ("DATE_REPORTED", "DATE_INCIDENT_BEGAN"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], unit="ms", errors="coerce")

    df = df.sort_values("DATE_REPORTED")
    df.to_csv(OUT, index=False)

    print(f"Wrote {len(df)} rows to {OUT.name}")
    if "DATE_REPORTED" in df.columns:
        by_year = df.groupby(df["DATE_REPORTED"].dt.year).size()
        print("\nHomicides by year:")
        print(by_year.to_string())
    if "CLEARANCE_STATUS" in df.columns:
        print("\nClearance status:")
        print(df["CLEARANCE_STATUS"].value_counts().to_string())


if __name__ == "__main__":
    main()
