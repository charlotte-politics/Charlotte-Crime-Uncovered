"""Pull race/ethnicity by NPA from the Quality of Life service.

Writes npa_race.csv next to this script. race_overlay.py picks it up
because the filename contains "race". No API key required.

Usage:
    python get_race.py
"""

import re
import sys
from pathlib import Path

import pandas as pd
import requests

SERVICE = "https://gis.charlottenc.gov/arcgis/rest/services/QOL/Quality_of_Life_Latest_Profile_Data/MapServer"
OUT = Path(__file__).with_name("npa_race.csv")

GROUPS = [("white", "White"), ("black", "Black"), ("asian", "Asian"),
          ("hispanic", "Hispanic"), ("other", "Other")]


def get_json(url, **params):
    params["f"] = "json"
    r = requests.get(url, params=params, timeout=120)
    r.raise_for_status()
    payload = r.json()
    if "error" in payload:
        sys.exit(f"ArcGIS error: {payload['error']}")
    return payload


def find_layers():
    layers = get_json(SERVICE)["layers"]
    found = {}
    for lyr in layers:
        name = lyr["name"].lower()
        if "race" not in name:
            continue
        for frag, label in GROUPS:
            if frag in name:
                found[label] = lyr["id"]
    missing = [l for _, l in GROUPS if l not in found]
    if missing:
        sys.exit("Race layers not found for: " + ", ".join(missing) +
                 "\nLayers seen: " + ", ".join(l["name"] for l in layers))
    return found


def pick_fields(fields):
    npa = next((f["name"] for f in fields
                if f["name"].lower() in ("npa", "id", "npa_id")), None)
    if npa is None:
        npa = next((f["name"] for f in fields if "npa" in f["name"].lower()), None)
    skip = {"objectid", "shape", "shape_length", "shape_area", "shape.area", "shape.len"}
    nums = [f["name"] for f in fields
            if f["type"] in ("esriFieldTypeDouble", "esriFieldTypeInteger",
                             "esriFieldTypeSmallInteger", "esriFieldTypeSingle")
            and f["name"].lower() not in skip
            and f["name"] != npa
            and not f["name"].lower().startswith("shape")]
    if npa is None or not nums:
        sys.exit("Could not pick fields. Fields: " + ", ".join(f["name"] for f in fields))

    def year_of(name):
        m = re.findall(r"(?:19|20)\d{2}", name)
        return int(m[-1]) if m else 0

    value = max(nums, key=lambda n: (year_of(n), nums.index(n)))
    return npa, value


def fetch_layer(layer_id, label):
    url = f"{SERVICE}/{layer_id}"
    npa, value = pick_fields(get_json(url)["fields"])
    print(f"  {label}: layer {layer_id}, npa={npa}, value={value}")
    rows, offset = [], 0
    while True:
        payload = get_json(url + "/query", where="1=1", outFields=f"{npa},{value}",
                           returnGeometry="false", resultOffset=offset,
                           resultRecordCount=2000)
        batch = payload.get("features", [])
        rows += [f["attributes"] for f in batch]
        if len(batch) < 2000:
            break
        offset += 2000
    df = pd.DataFrame(rows).rename(columns={npa: "NPA", value: label})
    return df.drop_duplicates("NPA")


def main():
    print("Finding race layers...")
    layers = find_layers()
    merged = None
    for label in [l for _, l in GROUPS]:
        df = fetch_layer(layers[label], label)
        merged = df if merged is None else merged.merge(df, on="NPA", how="outer")
    merged = merged.dropna(subset=["NPA"]).sort_values("NPA")
    merged.to_csv(OUT, index=False)
    print(f"\nWrote {len(merged)} neighborhoods to {OUT.name}")
    print(merged.head().to_string(index=False))
    print("\nRow sums (should be near 100 or 1):")
    print(merged[[l for _, l in GROUPS]].sum(axis=1).describe().to_string())


if __name__ == "__main__":
    main()
