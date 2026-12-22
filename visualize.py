"""Build dashboard.html: an interactive crime dashboard for Charlotte.

Reads incidents_tagged.csv (from tags.py) and homicide.csv (from fetch_homicide.py).
Filters run in the browser, so the page needs no server.

Run after tags.py and fetch_homicide.py.
"""

import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
OUT = HERE / "dashboard.html"

GUN_WORDS = ["HANDGUN", "FIREARM", "RIFLE", "SHOTGUN", "GUN", "PISTOL", "REVOLVER"]
KNIFE_WORDS = ["KNIFE", "CUTTING"]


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
    df = pd.read_csv(path, low_memory=False)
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


def build_rows(inc):
    cols = ["DATE_REPORTED", "LOCATION", "CMPD_PATROL_DIVISION", "PLACE_TYPE_DESCRIPTION",
            "CLEARANCE_STATUS", "HIGHEST_NIBRS_DESCRIPTION", "LATITUDE_PUBLIC",
            "LONGITUDE_PUBLIC"]
    keep = [c for c in cols if c in inc.columns]
    cat_cols = [c for c in inc.columns if c.startswith("cat_")]
    place_cols = [c for c in inc.columns if c.startswith("place_")]
    keep += cat_cols + place_cols

    d = inc[keep].copy()
    d["DATE_REPORTED"] = d["DATE_REPORTED"].dt.strftime("%Y-%m-%d")
    for c in cat_cols + place_cols:
        d[c] = d[c].astype(bool)
    for c in ("LATITUDE_PUBLIC", "LONGITUDE_PUBLIC"):
        if c in d.columns:
            d[c] = d[c].round(5)
    d = d.fillna("")
    return d.to_dict(orient="records")


def build_homicide_rows(hom):
    if hom is None:
        return []
    cols = ["DATE_REPORTED", "WEAPON", "weapon_group", "IPV", "CLEARANCE_STATUS",
            "CORRIDOR", "CMPD_PATROL_DIVISION", "LATITUDE_PUBLIC", "LONGITUDE_PUBLIC"]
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
  footer { font-size:12px; color:var(--muted); padding:0 28px 40px; max-width:1400px; margin:0 auto; }
</style>
</head>
<body>
<header>
  <h1>Charlotte Crime Uncovered</h1>
  <p>Incidents reported to CMPD, with homicide weapon and intimate-partner detail from the homicide layer.</p>
</header>

<div class="wrap">
  <div class="filters">
    <label>Category
      <select id="fCat"><option value="">All categories</option></select>
    </label>
    <label>Place type
      <select id="fPlace"><option value="">All places</option></select>
    </label>
    <label>Patrol division
      <select id="fDiv"><option value="">All divisions</option></select>
    </label>
    <label>From
      <input type="date" id="fFrom">
    </label>
    <label>To
      <input type="date" id="fTo">
    </label>
    <button id="reset" class="ghost">Reset</button>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="n" id="kCount">–</div><div class="l">Incidents in view</div></div>
    <div class="kpi"><div class="n" id="kTopCat">–</div><div class="l">Top category</div></div>
    <div class="kpi"><div class="n" id="kTopStreet">–</div><div class="l">Top street</div></div>
    <div class="kpi"><div class="n" id="kOpen">–</div><div class="l">Share still open</div></div>
  </div>

  <div class="card">
    <h2>Incident map</h2>
    <p class="note">Points are incident locations. Zoom in to see street-level clusters.</p>
    <div id="map" class="chart map"></div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Incidents by month</h2>
      <p class="note">Counts in the current filter.</p>
      <div id="cMonth" class="chart"></div>
    </div>
    <div class="card">
      <h2>Incidents by hour of day</h2>
      <p class="note">When reports were taken.</p>
      <div id="cHour" class="chart"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Top streets</h2>
      <p class="note">Street name with the house number removed.</p>
      <div id="cStreet" class="chart tall"></div>
    </div>
    <div class="card">
      <h2>Top categories</h2>
      <p class="note">An incident can sit in more than one category.</p>
      <div id="cCat" class="chart tall"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Homicides by weapon</h2>
      <p class="note">From the homicide layer, 2015 onward. Gun includes handgun, firearm, rifle and shotgun.</p>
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
const INC = __INC__;
const HOM = __HOM__;

