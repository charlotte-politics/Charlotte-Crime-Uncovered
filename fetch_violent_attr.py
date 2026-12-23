"""Download the CMPD violent crime attribute table with a live progress display.

    python fetch_violent_attr.py
    python fetch_violent_attr.py --max-rows 100000
"""

import argparse
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import requests

HERE = Path(__file__).parent
ROOT = "https://gis.charlottenc.gov/arcgis/rest/services"
URL = ROOT + "/ODP/ViolentCrimeAttribute/MapServer/0"
OUT = HERE / "npa_violent_attr.csv"
session = requests.Session()


def get(url, retries=4, **params):
    params["f"] = "json"
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, timeout=120)
            r.raise_for_status()
            payload = r.json()
            if "error" in payload:
                raise RuntimeError(payload["error"])
            return payload
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def fmt_time(s):
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--max-rows", type=int, default=None)
    args = ap.parse_args()

    meta = get(URL)
    oid = next((f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID"), "OBJECTID")
    page = min(int(meta.get("maxRecordCount") or 1000), 2000)
    total = get(URL + "/query", where="1=1", returnCountOnly="true")["count"]
    want = min(total, args.max_rows) if args.max_rows else total
    print(f"{meta.get('name')}: {total:,} rows on the server, downloading {want:,} "
          f"({page} per request, {args.workers} at a time)")

    def fetch(offset):
        p = get(URL + "/query", where="1=1", outFields="*", returnGeometry="false",
                orderByFields=oid, resultOffset=offset, resultRecordCount=page)
        return [f["attributes"] for f in p.get("features", [])]

    rows, start = [], time.time()
    ex = ThreadPoolExecutor(max_workers=args.workers)
    try:
        futures = [ex.submit(fetch, o) for o in range(0, want, page)]
        for fut in as_completed(futures):
            rows += fut.result()
            done = len(rows)
            rate = done / max(time.time() - start, 0.1)
            eta = (want - done) / rate if rate else 0
            bar = "#" * int(30 * min(done, want) / want)
            print(f"\r  [{bar:<30}] {done:,}/{want:,} ({100*done/want:.0f}%)  "
                  f"{rate:,.0f} rows/s  ETA {fmt_time(eta)}   ", end="", flush=True)
    except KeyboardInterrupt:
        print("\n  stopped early, saving what was downloaded...")
        ex.shutdown(wait=False, cancel_futures=True)
    else:
        ex.shutdown()

    df = pd.DataFrame(rows)
    if df.empty:
        print("\n  no rows downloaded")
        return
    if oid in df.columns:
        before = len(df)
        df = df.drop_duplicates(oid).sort_values(oid)
        if len(df) < before:
            print(f"\n  note: {before - len(df):,} repeated rows removed "
                  f"({len(df):,} unique of {want:,} expected)")
    df.to_csv(OUT, index=False)
    print(f"\n  wrote {OUT.name}: {len(df):,} rows")
    print("  columns: " + ", ".join(df.columns))


if __name__ == "__main__":
    main()
