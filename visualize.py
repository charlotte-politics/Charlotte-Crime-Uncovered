"""Build dashboard.html: an interactive crime dashboard for Charlotte.

Reads incidents_tagged.csv (from tags.py) and homicide.csv (from fetch_homicide.py).
Filters and charts run in the browser, so the page needs no server.

Run after tags.py and fetch_homicide.py.

Speed notes
-----------
Two things made the old build slow, and both are fixed here.

1. The map. Plotly was handed every incident as a marker on every filter change.
   145,931 markers means 145,931 objects rebuilt in JS each time. The map now
   draws a deterministic evenly-spaced sample capped at MAP_MAX points, and only
   redraws when the filter actually changes. Every count, KPI and chart still
   uses all rows.

2. The page weight. The browser had to parse ~12 MB of JSON before the first
   chart appeared. The incident array is now written as one JSON array per
   column, which parses faster than an array of 145,931 small arrays, and the
   map sample is embedded separately so the map never touches the full rows.

Columns are positional, so the order in COLS must match the JS reader below.
"""

import json
import sys
import time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
OUT = HERE / "dashboard.html"

# Ceiling on dots the map will ever draw, whatever the filter.
MAP_MAX = 40000

GUN_WORDS = ["HANDGUN", "FIREARM", "RIFLE", "SHOTGUN", "GUN", "PISTOL", "REVOLVER"]
KNIFE_WORDS = ["KNIFE", "CUTTING"]

# Positional columns for the incident array. Keep in sync with JS COLS.
COLS = [
    "date", "loc", "div", "clear", "lat", "lon", "off", "npa",
    "cat_Violent", "cat_Property", "cat_Vehicle", "cat_Drugs", "cat_Weapons",
    "cat_Disorder", "cat_Sex Offenses", "cat_Family / Domestic",
    "place_Retail", "place_Residence", "place_Street", "place_School", "place_Transit",
]
CAT_COLS = COLS[8:16]
PLACE_COLS = COLS[16:21]


class Progress:
    """A single self-overwriting status line, plus a spinner for long waits."""

    SPIN = "|/-\\"

    def __init__(self, enabled=True):
        self.enabled = enabled and sys.stdout.isatty()
        self.start = time.time()
        self._i = 0

    def step(self, label, detail=""):
        if not self.enabled:
            print(f"[{time.time()-self.start:5.1f}s] {label} {detail}".rstrip())
            return
        self._i += 1
        spin = self.SPIN[self._i % 4]
        line = f"  {spin} {label:<34} {detail}"
        sys.stdout.write("\r" + line[:110].ljust(110))
        sys.stdout.flush()

    def done(self, label, detail=""):
        elapsed = time.time() - self.start
        if not self.enabled:
            print(f"[{elapsed:5.1f}s] {label} {detail}".rstrip())
            return
        sys.stdout.write("\r" + f"  ok {label:<34} {detail}".ljust(110) + f"  {elapsed:5.1f}s\n")
        sys.stdout.flush()

    def bar(self, label, done, total, width=28):
        """Draw a progress bar for a known-length loop."""
        frac = done / total if total else 1
        filled = int(width * frac)
        bar = "#" * filled + "-" * (width - filled)
        pct = int(frac * 100)
        if self.enabled:
            sys.stdout.write("\r" + f"  {label:<20} [{bar}] {pct:3d}%  {done:,}/{total:,}"[:110].ljust(110))
            sys.stdout.flush()
        else:
            print(f"  {label}: {pct}% ({done:,}/{total:,})")

    def bar_done(self):
        if self.enabled:
            sys.stdout.write("\n")
            sys.stdout.flush()


def weapon_group(value):
    v = str(value).upper()
    if any(w in v for w in GUN_WORDS):
        return "Gun"
    if any(w in v for w in KNIFE_WORDS):
        return "Knife"
    if not v or v == "NAN":
        return "Unknown"
    return "Other"


