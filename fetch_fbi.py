"""Pull agency-level violent crime figures for CMPD from the FBI Crime Data Explorer.

Used for the North Carolina and national comparison. Requires an API key from
https://api.data.gov/signup/ in the environment variable FBI_API_KEY.

Writes fbi_compare.csv next to this script.

Usage:
    set FBI_API_KEY=your_key_here        (Windows)
    export FBI_API_KEY=your_key_here     (macOS / Linux)
    python fetch_fbi.py --from 01-2015 --to 12-2025
"""

import argparse
import os
import sys
from pathlib import Path

import pandas as pd
import requests

ORI = "NC0600100"  # Charlotte-Mecklenburg Police Department
BASE = "https://api.usa.gov/crime/fbi/cde"
OUT = Path(__file__).with_name("fbi_compare.csv")

# Offense slugs accepted by the summarized agency endpoint.
OFFENSES = ["violent-crime", "homicide", "rape", "robbery", "aggravated-assault",
            "property-crime", "burglary", "larceny", "motor-vehicle-theft"]


def get(path, key):
    r = requests.get(f"{BASE}{path}", params={"API_KEY": key}, timeout=60)
    if r.status_code == 403:
        sys.exit("FBI rejected the key. Check FBI_API_KEY, or try DEMO_KEY for a small test.")
    r.raise_for_status()
    return r.json()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="01-2015")
    ap.add_argument("--to", dest="end", default="12-2025")
    args = ap.parse_args()

    key = os.environ.get("FBI_API_KEY")
    if not key:
        sys.exit("Set FBI_API_KEY first. Free key: https://api.data.gov/signup/")

    rows = []
    for offense in OFFENSES:
        path = f"/summarized/agency/{ORI}/{offense}?from={args.start}&to={args.end}"
        try:
            payload = get(path, key)
        except requests.HTTPError as e:
            print(f"  skipped {offense}: {e}")
            continue

        # The endpoint returns {"data": {"<offense>": {"<month-year>": count}}}
        # or a flat month map depending on offense; handle both.
        data = payload.get("data", payload)
        if isinstance(data, dict) and offense.replace("-", "_") in data:
            data = data[offense.replace("-", "_")]
        if isinstance(data, dict) and "data" in data:
            data = data["data"]

        for period, value in (data or {}).items():
            if isinstance(value, dict):
                value = value.get("count", value.get("value"))
            rows.append({"offense": offense, "period": period, "count": value})
        print(f"  {offense}: {len(data or {})} periods")

    if not rows:
        sys.exit("No data returned. Check the ORI and date range.")

    df = pd.DataFrame(rows)
    df["count"] = pd.to_numeric(df["count"], errors="coerce")
    df.to_csv(OUT, index=False)

    print(f"\nWrote {len(df)} rows to {OUT.name}")
    print(df.groupby("offense")["count"].sum().to_string())


if __name__ == "__main__":
    main()
