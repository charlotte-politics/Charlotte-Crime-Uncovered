"""Fetch extra neighborhood datasets for the dashboard.

Writes next to this script:
  npa_311.csv            NPA, request type, count (311 requests since --since)
  npa_context.csv        NPA plus Quality of Life variables (income, poverty, ...)
  npa_violent_crime.csv  CMPD Violent Crime table (raw, aggregate by NPA)
  npa_violent_attr.csv   CMPD Violent Crime Attribute table (raw, aggregate)

No API key required.

Usage:
    python fetch_extras.py --since 2025-01-01
"""

import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd
import requests

HERE = Path(__file__).parent
ROOT = "https://gis.charlottenc.gov/arcgis/rest/services"
QOL = ROOT + "/QOL/Quality_of_Life_Latest_Profile_Data/MapServer"
S311 = ROOT + "/ODP/ServiceRequests311/MapServer/0"

QOL_WANTS = ["income", "poverty", "vacan", "bachelor", "education",
             "canopy", "unemploy", "owner", "rent"]
NUMERIC = ("esriFieldTypeDouble", "esriFieldTypeInteger",
           "esriFieldTypeSmallInteger", "esriFieldTypeSingle")


def get_json(url, **params):
    params["f"] = "json"
    r = requests.get(url, params=params, timeout=180)
    r.raise_for_status()
    payload = r.json()
    if "error" in payload:
        sys.exit(f"ArcGIS error at {url}: {payload['error']}")
    return payload


def query_all(url, **params):
    rows, offset = [], 0
    while True:
        p = dict(where="1=1", outFields="*", returnGeometry="false",
                 resultOffset=offset, resultRecordCount=2000)
        p.update(params)
        batch = get_json(url + "/query", **p).get("features", [])
        rows += [f["attributes"] for f in batch]
        if len(batch) < 2000:
            return pd.DataFrame(rows)
        offset += 2000


def year_of(name):
    m = re.findall(r"(?:19|20)\d{2}", name)
    return int(m[-1]) if m else 0


def pick_qol_fields(fields):
    npa = next((f["name"] for f in fields if f["name"].lower() == "npa"), None)
    nums = [f["name"] for f in fields if f["type"] in NUMERIC
            and f["name"] != npa and f["name"].lower() != "objectid"
            and not f["name"].lower().startswith("shape")]
    if not npa or not nums:
        return None, None
    val = "Val_Norm" if "Val_Norm" in nums else max(nums, key=lambda n: (year_of(n), nums.index(n)))
    return npa, val


def fetch_context():
    print("\nQuality of Life variables...")
    layers = get_json(QOL)["layers"]
    print("  layers available:", "; ".join(l["name"] for l in layers))
    merged = None
    for lyr in layers:
        name = lyr["name"]
        low = name.lower()
        if "race" in low or not any(w in low for w in QOL_WANTS):
            continue
        meta = get_json(f"{QOL}/{lyr['id']}")
        npa, val = pick_qol_fields(meta.get("fields", []))
        if not npa:
            continue
        df = query_all(f"{QOL}/{lyr['id']}", outFields=f"{npa},{val}")
        df = df.rename(columns={npa: "NPA", val: name}).drop_duplicates("NPA")
        print(f"  {name}: layer {lyr['id']}, value={val}, {len(df)} rows")
        merged = df if merged is None else merged.merge(df, on="NPA", how="outer")
    if merged is None:
        print("  No matching layers. Send me the layer list above.")
        return
    merged.sort_values("NPA").to_csv(HERE / "npa_context.csv", index=False)
    print(f"  Wrote npa_context.csv ({len(merged)} neighborhoods, {merged.shape[1]-1} variables)")


def fetch_311(since):
    print("\n311 service requests...")
    meta = get_json(S311)
    fields = meta["fields"]
    names = {f["name"].lower(): f["name"] for f in fields}
    npa = next((names[n] for n in names if n == "npa" or n.endswith("_npa") or "npa" in n), None)
    typ = next((names[n] for n in names if n in ("request_type", "type", "service_type")), None) \
        or next((names[n] for n in names if "type" in n and "code" not in n), None)
    dates = [f["name"] for f in fields if f["type"] == "esriFieldTypeDate"]
    date = next((d for d in dates if re.search("creat|open|request|receiv", d, re.I)), None) \
        or (dates[0] if dates else None)
    print(f"  fields: npa={npa}, type={typ}, date={date}")
    if not (npa and typ and date):
        sys.exit("  Could not pick fields. Fields: " + ", ".join(f["name"] for f in fields))

    stats = json.dumps([{"statisticType": "count", "onStatisticField": npa,
                         "outStatisticFieldName": "n"}])
    df = query_all(S311,
                   where=f"{date} >= timestamp '{since} 00:00:00'",
                   outFields="*", groupByFieldsForStatistics=f"{npa},{typ}",
                   outStatistics=stats, resultOffset=0, resultRecordCount=32000)
    if df.empty:
        sys.exit("  No 311 rows returned.")
    df = df.rename(columns={npa: "NPA", typ: "Type", "n": "Count"})
    df = df[["NPA", "Type", "Count"]].dropna(subset=["NPA"])
    df.to_csv(HERE / "npa_311.csv", index=False)
    print(f"  Wrote npa_311.csv: {len(df)} NPA/type rows, {int(df['Count'].sum()):,} requests since {since}")


def find_services():
    out = []
    top = get_json(ROOT)
    folders = [""] + top.get("folders", [])
    for folder in folders:
        base = f"{ROOT}/{folder}" if folder else ROOT
        for s in get_json(base).get("services", []):
            if s["type"] in ("MapServer", "FeatureServer"):
                out.append(f"{ROOT}/{s['name']}/{s['type']}")
    return out


def fetch_violent():
    print("\nCMPD Violent Crime tables...")
    wanted = {"npa_violent_crime.csv": re.compile(r"violent.?crime(?!.*attr)", re.I),
              "npa_violent_attr.csv": re.compile(r"violent.?crime.?attr", re.I)}
    done = set()
    for svc in find_services():
        if len(done) == 2:
            break
        if not re.search("violent", svc, re.I):
            continue
        meta = get_json(svc)
        for item in meta.get("layers", []) + meta.get("tables", []):
            full = f"{svc}/{item['id']}"
            label = svc.split("/services/")[1] + " / " + item["name"]
            for fname, pat in wanted.items():
                if fname in done:
                    continue
                if pat.search(svc) or pat.search(item["name"]):
                    df = query_all(full)
                    if df.empty:
                        continue
                    df.to_csv(HERE / fname, index=False)
                    done.add(fname)
                    print(f"  {fname}: {label}, {len(df)} rows")
                    print("    columns: " + ", ".join(df.columns))
    for fname in wanted:
        if fname not in done:
            print(f"  {fname}: not found")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2025-01-01", help="YYYY-MM-DD for 311 requests")
    args = ap.parse_args()
    for step in (lambda: fetch_context(), lambda: fetch_311(args.since), fetch_violent):
        try:
            step()
        except SystemExit as e:
            print(e)
        except Exception as e:
            print("  failed:", e)


if __name__ == "__main__":
    main()