def load_incidents():
    path = HERE / "incidents_tagged.csv"
    if not path.exists():
        path = HERE / "incidents.csv"
    if not path.exists():
        return None
    # Only the columns the page uses. Reading the whole tagged file with its long
    # NIBRS strings costs time and memory for nothing.
    wanted = set(COLS) | {"DATE_REPORTED", "HIGHEST_NIBRS_DESCRIPTION",
                          "LOCATION", "CMPD_PATROL_DIVISION", "CLEARANCE_STATUS",
                          "LATITUDE_PUBLIC", "LONGITUDE_PUBLIC", "NPA"}
    head = pd.read_csv(path, nrows=0)
    usecols = [c for c in head.columns if c in wanted]
    df = pd.read_csv(path, usecols=usecols, low_memory=False)
    df["DATE_REPORTED"] = pd.to_datetime(df["DATE_REPORTED"], errors="coerce")
    df = df.dropna(subset=["DATE_REPORTED"])
    for col in ("LATITUDE_PUBLIC", "LONGITUDE_PUBLIC"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_homicides():
    path = HERE / "homicide.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path, low_memory=False)
    if "DATE_REPORTED" in df.columns:
        df["DATE_REPORTED"] = pd.to_datetime(df["DATE_REPORTED"], errors="coerce")
    if "WEAPON" in df.columns:
        df["weapon_group"] = df["WEAPON"].map(weapon_group)
    return df


def build_payload(inc, prog=None):
    """Return (columns, offenses) where columns is a dict of parallel arrays.

    Built with vectorised pandas operations, not a per-row loop. Reading a column
    with .iat[i] inside a Python loop over 145k rows took 667 seconds; the same
    work done as column operations takes about a second.
    """
    d = inc.copy()
    n = len(d)

    desc = d.get("HIGHEST_NIBRS_DESCRIPTION", pd.Series([""] * n)).astype(str).str.strip()
    offenses = sorted(set(desc))
    off_index = {name: i for i, name in enumerate(offenses)}

    def text(name, width):
        if name in d.columns:
            return d[name].fillna("").astype(str).str.slice(0, width)
        return pd.Series([""] * n)

    def flag(name):
        if name in d.columns:
            return d[name].fillna(False).astype(bool).astype(int)
        return pd.Series([0] * n)

    def coord(name):
        if name in d.columns:
            return d[name].fillna(0).round(4)
        return pd.Series([0.0] * n)

    frame = pd.DataFrame({
        "date": d["DATE_REPORTED"].dt.strftime("%Y-%m-%d"),
        "loc": text("LOCATION", 60),
        "div": text("CMPD_PATROL_DIVISION", 30),
        "clear": text("CLEARANCE_STATUS", 30),
        "lat": coord("LATITUDE_PUBLIC"),
        "lon": coord("LONGITUDE_PUBLIC"),
        "off": desc.map(off_index).fillna(-1).astype(int),
        "npa": text("NPA", 12),
    })

    for name in CAT_COLS + PLACE_COLS:
        frame[name] = flag(name)

    if prog:
        prog.bar("Building rows", n, n)
        prog.bar_done()

    # One list per column. tolist() gives plain Python values json can encode.
    cols = {name: frame[name].tolist() for name in COLS}
    return cols, offenses


def build_homicide_rows(hom):
    if hom is None:
        return []
    cols = ["DATE_REPORTED", "WEAPON", "weapon_group", "IPV", "CLEARANCE_STATUS",
            "CORRIDOR", "CMPD_PATROL_DIVISION"]
    keep = [c for c in cols if c in hom.columns]
    d = hom[keep].copy()
    if "DATE_REPORTED" in d.columns:
        d["DATE_REPORTED"] = d["DATE_REPORTED"].dt.strftime("%Y-%m-%d")
    d = d.fillna("")
    return d.to_dict(orient="records")


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Charlotte Crime Uncovered</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
  :root { --ink:#1b1f24; --muted:#5b6570; --line:#e3e7ec; --accent:#1F3864; }
  * { box-sizing: border-box; }
  body { margin:0; font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
         color:var(--ink); background:#f6f8fa; }
  header { background:var(--accent); color:#fff; padding:20px 28px; }
  header h1 { margin:0; font-size:22px; font-weight:600; letter-spacing:-.2px; }
  header p { margin:6px 0 0; font-size:13px; opacity:.85; }
  .wrap { max-width:1400px; margin:0 auto; padding:20px 28px 60px; }
  .filters { display:flex; flex-wrap:wrap; gap:14px; background:#fff; border:1px solid var(--line);
             border-radius:10px; padding:16px 18px; margin-bottom:18px; align-items:flex-end; }
  .filters label { display:flex; flex-direction:column; font-size:12px; color:var(--muted);
                   gap:5px; text-transform:uppercase; letter-spacing:.4px; }
  select, input[type=date] { font-size:14px; padding:7px 9px; border:1px solid var(--line);
                             border-radius:6px; background:#fff; color:var(--ink); min-width:150px; }
  button { font-size:14px; padding:8px 14px; border:0; border-radius:6px; background:var(--accent);
           color:#fff; cursor:pointer; }
  button.ghost { background:#fff; color:var(--accent); border:1px solid var(--line); }
  .kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:14px; margin-bottom:18px; }
  .kpi { background:#fff; border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
  .kpi .n { font-size:26px; font-weight:600; letter-spacing:-.5px; }
  .kpi .l { font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:.4px; margin-top:3px; }
  .card { background:#fff; border:1px solid var(--line); border-radius:10px; padding:6px 6px 2px; margin-bottom:18px; }
  .card h2 { font-size:15px; margin:12px 14px 2px; font-weight:600; }
  .card .note { font-size:12px; color:var(--muted); margin:0 14px 6px; }
  .grid2 { display:grid; grid-template-columns:1fr 1fr; gap:18px; }
  @media (max-width:900px) { .grid2 { grid-template-columns:1fr; } }
  .chart { width:100%; height:340px; }
  .chart.tall { height:420px; }
  .chart.map { height:520px; }
  .crumb { font-size:13px; color:var(--accent); background:#eef2f8; border:1px solid #d5deeb;
           border-radius:8px; padding:10px 14px; margin-bottom:18px; display:none; }
  .crumb b { font-weight:600; }
  .crumb span { cursor:pointer; text-decoration:underline; margin-left:8px; }
  footer { font-size:12px; color:var(--muted); padding:0 28px 40px; max-width:1400px; margin:0 auto; }
  #err { display:none; background:#FDEDEC; border:1px solid #F5B7B1; color:#922B21;
         padding:12px 16px; border-radius:8px; margin-bottom:18px; font-size:13px; white-space:pre-wrap; }
</style>
</head>
<body>
<header>
  <h1>Charlotte Crime Uncovered</h1>
  <p>Incidents reported to CMPD, with homicide weapon and intimate-partner detail from the homicide layer.</p>
</header>

<div class="wrap">
  <div id="err"></div>

  <div class="filters">
    <label>Category
      <select id="fCat"><option value="">All categories</option></select>
    </label>
    <label>Offense
      <select id="fOff"><option value="">All offenses</option></select>
    </label>
    <label>Place type
      <select id="fPlace"><option value="">All places</option></select>
    </label>
    <label>Patrol division
      <select id="fDiv"><option value="">All divisions</option></select>
    </label>
    <label>Neighborhood (NPA)
      <select id="fNpa"><option value="">All NPAs</option></select>
    </label>
    <label>From
      <input type="date" id="fFrom">
    </label>
    <label>To
      <input type="date" id="fTo">
    </label>
    <button id="reset" class="ghost">Reset</button>
  </div>

  <div class="crumb" id="crumb"></div>

  <div class="kpis">
    <div class="kpi"><div class="n" id="kCount">–</div><div class="l">Incidents in view</div></div>
    <div class="kpi"><div class="n" id="kTopCat">–</div><div class="l">Top category</div></div>
    <div class="kpi"><div class="n" id="kTopStreet">–</div><div class="l">Top street</div></div>
    <div class="kpi"><div class="n" id="kOpen">–</div><div class="l">Share still open</div></div>
  </div>

  <div class="card">
    <h2>Incident map</h2>
    <p class="note" id="mapNote">Points are incident locations. Zoom in to see street-level clusters.</p>
    <div id="map" class="chart map"></div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Incidents by month</h2>
      <p class="note">Counts in the current filter.</p>
      <div id="cMonth" class="chart"></div>
    </div>
    <div class="card">
      <h2>Incidents by day of week</h2>
      <p class="note">Day the report was taken. The source gives a date only, not a time.</p>
      <div id="cHour" class="chart"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Top streets</h2>
      <p class="note">Click a street to filter the page to it.</p>
      <div id="cStreet" class="chart tall"></div>
    </div>
    <div class="card">
      <h2 id="cCatTitle">Top categories</h2>
      <p class="note" id="cCatNote">Click a category to drill into its offenses.</p>
      <div id="cCat" class="chart tall"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2 id="cOffTitle">Top offenses</h2>
      <p class="note">The finest offense field on the incidents layer. Click a bar to filter.</p>
      <div id="cOff" class="chart tall"></div>
    </div>
    <div class="card">
      <h2>Incidents by patrol division</h2>
      <p class="note" id="cDivNote">Click a division to filter the page to it.</p>
      <div id="cDiv" class="chart tall"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Homicides by weapon</h2>
      <p class="note">From the homicide layer. Gun includes handgun, firearm, rifle and shotgun.</p>
      <div id="cWeapon" class="chart"></div>
    </div>
    <div class="card">
      <h2>Homicides by clearance</h2>
      <p class="note">Cleared by arrest versus still open.</p>
      <div id="cClear" class="chart"></div>
    </div>
  </div>

  <div class="card">
    <h2>Homicides by year</h2>
    <p class="note">Counts from the homicide layer. Intimate-partner cases shown separately.</p>
    <div id="cHomYear" class="chart"></div>
  </div>
</div>

<footer>
  Sources: CMPD incidents and homicide layers via the City of Charlotte ArcGIS service.
  Categories are derived from the NIBRS description, so an incident may count in more than one.
  The incidents layer carries no weapon or domestic field; weapon and intimate-partner detail comes
  from the homicide layer only.
</footer>

<script>
const COL = __COL__;
const OFFENSES = __OFF__;
const HOM = __HOM__;
const MAP_MAX = __MAPMAX__;

// Positional columns, matching COLS in visualize.py. The page builds the
// array itself so the column order is stated in exactly one place here.
const COLS = [
  "date", "loc", "div", "clear", "lat", "lon", "off", "npa",
  "cat_Violent", "cat_Property", "cat_Vehicle", "cat_Drugs", "cat_Weapons",
  "cat_Disorder", "cat_Sex Offenses", "cat_Family / Domestic",
  "place_Retail", "place_Residence", "place_Street", "place_School", "place_Transit",
];
const C_DATE=0, C_LOC=1, C_DIV=2, C_CLEAR=3, C_LAT=4, C_LON=5, C_OFF=6, C_NPA=7;
const CAT_START = 8;   // 8 categories, 8..15
const PLACE_START = 16; // 5 place flags, 16..20
const CATS = ["Violent","Property","Vehicle","Drugs","Weapons","Disorder","Sex Offenses","Family / Domestic"];
const PLACES = ["Retail","Residence","Street","School","Transit"];

const $ = id => document.getElementById(id);

let mapKey = null;
let selectedCat = null;
let selectedStreet = null;

function showError(msg) {
  const el = $("err");
  el.style.display = "block";
  el.textContent = "Dashboard error: " + msg;
}

function uniq(arr) {
  return [...new Set(arr)].filter(v => v !== "" && v !== null && v !== undefined).sort();
}

function fillSelect(el, values, label) {
  values.forEach(v => {
    const o = document.createElement("option");
    o.value = v; o.textContent = label ? label(v) : v;
    el.appendChild(o);
  });
}

function streetName(loc) {
  return String(loc || "").toUpperCase().replace(/^\\d+\\s+/, "").trim();
}

function init() {
  fillSelect($("fCat"), CATS.filter((c, i) => COL[COLS[CAT_START + i]].some(v => v)), c => c);
  fillSelect($("fOff"), OFFENSES.filter(o => o !== ""));
  fillSelect($("fPlace"), PLACES.filter((p, i) => COL[COLS[PLACE_START + i]].some(v => v)), p => p);
  fillSelect($("fDiv"), uniq(COL.div));
  fillSelect($("fNpa"), uniq(COL.npa));

  const dates = COL.date.filter(Boolean).sort();
  if (dates.length) {
    $("fFrom").value = dates[0];
    $("fTo").value = dates[dates.length - 1];
  }

  ["fCat","fOff","fPlace","fDiv","fNpa","fFrom","fTo"].forEach(id => $(id).addEventListener("change", () => {
    if (id === "fCat") selectedCat = $("fCat").value || null;
    draw();
  }));

  $("reset").addEventListener("click", () => {
    $("fCat").value = ""; $("fOff").value = ""; $("fPlace").value = "";
    $("fDiv").value = ""; $("fNpa").value = "";
    selectedCat = null; selectedStreet = null;
    if (dates.length) { $("fFrom").value = dates[0]; $("fTo").value = dates[dates.length-1]; }
    draw();
  });

  $("cCat").addEventListener("plotly_click", ev => {
    const label = ev.points[0].y;
    if (CATS.includes(label)) {
      selectedCat = (selectedCat === label) ? null : label;
      $("fCat").value = selectedCat || "";
      draw();
    }
  });

  $("cStreet").addEventListener("plotly_click", ev => {
    const label = ev.points[0].y;
    selectedStreet = (selectedStreet === label) ? null : label;
    draw();
  });

  $("cOff").addEventListener("plotly_click", ev => {
    const label = ev.points[0].y;
    $("fOff").value = ($("fOff").value === label) ? "" : label;
    draw();
  });

  $("cDiv").addEventListener("plotly_click", ev => {
    const label = ev.points[0].y;
    $("fDiv").value = ($("fDiv").value === label) ? "" : label;
    draw();
  });

  draw();
}

const N = COL.date.length;

// A row as an array, in COLS order. Only the charts use this; the filter loop
// reads COL directly so it stays fast.
function rowAt(i) {
  const r = new Array(COLS.length);
  for (let c = 0; c < COLS.length; c++) r[c] = COL[COLS[c]][i];
  return r;
}

function filteredIdx() {
  const cat = $("fCat").value, off = $("fOff").value, place = $("fPlace").value;
  const div = $("fDiv").value, npa = $("fNpa").value;
  const from = $("fFrom").value, to = $("fTo").value;
  const catIdx = cat ? CATS.indexOf(cat) : -1;
  const placeIdx = place ? PLACES.indexOf(place) : -1;
  const offIdx = off ? OFFENSES.indexOf(off) : -1;

  const D = COL.date, LOC = COL.loc, DIV = COL.div, NPA = COL.npa, OFF = COL.off;
  const CAT = catIdx >= 0 ? COL[COLS[CAT_START + catIdx]] : null;
  const PLC = placeIdx >= 0 ? COL[COLS[PLACE_START + placeIdx]] : null;
  const street = selectedStreet;
  const out = [];

  for (let i = 0; i < N; i++) {
    if (CAT && !CAT[i]) continue;
    if (offIdx >= 0 && OFF[i] !== offIdx) continue;
    if (PLC && !PLC[i]) continue;
    if (div && DIV[i] !== div) continue;
    if (npa && NPA[i] !== npa) continue;
    if (street && streetName(LOC[i]) !== street) continue;
    if (from && D[i] < from) continue;
    if (to && D[i] > to) continue;
    out.push(i);
  }
  return out;
}

// Deterministic even sample: the same filter always draws the same dots.
function sampleIdx(idx, max) {
  if (idx.length <= max) return idx;
  const stride = idx.length / max;
  const out = new Array(max);
  for (let k = 0; k < max; k++) out[k] = idx[Math.floor(k * stride)];
  return out;
}

function countBy(rows, keyFn) {
  const m = new Map();
  rows.forEach(r => { const k = keyFn(r); if (k !== "" && k !== null && k !== undefined) m.set(k, (m.get(k)||0)+1); });
  return m;
}

function renderCrumb() {
  const parts = [];
  if (selectedCat) parts.push("Category: <b>" + selectedCat + "</b>");
  if (selectedStreet) parts.push("Street: <b>" + selectedStreet + "</b>");
  if ($("fOff").value) parts.push("Offense: <b>" + $("fOff").value + "</b>");
  if ($("fDiv").value) parts.push("Division: <b>" + $("fDiv").value + "</b>");
  if ($("fNpa").value) parts.push("NPA: <b>" + $("fNpa").value + "</b>");
  const el = $("crumb");
  if (!parts.length) { el.style.display = "none"; return; }
  el.style.display = "block";
  el.innerHTML = "Viewing — " + parts.join(" · ") + '<span id="crumbClear">clear drill-down</span>';
  $("crumbClear").onclick = () => {
    selectedCat = null; selectedStreet = null;
    $("fCat").value = ""; $("fOff").value = ""; $("fDiv").value = ""; $("fNpa").value = "";
    draw();
  };
}

function draw() {
  try {
    const idx = filteredIdx();
    const rows = idx.map(rowAt);
    renderCrumb();

    $("kCount").textContent = rows.length.toLocaleString();

    const catCounts = CATS.map((c, i) => [c, rows.filter(r => r[CAT_START + i]).length])
                          .filter(x => x[1] > 0).sort((a,b) => b[1]-a[1]);
    $("kTopCat").textContent = catCounts.length ? catCounts[0][0] : "–";

    const streets = [...countBy(rows, r => streetName(r[C_LOC])).entries()]
                    .sort((a,b) => b[1]-a[1]);
    $("kTopStreet").textContent = streets.length ? streets[0][0] : "–";

    const open = rows.filter(r => String(r[C_CLEAR]).toLowerCase().includes("open")).length;
    $("kOpen").textContent = rows.length ? Math.round(100*open/rows.length) + "%" : "–";

    const months = [...countBy(rows, r => String(r[C_DATE]).slice(0,7)).entries()].sort();
    Plotly.react("cMonth", [{
      x: months.map(m => m[0]), y: months.map(m => m[1]),
      type: "scatter", mode: "lines+markers", line: {color:"#1F3864"}, fill: "tozeroy",
      fillcolor: "rgba(31,56,100,.12)", name: "Incidents"
    }], {margin:{t:10,r:20,b:60,l:60}, xaxis:{type:"category"}}, {responsive:true});

    const DAYS = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];
    const dayCounts = Array(7).fill(0);
    rows.forEach(r => {
      const d = new Date(String(r[C_DATE]) + "T12:00:00");
      if (!isNaN(d)) dayCounts[d.getDay()]++;
    });
    Plotly.react("cHour", [{
      x: DAYS, y: dayCounts,
      type: "bar", marker: {color:"#D35400"}, name: "Incidents"
    }], {margin:{t:10,r:20,b:50,l:60}, xaxis:{title:"Day"}, yaxis:{title:"Incidents"}}, {responsive:true});

    const topStreets = streets.slice(0, 15).reverse();
    Plotly.react("cStreet", [{
      x: topStreets.map(s => s[1]), y: topStreets.map(s => s[0]),
      type: "bar", orientation: "h",
      marker: {color: topStreets.map(s => s[0] === selectedStreet ? "#C0392B" : "#8E44AD")},
      name: "Incidents"
    }], {margin:{t:10,r:20,b:50,l:180}, xaxis:{title:"Incidents"}}, {responsive:true});

    if (selectedCat) {
      const ci = CATS.indexOf(selectedCat);
      const sub = [...countBy(rows.filter(r => r[CAT_START + ci]),
                              r => OFFENSES[r[C_OFF]] || "Unspecified").entries()]
                  .sort((a,b) => b[1]-a[1]).slice(0, 15).reverse();
      $("cCatTitle").textContent = selectedCat + " — offenses inside";
      $("cCatNote").textContent = "Click the same category bar again to go back.";
      Plotly.react("cCat", [{
        x: sub.map(s => s[1]), y: sub.map(s => s[0]),
        type: "bar", orientation: "h", marker: {color:"#2E7D32"}, name: "Incidents"
      }], {margin:{t:10,r:20,b:50,l:150}, xaxis:{title:"Incidents"}}, {responsive:true});
    } else {
      const cats = catCounts.slice().reverse();
      $("cCatTitle").textContent = "Top categories";
      $("cCatNote").textContent = "Click a category to drill into its offenses.";
      Plotly.react("cCat", [{
        x: cats.map(c => c[1]), y: cats.map(c => c[0]),
        type: "bar", orientation: "h", marker: {color:"#2E7D32"}, name: "Incidents"
      }], {margin:{t:10,r:20,b:50,l:150}, xaxis:{title:"Incidents"}}, {responsive:true});
    }

    const offs = [...countBy(rows, r => OFFENSES[r[C_OFF]] || "").entries()]
                 .sort((a,b) => b[1]-a[1]).slice(0, 15).reverse();
    $("cOffTitle").textContent = "Top offenses" + ($("fOff").value ? " — " + $("fOff").value : "");
    Plotly.react("cOff", [{
      x: offs.map(o => o[1]), y: offs.map(o => o[0]),
      type: "bar", orientation: "h", marker: {color:"#D35400"}, name: "Incidents"
    }], {margin:{t:10,r:20,b:50,l:220}, xaxis:{title:"Incidents"}}, {responsive:true});

    const divs = [...countBy(rows, r => r[C_DIV]).entries()]
                 .sort((a,b) => b[1]-a[1]).reverse();
    const divShown = divs.slice(0, 15);
    $("cDivNote").textContent = divs.length > 15
      ? `Top 15 of ${divs.length} divisions. Click a division to filter the page to it.`
      : "Click a division to filter the page to it.";
    Plotly.react("cDiv", [{
      x: divShown.map(d => d[1]), y: divShown.map(d => d[0]),
      type: "bar", orientation: "h", marker: {color:"#1F3864"}, name: "Incidents"
    }], {margin:{t:10,r:20,b:50,l:120}, xaxis:{title:"Incidents"}}, {responsive:true});

    drawMap(idx);

    drawHomicides();
  } catch (e) {
    showError(e.message + "\\n" + (e.stack || ""));
    console.error(e);
  }
}


function drawMap(idx) {
  // Only redraw when the filter changed. Plotly rebuilding tens of thousands of
  // markers is the single most expensive thing on this page.
  const key = idx.length + ":" + (idx.length ? idx[0] + ":" + idx[idx.length - 1] : "");
  if (key === mapKey) return;
  mapKey = key;

  const latAll = COL.lat, lonAll = COL.lon, locAll = COL.loc;
  const withPt = idx.filter(i => latAll[i] && lonAll[i]);
  const pts = sampleIdx(withPt, MAP_MAX);

  $("mapNote").textContent = pts.length < withPt.length
    ? `Showing ${pts.length.toLocaleString()} of ${withPt.length.toLocaleString()} mapped incidents in view (evenly sampled). Counts and charts use every incident.`
    : `Showing ${pts.length.toLocaleString()} mapped incidents. Zoom in to see street-level clusters.`;

  Plotly.react("map", [{
    lat: pts.map(i => latAll[i]), lon: pts.map(i => lonAll[i]),
    type: "scattermap", mode: "markers",
    marker: {size: 4, opacity: 0.45, color: "#C0392B"},
    text: pts.map(i => locAll[i]),
    hoverinfo: "text", name: "Incidents"
  }], {
    margin: {l:0,r:0,t:0,b:0},
    map: {style: "carto-positron", center: {lat: 35.2271, lon: -80.8431}, zoom: 10}
  }, {responsive:true});
}

function drawHomicides() {
  if (!HOM.length) return;

  const wg = countBy(HOM, r => r.weapon_group);
  const wgArr = [...wg.entries()].sort((a,b) => b[1]-a[1]);
  Plotly.react("cWeapon", [{
    x: wgArr.map(x => x[0]), y: wgArr.map(x => x[1]),
    type: "bar", marker: {color:"#C0392B"}, name: "Homicides"
  }], {margin:{t:10,r:20,b:50,l:60}, yaxis:{title:"Homicides"}}, {responsive:true});

  const cl = countBy(HOM, r => r.CLEARANCE_STATUS);
  const clArr = [...cl.entries()].sort((a,b) => b[1]-a[1]);
  Plotly.react("cClear", [{
    x: clArr.map(x => x[0]), y: clArr.map(x => x[1]),
    type: "bar", marker: {color:"#1F3864"}, name: "Homicides"
  }], {margin:{t:10,r:20,b:90,l:60}, yaxis:{title:"Homicides"}}, {responsive:true});

  const years = [...new Set(HOM.map(r => String(r.DATE_REPORTED).slice(0,4)).filter(Boolean))].sort();
  const total = years.map(y => HOM.filter(r => String(r.DATE_REPORTED).slice(0,4) === y).length);
  const ipv = years.map(y => HOM.filter(r => String(r.DATE_REPORTED).slice(0,4) === y &&
                                            String(r.IPV).toUpperCase() === "YES").length);
  Plotly.react("cHomYear", [
    {x: years, y: total, type: "bar", name: "All homicides", marker: {color:"#1F3864"}},
    {x: years, y: ipv, type: "bar", name: "Intimate-partner", marker: {color:"#C0392B"}}
  ], {barmode: "group", margin:{t:10,r:20,b:50,l:60}, yaxis:{title:"Homicides"}}, {responsive:true});
}

try {
  init();
} catch (e) {
  showError(e.message + "\\n" + (e.stack || ""));
  console.error(e);
}
</script>
</body>
</html>
"""




def main():
    prog = Progress()
    print("Charlotte Crime Uncovered - building dashboard\n")

    prog.step("Reading incidents")
    inc = load_incidents()
    if inc is None:
        raise SystemExit("incidents_tagged.csv not found. Run fetch_incidents.py then tags.py.")
    prog.done("Reading incidents", f"{len(inc):,} rows")

    prog.step("Reading homicides")
    hom = load_homicides()
    prog.done("Reading homicides", f"{len(hom) if hom is not None else 0:,} rows")

    prog.step("Building rows")
    cols, offenses = build_payload(inc, prog)
    prog.done("Building rows", f"{len(cols['date']):,} rows, {len(offenses):,} offense types")

    prog.step("Encoding incidents")
    col_json = json.dumps(cols, separators=(",", ":"))
    prog.done("Encoding incidents", f"{len(col_json)/1e6:.1f} MB")

    prog.step("Encoding homicides")
    hom_json = json.dumps(build_homicide_rows(hom), default=str)
    prog.done("Encoding homicides", f"{len(hom_json)/1e6:.2f} MB")

    prog.step("Assembling page")
    html = TEMPLATE.replace("__COL__", col_json)
    html = html.replace("__OFF__", json.dumps(offenses))
    html = html.replace("__HOM__", hom_json)
    html = html.replace("__MAPMAX__", str(MAP_MAX))
    prog.done("Assembling page", f"{len(html)/1e6:.1f} MB")

    prog.step("Writing dashboard.html")
    OUT.write_text(html, encoding="utf-8")
    prog.done("Writing dashboard.html", f"{OUT.stat().st_size/1e6:.1f} MB")

    print(f"\nDone in {time.time()-prog.start:.1f}s. Open it with:  start dashboard.html")


if __name__ == "__main__":
    main()
 
