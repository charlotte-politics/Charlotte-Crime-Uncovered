"""Add 311, neighborhood-context and violent-crime-attribute cards to the dashboard.

Reads npa_311.csv, npa_context.csv, npa_violent_attr.csv (any that exist) and writes
dashboard_full.html. Builds on the newest of dashboard_click / dashboard_race /
dashboard.html, so cards from earlier overlays are kept.

These cards describe places. Nothing here is about an individual.
"""

import json
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
BASE = HERE / "dashboard.html"
OUT = HERE / "dashboard_full.html"


def pick_source():
    for p in (HERE / "dashboard_click.html", HERE / "dashboard_race.html"):
        if p.exists() and BASE.exists() and p.stat().st_mtime >= BASE.stat().st_mtime:
            return p
    return BASE


def norm_npa(v):
    if pd.isna(v):
        return ""
    s = re.sub(r"^npa\s*", "", str(v).strip(), flags=re.I)
    return re.sub(r"\.0$", "", s)


def load_311():
    p = HERE / "npa_311.csv"
    if not p.exists():
        return {}
    out = {}
    for _, r in pd.read_csv(p).iterrows():
        n = norm_npa(r["NPA"])
        if n:
            out.setdefault(n, {})[str(r["Type"])] = int(r["Count"])
    return out


def load_context():
    p = HERE / "npa_context.csv"
    if not p.exists():
        return {}, []
    df = pd.read_csv(p)
    cols = [c for c in df.columns if c != "NPA"]
    out = {}
    for _, r in df.iterrows():
        n = norm_npa(r["NPA"])
        if n:
            out[n] = {c: (None if pd.isna(r[c]) else round(float(r[c]), 2)) for c in cols}
    return out, cols


def load_attr():
    p = HERE / "npa_violent_attr.csv"
    if not p.exists():
        return {}, []
    df = pd.read_csv(p, low_memory=False)
    need = {"ROW_TYPE", "GEOGRAPHY", "GEOGRAPHY_ID", "CALENDAR_YEAR", "OFFENSE_DESCRIPTION",
            "ATTRIBUTE", "ATTRIBUTE_VALUE", "ATTRIBUTE_COUNT"}
    if not need <= set(df.columns):
        print("  violent attributes: expected columns missing, skipping")
        return {}, []
    rt = df["ROW_TYPE"].astype(str).str.lower()
    d = df[rt.str.contains("npa|neighborhood")].copy()
    if d.empty:
        print("  violent attributes: no NPA rows. ROW_TYPE values are: "
              + ", ".join(sorted(df["ROW_TYPE"].astype(str).unique())[:10]))
        return {}, []
    key = d["GEOGRAPHY_ID"].astype(str).str.extract(r"(\d+)")[0]
    alt = d["GEOGRAPHY"].astype(str).str.extract(r"(\d+)")[0]
    d["key"] = key.fillna(alt)
    d = d.dropna(subset=["key"])
    off = d["OFFENSE_DESCRIPTION"].astype(str).str.strip().str.lower()
    if (off == "violent crime").any():
        d = d[off == "violent crime"]
    yr = pd.to_numeric(d["CALENDAR_YEAR"], errors="coerce")
    d = d[yr >= yr.max() - 2].copy()
    d["ATTRIBUTE_COUNT"] = pd.to_numeric(d["ATTRIBUTE_COUNT"], errors="coerce").fillna(0)
    g = d.groupby(["key", "ATTRIBUTE", "ATTRIBUTE_VALUE"])["ATTRIBUTE_COUNT"].sum()
    out = {}
    for (k, a, v), c in g.items():
        if c > 0:
            out.setdefault(norm_npa(k), {}).setdefault(str(a), {})[str(v)] = int(c)
    names = sorted({a for n in out.values() for a in n})
    print(f"  violent attributes: {len(out)} NPAs, {len(names)} attributes (last 3 years)")
    return out, names


