"""Pull CMPD incident reports for a date window.

Excludes non-criminal 800-series NIBRS codes and unfounded cases by default.
Writes incidents.csv next to this script. No API key required.

Usage:
    python fetch_incidents.py --since 2025-01-01
"""

import argparse
import sys
from pathlib import Path

import pandas as pd
import requests

ENDPOINT = "https://gis.charlottenc.gov/arcgis/rest/services/CMPD/CMPDIncidents/MapServer/0/query"
FIELDS = ("YEAR,DATE_REPORTED,DATE_INCIDENT_BEGAN,CMPD_PATROL_DIVISION,NPA,"
          "LOCATION,LATITUDE_PUBLIC,LONGITUDE_PUBLIC,CLEARANCE_STATUS,"
          "HIGHEST_NIBRS_CODE,HIGHEST_NIBRS_DESCRIPTION")
PAGE = 2000
OUT = Path(__file__).with_name("incidents.csv")


def fetch(where):
    rows, offset = [], 0
    while True:
        r = requests.get(ENDPOINT, params={
            "where": where,
            "outFields": FIELDS,
            "f": "json",
            "resultOffset": offset,
            "resultRecordCount": PAGE,
            "returnGeometry": "false",
        }, timeout=120)
        r.raise_for_status()
        payload = r.json()
        if "error" in payload:
            sys.exit(f"ArcGIS error: {payload['error']}")
        batch = payload.get("features", [])
        rows += [f["attributes"] for f in batch]
        if len(batch) < PAGE:
            return pd.DataFrame(rows)
        offset += PAGE
        print(f"  {len(rows)} rows...", end="\r")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2025-01-01", help="YYYY-MM-DD, inclusive")
    ap.add_argument("--until", default=None, help="YYYY-MM-DD, inclusive (optional)")
    args = ap.parse_args()

    year = args.since[:4]
    where = f"YEAR >= '{year}' AND HIGHEST_NIBRS_CODE NOT LIKE '8%'"
    if args.until:
        where += f" AND YEAR <= '{args.until[:4]}'"

    print(f"Querying incidents since {args.since}...")
    df = fetch(where)
    if df.empty:
        sys.exit("No rows returned. Check the endpoint and field names.")

    print("Raw DATE_REPORTED sample:", df["DATE_REPORTED"].head(3).tolist())
    df["DATE_REPORTED"] = pd.to_datetime(df["DATE_REPORTED"], errors="coerce", unit="ms")
    print("null dates:", int(df["DATE_REPORTED"].isna().sum()), "of", len(df))

    if df["DATE_REPORTED"].isna().all():
        df["DATE_REPORTED"] = pd.to_datetime(df["DATE_REPORTED"], errors="coerce")

    df = df[df["DATE_REPORTED"] >= pd.Timestamp(args.since)]
    if args.until:
        df = df[df["DATE_REPORTED"] <= pd.Timestamp(args.until)]

    if "CLEARANCE_STATUS" in df.columns:
        df = df[df["CLEARANCE_STATUS"].astype(str).str.lower() != "unfounded"]

    df = df.sort_values("DATE_REPORTED")
    df.to_csv(OUT, index=False)

    print(f"\nWrote {len(df)} rows to {OUT.name}")
    print(df["HIGHEST_NIBRS_DESCRIPTION"].value_counts().head(10).to_string())


if __name__ == "__main__":
    main()
