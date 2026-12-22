"""Pull CMPD homicide records.

Writes homicide.csv next to this script. No API key required.
Layer: ODP/CMPD_Homicide, updated nightly, January 2015 to present.

Field names are read from the layer metadata rather than hardcoded, so a
schema change on the city side does not break the pull.
"""

import sys
from pathlib import Path

import pandas as pd
import requests

ENDPOINT = "https://gis.charlottenc.gov/arcgis/rest/services/ODP/CMPD_Homicide/MapServer/0/query"
META = "https://gis.charlottenc.gov/arcgis/rest/services/ODP/CMPD_Homicide/MapServer/0"
PAGE = 2000
OUT = Path(__file__).with_name("homicide.csv")

# Preferred columns, in the order we want them. Anything not present on the
# layer is skipped with a note instead of failing the query.
WANTED = [
    "OBJECTID", "ID", "CRIME_REPORT_ID", "DATE_REPORTED", "DATE_INCIDENT_BEGAN",
    "AGE", "GENDER", "RACE_ETHNICITY", "CLEARANCE_STATUS", "IPV", "WEAPON",
    "LOCATION", "NPA", "LATITUDE_PUBLIC", "LONGITUDE_PUBLIC",
]


def layer_fields():
    r = requests.get(META, params={"f": "json"}, timeout=60)
    r.raise_for_status()
    payload = r.json()
    if "error" in payload:
        sys.exit(f"ArcGIS metadata error: {payload['error']}")
    return [f["name"] for f in payload.get("fields", [])]


def fetch(fields, where="1=1"):
    rows, offset = [], 0
    while True:
        r = requests.get(ENDPOINT, params={
            "where": where,
            "outFields": ",".join(fields),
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
    available = layer_fields()
    if not available:
        sys.exit("Layer metadata returned no fields.")

    print("Fields on the layer:")
    for name in available:
        print("  -", name)

    fields = [f for f in WANTED if f in available]
    missing = [f for f in WANTED if f not in available]
    if missing:
        print("\nNot on this layer, skipped:", ", ".join(missing))
    if not fields:
        sys.exit("None of the expected fields exist. Check the layer.")

    df = fetch(fields)
    if df.empty:
        sys.exit("No rows returned.")

    for col in ("DATE_REPORTED", "DATE_INCIDENT_BEGAN"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], unit="ms", errors="coerce")

    if "DATE_REPORTED" in df.columns:
        df = df.sort_values("DATE_REPORTED")

    df.to_csv(OUT, index=False)
    print(f"\nWrote {len(df)} rows to {OUT.name}")

    if "DATE_REPORTED" in df.columns:
        print("\nHomicides by year:")
        print(df.groupby(df["DATE_REPORTED"].dt.year).size().to_string())
    if "CLEARANCE_STATUS" in df.columns:
        print("\nClearance status:")
        print(df["CLEARANCE_STATUS"].value_counts().to_string())


if __name__ == "__main__":
    main()
