"""Build watch.html: a time-lapse of incidents you can play, pause and scrub.

    python watch.py --days 180
    start watch.html
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
SRC = HERE / "incidents.csv"
OUT = HERE / "watch.html"

VIOLENT = ("assault", "robbery", "homicide", "murder", "rape", "sex", "kidnap", "weapon", "shoot")
PROPERTY = ("burglary", "larceny", "theft", "vehicle", "arson", "vandal", "shoplift", "stolen", "fraud", "break")


def category(desc):
    d = str(desc).lower()
    if any(w in d for w in VIOLENT):
        return 0
    if any(w in d for w in PROPERTY):
        return 1
    return 2


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Charlotte incidents: watch</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
body{margin:0;background:#111;color:#eee;font-family:system-ui,sans-serif}
#top{display:flex;gap:12px;align-items:center;padding:10px 14px;flex-wrap:wrap}
#date{font-size:22px;font-weight:600;min-width:170px}
button,select{background:#222;color:#eee;border:1px solid #444;padding:6px 12px;border-radius:6px;font-size:14px;cursor:pointer}
#slider{flex:1;min-width:220px}
#map{height:66vh}#daily{height:20vh}
#info{padding:0 14px;font-size:13px;color:#aaa}
</style></head><body>
<div id="top">
 <button id="play">Play</button>
 <span id="date"></span>
 <input type="range" id="slider" min="0" value="0">
 <label>Speed <select id="speed"><option value="3">Slow</option><option value="8" selected>Normal</option><option value="20">Fast</option><option value="45">Very fast</option></select></label>
 <label>Trail <select id="trail"><option value="1">1 day</option><option value="3" selected>3 days</option><option value="7">7 days</option><option value="14">14 days</option></select></label>
</div>
<div id="info"></div>
<div id="map"></div><div id="daily"></div>
<div id="info2" style="padding:6px 14px;font-size:12px;color:#888">Each dot is one reported incident at its publicly released location. Dots fade as they age. This shows where reports were made, not who was involved. __NOTE__</div>
<script>
const D = __DATA__;
const COLORS = ["#ff4d4d", "#ffa94d", "#74c0fc"], NAMES = ["Violent", "Property", "Other"];
const days = D.dates.length;
let day = 0, trail = 3, playing = false, timer = null, perSec = 8;
const $ = id => document.getElementById(id);
$("slider").max = days - 1;

function mapTraces() {
  const lo = Math.max(0, day - trail + 1), a = D.start[lo], b = D.start[day + 1];
  return [0, 1, 2].map(c => {
    const x = [], y = [], o = [];
    for (let i = a; i < b; i++) {
      if (D.cat[i] !== c) continue;
      x.push(D.lon[i] / 1e4); y.push(D.lat[i] / 1e4);
      o.push(Math.max(0.15, 1 - 0.85 * (day - D.day[i]) / trail));
    }
    return {type: "scattermapbox", mode: "markers", lon: x, lat: y, name: NAMES[c],
            marker: {size: 6, color: COLORS[c], opacity: o}, hoverinfo: "skip"};
  });
}

const mapLayout = {
  mapbox: {style: "carto-darkmatter", center: {lat: 35.227, lon: -80.843}, zoom: 9.6},
  margin: {t: 0, r: 0, b: 0, l: 0}, paper_bgcolor: "#111",
  legend: {orientation: "h", y: 0.02, font: {color: "#eee"}}, uirevision: "keep"
};

function render() {
  Plotly.react("map", mapTraces(), mapLayout, {responsive: true});
  $("date").textContent = D.dates[day];
  $("slider").value = day;
  $("info").textContent = D.daily[day].toLocaleString() + " incidents reported on this day";
  Plotly.relayout("daily", {shapes: [{type: "line", x0: D.dates[day], x1: D.dates[day], y0: 0, y1: 1,
                                       yref: "paper", line: {color: "#fff", width: 2}}]});
}

function step() { day = (day + 1) % days; render(); }
function setPlaying(p) {
  playing = p; $("play").textContent = p ? "Pause" : "Play";
  clearInterval(timer);
  if (p) timer = setInterval(step, 1000 / perSec);
}

$("play").onclick = () => setPlaying(!playing);
$("slider").oninput = e => { day = +e.target.value; render(); };
$("speed").onchange = e => { perSec = +e.target.value; if (playing) setPlaying(true); };
$("trail").onchange = e => { trail = +e.target.value; render(); };

Plotly.newPlot("daily", [{type: "bar", x: D.dates, y: D.daily, marker: {color: "#4C72B0"}, hoverinfo: "x+y"}], {
  margin: {t: 6, r: 14, b: 28, l: 44}, paper_bgcolor: "#111", plot_bgcolor: "#111",
  font: {color: "#ccc"}, xaxis: {gridcolor: "#222"}, yaxis: {gridcolor: "#222", title: "Per day"}
}, {responsive: true}).then(render);
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=180, help="how many recent days to animate")
    ap.add_argument("--max", type=int, default=200000, help="cap on plotted points")
    args = ap.parse_args()

    if not SRC.exists():
        raise SystemExit("incidents.csv not found. Run fetch_incidents.py first.")
    df = pd.read_csv(SRC, usecols=["DATE_REPORTED", "LATITUDE_PUBLIC", "LONGITUDE_PUBLIC",
                                   "HIGHEST_NIBRS_DESCRIPTION"], low_memory=False)
    df["d"] = pd.to_datetime(df["DATE_REPORTED"], errors="coerce")
    df = df.dropna(subset=["d", "LATITUDE_PUBLIC", "LONGITUDE_PUBLIC"])
    df = df[df["LATITUDE_PUBLIC"].between(34.9, 35.6) & df["LONGITUDE_PUBLIC"].between(-81.1, -80.5)]
    end = df["d"].max().normalize()
    start = end - pd.Timedelta(days=args.days - 1)
    df = df[df["d"] >= start].copy()
    df["day"] = (df["d"].dt.normalize() - start).dt.days

    n_days = args.days
    daily = np.bincount(df["day"], minlength=n_days).tolist()
    note = ""
    if len(df) > args.max:
        df = df.sample(args.max, random_state=1)
        note = f"Showing a random sample of {args.max:,} points; the bar chart uses all incidents."
    df = df.sort_values("day")

    cats = {d: category(d) for d in df["HIGHEST_NIBRS_DESCRIPTION"].unique()}
    df["cat"] = df["HIGHEST_NIBRS_DESCRIPTION"].map(cats)
    dayv = df["day"].to_numpy()
    data = {
        "dates": [(start + pd.Timedelta(days=i)).strftime("%a %b %d, %Y") for i in range(n_days)],
        "daily": daily,
        "start": np.searchsorted(dayv, np.arange(n_days + 1)).tolist(),
        "day": dayv.tolist(),
        "lat": (df["LATITUDE_PUBLIC"] * 1e4).round().astype(int).tolist(),
        "lon": (df["LONGITUDE_PUBLIC"] * 1e4).round().astype(int).tolist(),
        "cat": df["cat"].astype(int).tolist(),
    }
    html = PAGE.replace("__DATA__", json.dumps(data, separators=(",", ":"))).replace("__NOTE__", note)
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.name}: {len(df):,} incidents over {n_days} days ({OUT.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