const CATS = ["cat_Violent","cat_Property","cat_Vehicle","cat_Drugs","cat_Weapons",
              "cat_Disorder","cat_Sex Offenses","cat_Family / Domestic"];
const PLACES = ["place_Retail","place_Residence","place_Street","place_School","place_Transit"];

const $ = id => document.getElementById(id);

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
  fillSelect($("fCat"), CATS.filter(c => INC.some(r => r[c])), c => c.replace("cat_",""));
  fillSelect($("fPlace"), PLACES.filter(p => INC.some(r => r[p])), p => p.replace("place_",""));
  fillSelect($("fDiv"), uniq(INC.map(r => r.CMPD_PATROL_DIVISION)));

  const dates = INC.map(r => r.DATE_REPORTED).filter(Boolean).sort();
  if (dates.length) {
    $("fFrom").value = dates[0];
    $("fTo").value = dates[dates.length - 1];
  }

  ["fCat","fPlace","fDiv","fFrom","fTo"].forEach(id => $(id).addEventListener("change", draw));
  $("reset").addEventListener("click", () => {
    $("fCat").value = ""; $("fPlace").value = ""; $("fDiv").value = "";
    if (dates.length) { $("fFrom").value = dates[0]; $("fTo").value = dates[dates.length-1]; }
    draw();
  });

  draw();
}

function filtered() {
  const cat = $("fCat").value, place = $("fPlace").value, div = $("fDiv").value;
  const from = $("fFrom").value, to = $("fTo").value;
  return INC.filter(r => {
    if (cat && !r[cat]) return false;
    if (place && !r[place]) return false;
    if (div && r.CMPD_PATROL_DIVISION !== div) return false;
    if (from && r.DATE_REPORTED < from) return false;
    if (to && r.DATE_REPORTED > to) return false;
    return true;
  });
}

function countBy(rows, keyFn) {
  const m = new Map();
  rows.forEach(r => { const k = keyFn(r); if (k !== "" && k !== null) m.set(k, (m.get(k)||0)+1); });
  return m;
}

