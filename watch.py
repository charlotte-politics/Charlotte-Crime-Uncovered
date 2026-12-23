"""Build watch.html: a self-contained time-lapse of incidents.

No API key, no map tiles, no internet needed to view it.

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


PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><title>Charlotte incidents: watch</title>
<style>
html,body{height:100%}
body{margin:0;background:#0b0f14;color:#e8edf2;font-family:system-ui,Segoe UI,sans-serif;display:flex;flex-direction:column}
#top{display:flex;gap:12px;align-items:center;padding:10px 14px;flex-wrap:wrap}
#date{font-size:22px;font-weight:600;min-width:180px}
button,select{background:#18202a;color:#e8edf2;border:1px solid #33404f;padding:6px 12px;border-radius:6px;font-size:14px;cursor:pointer}
#slider{flex:1;min-width:220px}
#info{padding:0 14px 6px;font-size:13px;color:#9fb0c0;display:flex;gap:18px;flex-wrap:wrap}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px}
#mapwrap{flex:1;min-height:300px;position:relative}
#map{position:absolute;inset:0;width:100%;height:100%;cursor:grab}
#daily{width:100%;height:90px;display:block;cursor:pointer}
#foot{padding:6px 14px 10px;font-size:12px;color:#7d8d9c}
</style></head><body>
<div id="top">
 <button id="play">Play</button>
 <span id="date"></span>
 <input type="range" id="slider" min="0" step="0.01" value="0">
 <label>Speed <select id="speed"><option value="3">Slow</option><option value="8" selected>Normal</option><option value="20">Fast</option><option value="45">Very fast</option></select></label>
 <label>Trail <select id="trail"><option value="1">1 day</option><option value="3" selected>3 days</option><option value="7">7 days</option><option value="14">14 days</option></select></label>
</div>
<div id="info">
 <span id="count"></span>
 <span><i class="dot" style="background:#ff5a5a"></i>Violent</span>
 <span><i class="dot" style="background:#ffb04d"></i>Property</span>
 <span><i class="dot" style="background:#6cc4ff"></i>Other</span>
 <span>Scroll to zoom, drag to pan, double-click to reset. Click the bar chart to jump.</span>
</div>
<div id="mapwrap"><canvas id="map"></canvas></div>
<canvas id="daily"></canvas>
<div id="foot">Each dot is one reported incident at its publicly released location. Dots fade as they age. This shows where reports were made, not who was involved. __NOTE__</div>
<script>
const D = __DATA__;
const COLORS = ["#ff5a5a", "#ffb04d", "#6cc4ff"];
const days = D.dates.length, N = D.lat.length;
const $ = id => document.getElementById(id);
const map = $("map"), ctx = map.getContext("2d");
const chart = $("daily"), cctx = chart.getContext("2d");
const bg = document.createElement("canvas"), bctx = bg.getContext("2d");
let pos = 0, trail = 3, perSec = 8, playing = false, lastT = 0, W = 0, H = 0, dpr = 1;

const LAT = D.lat.map(v => v / 1e4), LON = D.lon.map(v => v / 1e4);
let minLat = 1e9, maxLat = -1e9, minLon = 1e9, maxLon = -1e9;
for (let i = 0; i < N; i++) {
  if (LAT[i] < minLat) minLat = LAT[i]; if (LAT[i] > maxLat) maxLat = LAT[i];
  if (LON[i] < minLon) minLon = LON[i]; if (LON[i] > maxLon) maxLon = LON[i];
}
const kx = Math.cos((minLat + maxLat) / 2 * Math.PI / 180);
const view = {cx: 0, cy: 0, s: 1};
$("slider").max = days - 1;

function fit() {
  view.cx = (minLon + maxLon) / 2 * kx;
  view.cy = (minLat + maxLat) / 2;
  view.s = Math.min(W / ((maxLon - minLon) * kx), H / (maxLat - minLat)) * 0.94;
}
const toX = lon => (lon * kx - view.cx) * view.s + W / 2;
const toY = lat => H / 2 - (lat - view.cy) * view.s;

function resize() {
  dpr = window.devicePixelRatio || 1;
  const r = map.getBoundingClientRect();
  W = r.width; H = r.height;
  map.width = W * dpr; map.height = H * dpr;
  bg.width = W * dpr; bg.height = H * dpr;
  const cw = chart.getBoundingClientRect().width;
  chart.width = cw * dpr; chart.height = 90 * dpr;
  fit(); drawBg(); render();
}

function drawBg() {
  bctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  bctx.fillStyle = "#0b0f14";
  bctx.fillRect(0, 0, W, H);
  bctx.fillStyle = "rgba(120,150,190,0.16)";
  for (let i = 0; i < N; i++) bctx.fillRect(toX(LON[i]), toY(LAT[i]), 1.3, 1.3);
}

function drawChart(cur) {
  const cw = chart.width / dpr, ch = 90;
  cctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  cctx.clearRect(0, 0, cw, ch);
  const max = Math.max(...D.daily, 1), bw = cw / days;
  for (let d = 0; d < days; d++) {
    const h = (D.daily[d] / max) * (ch - 16);
    cctx.fillStyle = d === cur ? "#ffffff" : (d < cur ? "#4C72B0" : "#26323f");
    cctx.fillRect(d * bw, ch - h, Math.max(bw - 0.5, 0.5), h);
  }
}

function render() {
  const cur = Math.min(days - 1, Math.floor(pos));
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.drawImage(bg, 0, 0);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const lo = Math.max(0, Math.floor(pos - trail) + 1);
  const a = D.start[lo], b = D.start[cur + 1];
  let shown = 0;
  for (let c = 0; c < 3; c++) {
    ctx.fillStyle = COLORS[c];
    for (let i = a; i < b; i++) {
      if (D.cat[i] !== c) continue;
      ctx.globalAlpha = Math.max(0.12, 1 - 0.88 * (pos - D.day[i]) / trail);
      ctx.beginPath();
      ctx.arc(toX(LON[i]), toY(LAT[i]), 2.6, 0, 6.2832);
      ctx.fill();
      shown++;
    }
  }
  ctx.globalAlpha = 1;
  $("date").textContent = D.dates[cur];
  $("slider").value = pos;
  $("count").textContent = D.daily[cur].toLocaleString() + " incidents reported this day";
  drawChart(cur);
}

function loop(t) {
  if (playing) {
    const dt = lastT ? (t - lastT) / 1000 : 0;
    pos += dt * perSec;
    if (pos >= days) pos = 0;
    render();
  }
  lastT = t;
  requestAnimationFrame(loop);
}

$("play").onclick = () => { playing = !playing; $("play").textContent = playing ? "Pause" : "Play"; };
$("slider").oninput = e => { pos = +e.target.value; render(); };
$("speed").onchange = e => { perSec = +e.target.value; };
$("trail").onchange = e => { trail = +e.target.value; render(); };
chart.onclick = e => {
  const r = chart.getBoundingClientRect();
  pos = Math.min(days - 1, Math.floor((e.clientX - r.left) / r.width * days));
  render();
};

map.addEventListener("wheel", e => {
  e.preventDefault();
  const r = map.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  const wx = (mx - W / 2) / view.s + view.cx, wy = view.cy - (my - H / 2) / view.s;
  view.s *= e.deltaY < 0 ? 1.2 : 1 / 1.2;
  view.cx = wx - (mx - W / 2) / view.s;
  view.cy = wy + (my - H / 2) / view.s;
  drawBg(); render();
}, {passive: false});

let drag = null;
map.onmousedown = e => { drag = {x: e.clientX, y: e.clientY}; map.style.cursor = "grabbing"; };
window.onmouseup = () => { drag = null; map.style.cursor = "grab"; };
window.onmousemove = e => {
  if (!drag) return;
  view.cx -= (e.clientX - drag.x) / view.s;
  view.cy += (e.clientY - drag.y) / view.s;
  drag = {x: e.clientX, y: e.clientY};
  drawBg(); render();
};
map.ondblclick = () => { fit(); drawBg(); render(); };
window.onresize = resize;

resize();
requestAnimationFrame(loop);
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
