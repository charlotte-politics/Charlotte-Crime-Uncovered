"""Fetch extra neighborhood datasets for the dashboard.

Writes next to this script:
  npa_311.csv            NPA, request type, count since --since
  npa_context.csv        NPA plus Quality of Life variables
  npa_violent_crime.csv  CMPD Violent Crime table (raw), if found
  npa_violent_attr.csv   CMPD Violent Crime Attribute table (raw), if found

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

QOL_NAMES = ["Household Income", "Vacant Land", "Education Level Bachelor Degree",
             "Tree Canopy", "Home Ownership", "Rental Cost", "Housing Code Violations",
             "Student Absenteeism", "311 Requests", "Crime - Violent"]
NUMERIC = ("esriFieldTypeDouble", "esriFieldTypeInteger",
           "esriFieldTypeSmallInteger", "esriFieldTypeSingle")


def get_json(url, **params):
    params["f"] = "json"
    r = requests.get(url, params=params, timeout=180)
    r.raise_for_status()
    payload = r.json()
    if "error" in payload:
        raise RuntimeError(f"ArcGIS error at {url}: {payload['error']}")
    return payload


def query_all(url, **params):
    rows, offset = [], 0
    while True:
        p = dict(where="1=1", outFields="*", returnGeometry="false", resultOffset=offset)
        p.update(params)
        payload = get_json(url + "/query", **p)
        batch = payload.get("features", [])
        rows += [f["attributes"] for f in batch]
        if not batch or not payload.get("exceededTransferLimit"):
            return pd.DataFrame(rows)
        offset += len(batch)
        print(f"  {len(rows)} rows...", end="\r")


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
    layers = {l["name"].lower(): l for l in get_json(QOL)["layers"]}
    merged = None
    for name in QOL_NAMES:
        lyr = layers.get(name.lower())
        if not lyr:
            print(f"  {name}: not in service")
            continue
        try:
            url = f"{QOL}/{lyr['id']}"
            npa, val = pick_qol_fields(get_json(url).get("fields") or [])
            if not npa:
                print(f"  {name}: no usable fields")
                continue
            df = query_all(url, outFields=f"{npa},{val}")
        except Exception as e:
            print(f"  {name}: failed ({e})")
            continue
        df = df.rename(columns={npa: "NPA", val: name}).drop_duplicates("NPA")
        print(f"  {name}: layer {lyr['id']}, value={val}, {len(df)} rows")
        merged = df if merged is None else merged.merge(df, on="NPA", how="outer")
    if merged is None:
        print("  Nothing fetched.")
        return
    merged.sort_values("NPA").to_csv(HERE / "npa_context.csv", index=False)
    print(f"  Wrote npa_context.csv ({len(merged)} neighborhoods, {merged.shape[1]-1} variables)")


def fetch_311(since, top=25):
    print("\n311 service requests...")
    fields = get_json(S311)["fields"]
    names = {f["name"].upper(): f["name"] for f in fields}
    npa = names.get("NEIGHBORHOOD_PROFILE_AREA")
    typ = names.get("REQUEST_TYPE")
    date = names.get("RECEIVED_DATE")
    oid = names.get("OBJECTID", "OBJECTID")
    if not (npa and typ and date):
        print("  Could not pick fields: " + ", ".join(f["name"] for f in fields))
        return
    when = f"{date} >= timestamp '{since} 00:00:00'"
    stats = json.dumps([{"statisticType": "count", "onStatisticField": oid,
                         "outStatisticFieldName": "n"}])

    def grouped(where, group):
        payload = get_json(S311 + "/query", where=where, outFields=group,
                           groupByFieldsForStatistics=group, outStatistics=stats,
                           returnGeometry="false")
        rows = [f["attributes"] for f in payload.get("features", [])]
        if payload.get("exceededTransferLimit"):
            print("    (hit the server row limit)")
        return pd.DataFrame(rows)

    types = grouped(when, typ).dropna(subset=[typ]).sort_values("n", ascending=False)
    top_types = types[typ].head(top).tolist()
    print(f"  {len(types)} request types since {since}; using the top {len(top_types)}")

    parts = []
    for i, t in enumerate(top_types, 1):
        safe = str(t).replace("'", "''")
        df = grouped(f"{when} AND {typ} = '{safe}'", npa)
        df = df.rename(columns={npa: "NPA", "n": "Count"})
        df["Type"] = t
        parts.append(df[["NPA", "Type", "Count"]])
        print(f"  [{i}/{len(top_types)}] {t}: {len(df)} neighborhoods")

    totals = grouped(when, npa).rename(columns={npa: "NPA", "n": "Total"})
    out = pd.concat(parts, ignore_index=True).dropna(subset=["NPA"])
    listed = out.groupby("NPA")["Count"].sum()
    totals["Count"] = totals["Total"] - totals["NPA"].map(listed).fillna(0)
    totals = totals[totals["Count"] > 0].assign(Type="All other types")
    out = pd.concat([out, totals[["NPA", "Type", "Count"]]], ignore_index=True)
    out.to_csv(HERE / "npa_311.csv", index=False)
    print(f"  Wrote npa_311.csv: {int(out['Count'].sum()):,} requests since {since}")


def find_services():
    out = []
    top = get_json(ROOT)
    for folder in [""] + top.get("folders", []):
        base = f"{ROOT}/{folder}" if folder else ROOT
        for s in get_json(base).get("services", []):
            if s["type"] in ("MapServer", "FeatureServer"):
                out.append(f"{ROOT}/{s['name']}/{s['type']}")
    return out


def fetch_violent():
    print("\nCMPD violent crime tables...")
    services = find_services()
    short = lambda s: s.split("/services/")[1]
    print("  crime-related services: " + (", ".join(
        short(s) for s in services if re.search("crime|cmpd|violent|incident", s, re.I)) or "none"))
    for svc in [s for s in services if re.search("violent", s, re.I)]:
        meta = get_json(svc)
        items = (meta.get("layers") or []) + (meta.get("tables") or [])
        print(f"  {short(svc)} items: " + (", ".join(f"{i['id']}:{i['name']}" for i in items) or "none"))
        fname = "npa_violent_attr.csv" if "attr" in svc.lower() else "npa_violent_crime.csv"
        for it in items:
            if "boundary" in it["name"].lower():
                continue
            try:
                df = query_all(f"{svc}/{it['id']}")
            except Exception as e:
                print(f"    {it['name']}: failed ({e})")
                continue
            if df.empty:
                continue
            df.to_csv(HERE / fname, index=False)
            print(f"    {fname}: {it['name']}, {len(df)} rows")
            print("    columns: " + ", ".join(df.columns))
            break
        else:
            print("    only boundary layers here, no data table")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2025-01-01", help="YYYY-MM-DD for 311 requests")
    args = ap.parse_args()
    for step in (fetch_context, lambda: fetch_311(args.since), fetch_violent):
        try:
            step()
        except Exception as e:
            print("  failed:", e)


if __name__ == "__main__":
    main()