function draw() {
  const rows = filtered();

  $("kCount").textContent = rows.length.toLocaleString();

  const catCounts = CATS.map(c => [c.replace("cat_",""), rows.filter(r => r[c]).length])
                        .filter(x => x[1] > 0).sort((a,b) => b[1]-a[1]);
  $("kTopCat").textContent = catCounts.length ? catCounts[0][0] : "–";

  const streets = [...countBy(rows, r => streetName(r.LOCATION)).entries()]
                  .sort((a,b) => b[1]-a[1]);
  $("kTopStreet").textContent = streets.length ? streets[0][0] : "–";

  const open = rows.filter(r => String(r.CLEARANCE_STATUS).toLowerCase().includes("open")).length;
  $("kOpen").textContent = rows.length ? Math.round(100*open/rows.length) + "%" : "–";

  const months = [...countBy(rows, r => r.DATE_REPORTED.slice(0,7)).entries()].sort();
  Plotly.react("cMonth", [{
    x: months.map(m => m[0]), y: months.map(m => m[1]),
    type: "scatter", mode: "lines+markers", line: {color:"#1F3864"}, fill: "tozeroy",
    fillcolor: "rgba(31,56,100,.12)", name: "Incidents"
  }], {margin:{t:10,r:20,b:60,l:60}, xaxis:{type:"category"}}, {responsive:true});

  const hourCounts = new Map();
  rows.forEach(r => {
    const d = new Date(r.DATE_REPORTED);
    if (!isNaN(d)) hourCounts.set(d.getHours(), (hourCounts.get(d.getHours())||0)+1);
  });
  Plotly.react("cHour", [{
    x: [...Array(24).keys()], y: [...Array(24).keys()].map(h => hourCounts.get(h)||0),
    type: "bar", marker: {color:"#D35400"}, name: "Incidents"
  }], {margin:{t:10,r:20,b:50,l:60}, xaxis:{title:"Hour"}, yaxis:{title:"Incidents"}}, {responsive:true});

  const topStreets = streets.slice(0, 15).reverse();
  Plotly.react("cStreet", [{
    x: topStreets.map(s => s[1]), y: topStreets.map(s => s[0]),
    type: "bar", orientation: "h", marker: {color:"#8E44AD"}, name: "Incidents"
  }], {margin:{t:10,r:20,b:50,l:180}, xaxis:{title:"Incidents"}}, {responsive:true});

  Plotly.react("cCat", [{
    x: catCounts.map(c => c[1]), y: catCounts.map(c => c[0]),
    type: "bar", orientation: "h", marker: {color:"#2E7D32"}, name: "Incidents"
  }], {margin:{t:10,r:20,b:50,l:150}, xaxis:{title:"Incidents"}}, {responsive:true});

  const pts = rows.filter(r => r.LATITUDE_PUBLIC && r.LONGITUDE_PUBLIC);
  Plotly.react("map", [{
    lat: pts.map(r => r.LATITUDE_PUBLIC), lon: pts.map(r => r.LONGITUDE_PUBLIC),
    type: "scattermap", mode: "markers",
    marker: {size: 4, opacity: 0.45, color: "#C0392B"},
    text: pts.map(r => (r.HIGHEST_NIBRS_DESCRIPTION||"") + "<br>" + (r.LOCATION||"")),
    hoverinfo: "text", name: "Incidents"
  }], {
    margin: {l:0,r:0,t:0,b:0},
    map: {style: "carto-positron", center: {lat: 35.2271, lon: -80.8431}, zoom: 10}
  }, {responsive:true});

  drawHomicides();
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

init();
</script>
</body>
</html>
"""


def main():
    inc = load_incidents()
    if inc is None:
        raise SystemExit("incidents_tagged.csv not found. Run fetch_incidents.py then tags.py.")

    hom = load_homicides()
    print(f"Incidents: {len(inc):,}  Homicides: {len(hom) if hom is not None else 0:,}")

    html = TEMPLATE.replace("__INC__", json.dumps(build_rows(inc), default=str))
    html = html.replace("__HOM__", json.dumps(build_homicide_rows(hom), default=str))

    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.name} ({OUT.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
Copy
Then:

cd C:\Users\M_I_K\Downloads
python visualize.py
start dashboard.html
Copy
If the paste cuts off, tell me the line number of the error and I will send only the remainder.







Visit Orlando
Ad
Unwrap fun this holiday season and give the gift of memories
Save 40% on Hot
image.png
looks beautiful but need to fix this nonsense -



Right — the hour chart is nonsense, exactly as I flagged. The date field is a day only, so every incident lands at midnight and the browser shifts it into your local timezone, which is why everything piles up at 19 and 20. There is no hour to show.

I will replace that panel with something the data actually supports: incidents by day of week, which is real because the date is known. Two edits to visualize.py — the HTML label and the JS that draws it.

Find this block in the HTML template:

    <div class="card">
      <h2>Incidents by hour of day</h2>
      <p class="note">When reports were taken.</p>
      <div id="cHour" class="chart"></div>
    </div>
Copy
Replace it with:

    <div class="card">
      <h2>Incidents by day of week</h2>
      <p class="note">Day the report was taken. The source gives a date only, not a time.</p>
      <div id="cHour" class="chart"></div>
    </div>
Copy
Then find this block in the JavaScript:

  const hourCounts = new Map();
  rows.forEach(r => {
    const d = new Date(r.DATE_REPORTED);
    if (!isNaN(d)) hourCounts.set(d.getHours(), (hourCounts.get(d.getHours())||0)+1);
  });
  Plotly.react("cHour", [{
    x: [...Array(24).keys()], y: [...Array(24).keys()].map(h => hourCounts.get(h)||0),
    type: "bar", marker: {color:"#D35400"}, name: "Incidents"
  }], {margin:{t:10,r:20,b:50,l:60}, xaxis:{title:"Hour"}, yaxis:{title:"Incidents"}}, {responsive:true});
Copy
Replace it with:

  const DAYS = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];
  const dayCounts = Array(7).fill(0);
  rows.forEach(r => {
    const d = new Date(r.DATE_REPORTED + "T12:00:00");
    if (!isNaN(d)) dayCounts[d.getDay()]++;
  });
  Plotly.react("cHour", [{
    x: DAYS, y: dayCounts,
    type: "bar", marker: {color:"#D35400"}, name: "Incidents"
  }], {margin:{t:10,r:20,b:50,l:60}, xaxis:{title:"Day"}, yaxis:{title:"Incidents"}}, {responsive:true});
Copy
The T12:00:00 matters — it anchors the date at noon so the timezone shift cannot push it onto the wrong day.

Save, then run python visualize.py again and refresh the page. The categories chart below it is fine as it stands: Property at roughly 77,000 and Violent at roughly 31,000 match the counts from tags.py, and the small bars for Family/Domestic and Sex Offenses are the honest numbers, not a bug.







i need the entire code



Full file, with the day-of-week fix applied. Select all in visualize.py, delete, paste this, save, run python visualize.py.

"""Build dashboard.html: an interactive crime dashboard for Charlotte.

Reads incidents_tagged.csv (from tags.py) and homicide.csv (from fetch_homicide.py).
Filters run in the browser, so the page needs no server.

Run after tags.py and fetch_homicide.py.
"""

import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
OUT = HERE / "dashboard.html"

GUN_WORDS = ["HANDGUN", "FIREARM", "RIFLE", "SHOTGUN", "GUN", "PISTOL", "REVOLVER"]
KNIFE_WORDS = ["KNIFE", "CUTTING"]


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
    df = pd.read_csv(path, low_memory=False)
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


def build_rows(inc):
    cols = ["DATE_REPORTED", "LOCATION", "CMPD_PATROL_DIVISION", "PLACE_TYPE_DESCRIPTION",
            "CLEARANCE_STATUS", "HIGHEST_NIBRS_DESCRIPTION", "LATITUDE_PUBLIC",
            "LONGITUDE_PUBLIC"]
    keep = [c for c in cols if c in inc.columns]
    cat_cols = [c for c in inc.columns if c.startswith("cat_")]
    place_cols = [c for c in inc.columns if c.startswith("place_")]
    keep += cat_cols + place_cols

    d = inc[keep].copy()
    d["DATE_REPORTED"] = d["DATE_REPORTED"].dt.strftime("%Y-%m-%d")
    for c in cat_cols + place_cols:
        d[c] = d[c].astype(bool)
    for c in ("LATITUDE_PUBLIC", "LONGITUDE_PUBLIC"):
        if c in d.columns:
            d[c] = d[c].round(5)
    d = d.fillna("")
    return d.to_dict(orient="records")


def build_homicide_rows(hom):
    if hom is None:
        return []
    cols = ["DATE_REPORTED", "WEAPON", "weapon_group", "IPV", "CLEARANCE_STATUS",
            "CORRIDOR", "CMPD_PATROL_DIVISION", "LATITUDE_PUBLIC", "LONGITUDE_PUBLIC"]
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
  footer { font-size:12px; color:var(--muted); padding:0 28px 40px; max-width:1400px; margin:0 auto; }
</style>
</head>
<body>
<header>
  <h1>Charlotte Crime Uncovered</h1>
  <p>Incidents reported to CMPD, with homicide weapon and intimate-partner detail from the homicide layer.</p>
</header>

<div class="wrap">
  <div class="filters">
    <label>Category
      <select id="fCat"><option value="">All categories</option></select>
    </label>
    <label>Place type
      <select id="fPlace"><option value="">All places</option></select>
    </label>
    <label>Patrol division
      <select id="fDiv"><option value="">All divisions</option></select>
    </label>
    <label>From
      <input type="date" id="fFrom">
    </label>
    <label>To
      <input type="date" id="fTo">
    </label>
    <button id="reset" class="ghost">Reset</button>
  </div>

  <div class="kpis">
    <div class="kpi"><div class="n" id="kCount">–</div><div class="l">Incidents in view</div></div>
    <div class="kpi"><div class="n" id="kTopCat">–</div><div class="l">Top category</div></div>
    <div class="kpi"><div class="n" id="kTopStreet">–</div><div class="l">Top street</div></div>
    <div class="kpi"><div class="n" id="kOpen">–</div><div class="l">Share still open</div></div>
  </div>

  <div class="card">
    <h2>Incident map</h2>
    <p class="note">Points are incident locations. Zoom in to see street-level clusters.</p>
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
      <p class="note">Street name with the house number removed.</p>
      <div id="cStreet" class="chart tall"></div>
    </div>
    <div class="card">
      <h2>Top categories</h2>
      <p class="note">An incident can sit in more than one category.</p>
      <div id="cCat" class="chart tall"></div>
    </div>
  </div>

  <div class="grid2">
    <div class="card">
      <h2>Homicides by weapon</h2>
      <p class="note">From the homicide layer, 2015 onward. Gun includes handgun, firearm, rifle and shotgun.</p>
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
const INC = __INC__;
const HOM = __HOM__;

const CATS = ["cat_Violent","cat_Property","cat_Vehicle","cat_Drugs","cat_Weapons",
              "cat_Disorder","cat_Sex Offenses","cat_Family / Domestic"];
const PLACES = ["place_Retail","place_Residence","place_Street","place_School","place_Transit"];

const $ = id => document.getElementById(id);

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
  fillSelect($("fCat"), CATS.filter(c => INC.some(r => r[c])), c => c.replace("cat_",""));
  fillSelect($("fPlace"), PLACES.filter(p => INC.some(r => r[p])), p => p.replace("place_",""));
  fillSelect($("fDiv"), uniq(INC.map(r => r.CMPD_PATROL_DIVISION)));

  const dates = INC.map(r => r.DATE_REPORTED).filter(Boolean).sort();
  if (dates.length) {
    $("fFrom").value = dates[0];
    $("fTo").value = dates[dates.length - 1];
  }

  ["fCat","fPlace","fDiv","fFrom","fTo"].forEach(id => $(id).addEventListener("change", draw));
  $("reset").addEventListener("click", () => {
    $("fCat").value = ""; $("fPlace").value = ""; $("fDiv").value = "";
    if (dates.length) { $("fFrom").value = dates[0]; $("fTo").value = dates[dates.length-1]; }
    draw();
  });

  draw();
}

function filtered() {
  const cat = $("fCat").value, place = $("fPlace").value, div = $("fDiv").value;
  const from = $("fFrom").value, to = $("fTo").value;
  return INC.filter(r => {
    if (cat && !r[cat]) return false;
    if (place && !r[place]) return false;
    if (div && r.CMPD_PATROL_DIVISION !== div) return false;
    if (from && r.DATE_REPORTED < from) return false;
    if (to && r.DATE_REPORTED > to) return false;
    return true;
  });
}

function countBy(rows, keyFn) {
  const m = new Map();
  rows.forEach(r => { const k = keyFn(r); if (k !== "" && k !== null) m.set(k, (m.get(k)||0)+1); });
  return m;
}

function draw() {
  const rows = filtered();

  $("kCount").textContent = rows.length.toLocaleString();

  const catCounts = CATS.map(c => [c.replace("cat_",""), rows.filter(r => r[c]).length])
                        .filter(x => x[1] > 0).sort((a,b) => b[1]-a[1]);
  $("kTopCat").textContent = catCounts.length ? catCounts[0][0] : "–";

  const streets = [...countBy(rows, r => streetName(r.LOCATION)).entries()]
                  .sort((a,b) => b[1]-a[1]);
  $("kTopStreet").textContent = streets.length ? streets[0][0] : "–";

  const open = rows.filter(r => String(r.CLEARANCE_STATUS).toLowerCase().includes("open")).length;
  $("kOpen").textContent = rows.length ? Math.round(100*open/rows.length) + "%" : "–";

  const months = [...countBy(rows, r => r.DATE_REPORTED.slice(0,7)).entries()].sort();
  Plotly.react("cMonth", [{
    x: months.map(m => m[0]), y: months.map(m => m[1]),
    type: "scatter", mode: "lines+markers", line: {color:"#1F3864"}, fill: "tozeroy",
    fillcolor: "rgba(31,56,100,.12)", name: "Incidents"
  }], {margin:{t:10,r:20,b:60,l:60}, xaxis:{type:"category"}}, {responsive:true});

  const DAYS = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];
  const dayCounts = Array(7).fill(0);
  rows.forEach(r => {
    const d = new Date(r.DATE_REPORTED + "T12:00:00");
    if (!isNaN(d)) dayCounts[d.getDay()]++;
  });
  Plotly.react("cHour", [{
    x: DAYS, y: dayCounts,
    type: "bar", marker: {color:"#D35400"}, name: "Incidents"
  }], {margin:{t:10,r:20,b:50,l:60}, xaxis:{title:"Day"}, yaxis:{title:"Incidents"}}, {responsive:true});

  const topStreets = streets.slice(0, 15).reverse();
  Plotly.react("cStreet", [{
    x: topStreets.map(s => s[1]), y: topStreets.map(s => s[0]),
    type: "bar", orientation: "h", marker: {color:"#8E44AD"}, name: "Incidents"
  }], {margin:{t:10,r:20,b:50,l:180}, xaxis:{title:"Incidents"}}, {responsive:true});

  Plotly.react("cCat", [{
    x: catCounts.map(c => c[1]), y: catCounts.map(c => c[0]),
    type: "bar", orientation: "h", marker: {color:"#2E7D32"}, name: "Incidents"
  }], {margin:{t:10,r:20,b:50,l:150}, xaxis:{title:"Incidents"}}, {responsive:true});

  const pts = rows.filter(r => r.LATITUDE_PUBLIC && r.LONGITUDE_PUBLIC);
  Plotly.react("map", [{
    lat: pts.map(r => r.LATITUDE_PUBLIC), lon: pts.map(r => r.LONGITUDE_PUBLIC),
    type: "scattermap", mode: "markers",
    marker: {size: 4, opacity: 0.45, color: "#C0392B"},
    text: pts.map(r => (r.HIGHEST_NIBRS_DESCRIPTION||"") + "<br>" + (r.LOCATION||"")),
    hoverinfo: "text", name: "Incidents"
  }], {
    margin: {l:0,r:0,t:0,b:0},
    map: {style: "carto-positron", center: {lat: 35.2271, lon: -80.8431}, zoom: 10}
  }, {responsive:true});

  drawHomicides();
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

init();
</script>
</body>
</html>
"""


def main():
    inc = load_incidents()
    if inc is None:
        raise SystemExit("incidents_tagged.csv not found. Run fetch_incidents.py then tags.py.")

    hom = load_homicides()
    print(f"Incidents: {len(inc):,}  Homicides: {len(hom) if hom is not None else 0:,}")

    html = TEMPLATE.replace("__INC__", json.dumps(build_rows(inc), default=str))
    html = html.replace("__HOM__", json.dumps(build_homicide_rows(hom), default=str))

    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.name} ({OUT.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