CARD_311 = """
  <div class="card">
    <h2>311 requests in view</h2>
    <p class="note" id="n311">311 requests in the neighborhood(s) in the current filter. These are
    requests from residents about conditions (trash, vehicles, lighting), not crimes.</p>
    <div id="c311" class="chart"></div>
  </div>
"""

CARD_CTX = """
  <div class="card">
    <h2>Neighborhood context</h2>
    <p class="note">Quality of Life Explorer figures for the neighborhoods with the most incidents in
    view. These describe the place, not any person.</p>
    <div id="ctxTable" style="overflow-x:auto"></div>
  </div>
"""

CARD_ATTR = """
  <div class="card">
    <h2>Violent offenses by recorded attribute</h2>
    <p class="note" id="nAttr">Counts of reported violent offenses in the neighborhood(s) in view, grouped
    by one recorded characteristic. These are aggregate counts for an area, not individuals.</p>
    <div style="margin:0 14px 6px"><select id="attrSel"></select></div>
    <div id="cAttr" class="chart"></div>
  </div>
"""

SCRIPT = r"""
// ---- 311 + context + violent attribute overlay ---------------------------
const S311 = __S311__;
const CTX = __CTX__;
const CTX_COLS = __CTX_COLS__;
const ATTR = __ATTR__;
const ATTR_NAMES = __ATTR_NAMES__;

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
}

function nk(n) { return String(n).replace(/^npa\s*/i, "").replace(/\.0$/, ""); }

function npaCounts(rows) {
  const m = new Map();
  rows.forEach(r => { const n = r[C_NPA]; if (n) { const k = nk(n); m.set(k, (m.get(k) || 0) + 1); } });
  return m;
}

function draw311(rows) {
  const el = $("c311");
  if (!el) return;
  const totals = {};
  let total = 0;
  npaCounts(rows).forEach((cnt, n) => {
    const t = S311[n];
    if (!t) return;
    Object.keys(t).forEach(k => { totals[k] = (totals[k] || 0) + t[k]; total += t[k]; });
  });
  const top = Object.entries(totals).sort((a, b) => b[1] - a[1]).slice(0, 12).reverse();
  if (!top.length) {
    $("n311").textContent = "No 311 data for the neighborhood(s) in the current filter.";
    Plotly.purge(el);
    return;
  }
  $("n311").textContent = total.toLocaleString() + " 311 requests in the neighborhood(s) in view, " +
    "next to " + rows.length.toLocaleString() + " incidents. 311 requests are resident reports about " +
    "conditions, not crimes.";
  Plotly.react(el, [{
    type: "bar", orientation: "h",
    x: top.map(d => d[1]), y: top.map(d => d[0]),
    marker: {color: "#4C72B0"},
    hovertemplate: "%{y}: %{x:,}<extra></extra>"
  }], {margin: {t: 10, r: 20, b: 40, l: 220}, xaxis: {title: "Requests"}}, {responsive: true});
}

function drawContext(rows) {
  const el = $("ctxTable");
  if (!el) return;
  const counts = [...npaCounts(rows).entries()].filter(e => CTX[e[0]])
    .sort((a, b) => b[1] - a[1]).slice(0, 8);
  if (!counts.length) { el.textContent = "No context data for the neighborhood(s) in view."; return; }
  let h = "<table style='border-collapse:collapse;font-size:13px'><tr><th style='text-align:left;padding:4px 8px'>NPA</th>" +
    "<th style='text-align:right;padding:4px 8px'>Incidents</th>" +
    CTX_COLS.map(c => "<th style='text-align:right;padding:4px 8px'>" + esc(c) + "</th>").join("") + "</tr>";
  counts.forEach(([n, cnt]) => {
    h += "<tr><td style='padding:4px 8px'>NPA " + esc(n) + "</td><td style='text-align:right;padding:4px 8px'>" +
      cnt.toLocaleString() + "</td>" +
      CTX_COLS.map(c => {
        const v = CTX[n][c];
        return "<td style='text-align:right;padding:4px 8px'>" + (v === null || v === undefined ? "–" : v.toLocaleString()) + "</td>";
      }).join("") + "</tr>";
  });
  el.innerHTML = h + "</table>";
}

function drawAttr(rows) {
  const el = $("cAttr"), sel = $("attrSel");
  if (!el || !sel) return;
  if (!sel.options.length) {
    ATTR_NAMES.forEach(a => {
      const o = document.createElement("option");
      o.value = a; o.textContent = a; sel.appendChild(o);
    });
    sel.onchange = () => draw();
  }
  const attr = sel.value;
  const totals = {};
  let any = false;
  npaCounts(rows).forEach((cnt, n) => {
    const a = ATTR[n];
    if (!a || !a[attr]) return;
    Object.entries(a[attr]).forEach(([v, c]) => { totals[v] = (totals[v] || 0) + c; any = true; });
  });
  if (!any) {
    $("nAttr").textContent = "No attribute data for the neighborhood(s) in the current filter.";
    Plotly.purge(el);
    return;
  }
  const top = Object.entries(totals).sort((a, b) => b[1] - a[1]).slice(0, 12).reverse();
  Plotly.react(el, [{
    type: "bar", orientation: "h",
    x: top.map(d => d[1]), y: top.map(d => d[0]),
    marker: {color: "#C0392B"},
    hovertemplate: "%{y}: %{x:,}<extra></extra>"
  }], {margin: {t: 10, r: 20, b: 40, l: 200}, xaxis: {title: "Reported offenses, last 3 years"}}, {responsive: true});
}
"""


