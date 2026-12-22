"""Pull CMPD violent crime victim and offender attributes.

Writes demographics.csv next to this script. No API key required.
Layer: ODP/ViolentCrimeAttribute. Covers domestic violence status, age group,
gender and race/ethnicity for the CMPD jurisdiction, NPAs and hotspots.
"""

import sys
from pathlib import Path

import pandas as pd
import requests

ENDPOINT = "https://gis.charlottenc.gov/arcgis/rest/services/ODP/ViolentCrimeAttribute/MapServer/0/query"
PAGE = 2000
OUT = Path(__file__).with_name("demographics.csv")


def describe():
    r = requests.get(ENDPOINT, params={"f": "json"}, timeout=60)
    r.raise_for_status()
    return [f["name"] for f in r.json().get("fields", [])]


def fetch(fields, where="1=1"):
    rows, offset = [], 0
    while True:
        r = requests.get(ENDPOINT, params={
            "where": where,
            "outFields": fields,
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
    names = describe()
    print("Fields on this layer:")
    for n in names:
        print("  -", n)

    # Pull every field rather than guessing which ones exist.
    df = fetch(",".join(names))
    if df.empty:
        sys.exit("No rows returned.")

    df.to_csv(OUT, index=False)
    print(f"\nWrote {len(df)} rows to {OUT.name}")
    print(df.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
