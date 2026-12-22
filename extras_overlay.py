"""Add 311 and neighborhood-context cards to the dashboard.

Reads npa_311.csv and npa_context.csv (from fetch_extras.py) and writes
dashboard_full.html. Builds on dashboard_race.html if present, else dashboard.html.

    python fetch_extras.py
    python extras_overlay.py
    start dashboard_full.html

These cards describe places. 311 counts are requests per neighborhood; context
values are neighborhood-level figures. Neither is about any individual.
"""

import json
import re
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
SRC = HERE / "dashboard_race.html"
if not SRC.exists():
    SRC = HERE / "dashboard.html"
OUT = HERE / "dashboard_full.html"


def norm_npa(v):
    if pd.isna(v):
        return ""
    s = re.sub(r"^npa\s*", "", str(v).strip(), flags=re.I)
    return re.sub(r"\.0$", "", s)


def load_311():
    p = HERE / "npa_311.csv"
    if not p.exists():
        return {}
    df = pd.read_csv(p)
    out = {}
    for _, r in df.iterrows():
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

SCRIPT = """
// ---- 311 + context overlay ----------------------------------------------
const S311 = __S311__;
const CTX = __CTX__;
const CTX_COLS = __CTX_COLS__;

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
}

function npaCounts(rows) {
  const m = new Map();
  rows.forEach(r => { const n = r[C_NPA]; if (n) m.set(String(n), (m.get(String(n)) || 0) + 1); });
  return m;
}

function draw311(rows) {
  const el = $("c311");
  if (!el) return;
  const inView = npaCounts(rows);
  const totals = {};
  let total = 0;
  inView.forEach((cnt, n) => {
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
"""


def main():
    if not SRC.exists():
        raise SystemExit("dashboard.html not found. Run visualize.py first.")
    s311 = load_311()
    ctx, cols = load_context()
    if not s311 and not ctx:
        raise SystemExit("No npa_311.csv or npa_context.csv found. Run fetch_extras.py first.")
    print(f"Building on {SRC.name}: 311 for {len(s311)} NPAs, context for {len(ctx)} NPAs ({len(cols)} variables)")

    html = SRC.read_text(encoding="utf-8")

    marker = "\n</div>\n\n<footer>"
    if marker not in html:
        raise SystemExit("Could not find where to insert the cards.")
    cards = (CARD_311 if s311 else "") + (CARD_CTX if ctx else "")
    html = html.replace(marker, cards + marker, 1)

    init_marker = "\ntry {\n  init();"
    if init_marker not in html:
        raise SystemExit("Could not find init() in the dashboard.")
    script = (SCRIPT.replace("__S311__", json.dumps(s311, separators=(",", ":")))
                    .replace("__CTX__", json.dumps(ctx, separators=(",", ":")))
                    .replace("__CTX_COLS__", json.dumps(cols)))
    html = html.replace(init_marker, script + init_marker, 1)

    calls = ("    draw311(rows);\n" if s311 else "") + ("    drawContext(rows);\n" if ctx else "")
    for old in ("    drawRace(rows);\n  } catch (e) {", "    drawHomicides();\n  } catch (e) {"):
        if old in html:
            new = old.replace("  } catch (e) {", calls + "  } catch (e) {")
            html = html.replace(old, new, 1)
            break
    else:
        raise SystemExit("Could not find the draw() call site.")

    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.name} ({OUT.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