def main():
    src = pick_source()
    if not src.exists():
        raise SystemExit("dashboard.html not found. Run visualize.py first.")
    s311 = load_311()
    ctx, cols = load_context()
    attr, attr_names = load_attr()
    if not (s311 or ctx or attr):
        raise SystemExit("No npa_311.csv, npa_context.csv or npa_violent_attr.csv found. "
                         "Run fetch_extras.py first.")

    html = src.read_text(encoding="utf-8")
    print(f"Building on {src.name} (race card: {'yes' if 'id=\"cRace\"' in html else 'no'}, "
          f"map click: {'yes' if 'dashboard_click' in src.name else 'no'})")
    print(f"  311 for {len(s311)} NPAs, context for {len(ctx)} NPAs ({len(cols)} variables)")

    marker = "\n</div>\n\n<footer>"
    if marker not in html:
        raise SystemExit("Could not find where to insert the cards.")
    cards = (CARD_311 if s311 else "") + (CARD_CTX if ctx else "") + (CARD_ATTR if attr else "")
    html = html.replace(marker, cards + marker, 1)

    init_marker = "\ntry {\n  init();"
    if init_marker not in html:
        raise SystemExit("Could not find init() in the dashboard.")
    script = (SCRIPT.replace("__S311__", json.dumps(s311, separators=(",", ":")))
                    .replace("__CTX__", json.dumps(ctx, separators=(",", ":")))
                    .replace("__CTX_COLS__", json.dumps(cols))
                    .replace("__ATTR__", json.dumps(attr, separators=(",", ":")))
                    .replace("__ATTR_NAMES__", json.dumps(attr_names)))
    html = html.replace(init_marker, script + init_marker, 1)

    calls = []
    if s311:
        calls.append("    draw311(rows);")
    if ctx:
        calls.append("    drawContext(rows);")
    if attr:
        calls.append("    drawAttr(rows);")
    call_marker = "\n  } catch (e) {\n    showError"
    if call_marker not in html:
        raise SystemExit("Could not find the draw() call site.")
    html = html.replace(call_marker, "\n" + "\n".join(calls) + call_marker, 1)

    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.name} ({OUT.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
