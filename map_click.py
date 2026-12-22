"""Patch dashboard.html so clicking a map dot opens an incident card.

The map draws an evenly spaced sample of incidents, so a click can only open a
card for a dot that is actually drawn. Every count and chart still uses all rows.

The card shows only the fields the city publishes for that row. The incidents
layer carries no incident number and no report link, so the card offers a
records request to CMPD with the incident details pre-filled, and a news search.
Neither is a citation; the news search often finds nothing.

If you obtain incident numbers yourself, put them in incident_numbers.csv in
this folder with the columns date, location, number, link. Rows that match get
the number and link shown on the card; the rest are left as they are.

Run after visualize.py (and after race_card.py if you use it):

    python map_click.py
    start dashboard_click.html
"""

import csv
import json
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE / "dashboard.html"
OUT = HERE / "dashboard_click.html"
NUMBERS = HERE / "incident_numbers.csv"

RECORDS_URL = "https://charlottenc.justfoia.com/publicportal/home/newrequest"

CARD_HTML = "\n".join([
    '  <div class="card" id="incCard" style="display:none">',
    '    <h2 id="incTitle">Incident</h2>',
    '    <p class="note" id="incNote">Click a dot on the map to see what the incidents layer records for it.</p>',
    '    <div id="incBody" style="padding:0 14px 14px;font-size:14px;line-height:1.6"></div>',
    '    <div id="incLinks" style="padding:0 14px 16px;font-size:14px"></div>',
    '  </div>',
    '',
])

SCRIPT = "\n".join([
    '',
    '// ---- incident card ------------------------------------------------------',
    '// The incidents layer carries no narrative and no incident number: no report',
    '// text, no descriptions of people. The card shows only the fields the city',
    '// publishes for that row, plus a pre-filled records request and a news search.',
    '// INCIDENT_NUMBERS holds numbers you obtained yourself, keyed on date+location.',
    'const RECORDS_URL = ' + json.dumps(RECORDS_URL) + ';',
    'const INCIDENT_NUMBERS = __NUMBERS__;',
    'let mapPts = [];',
    '',
    'function esc(s) {',
    '  return String(s == null ? "" : s).replace(/[&<>"]/g, c => (',
    '    {"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;"}[c]));',
    '}',
    '',
    'function showIncident(i) {',
    '  const card = $("incCard");',
    '  if (!card || i == null || i < 0) return;',
    '  const row = rowAt(i);',
    '  const off = OFFENSES[row[C_OFF]] || "Unspecified";',
    '  const cats = CATS.filter((c, k) => row[CAT_START + k]);',
    '  const places = PLACES.filter((p, k) => row[PLACE_START + k]);',
    '  const date = row[C_DATE] || "";',
    '  const loc = row[C_LOC] || "";',
    '  const div = row[C_DIV] || "";',
    '  const key = date + "|" + loc;',
    '  const known = INCIDENT_NUMBERS[key];',
    '',
    '  $("incTitle").textContent = off;',
    '  $("incNote").textContent = "One incident from the CMPD incidents layer. " +',
    '    "The layer carries no report narrative, no incident number and no description of any person.";',
    '',
    '  const lines = [',
    '    ["Date reported", date],',
    '    ["Location", loc || "Not given"],',
    '    ["Patrol division", div || "Not given"],',
    '    ["Neighborhood (NPA)", row[C_NPA] || "Not given"],',
    '    ["Clearance", row[C_CLEAR] || "Not given"],',
    '    ["Categories", cats.length ? cats.join(", ") : "None tagged"],',
    '    ["Place type", places.length ? places.join(", ") : "None tagged"],',
    '    ["Coordinates", (row[C_LAT] && row[C_LON]) ? row[C_LAT] + ", " + row[C_LON] : "Not mapped"]',
    '  ];',
    '  if (known && known.number) lines.unshift(["Incident number", known.number]);',
    '  $("incBody").innerHTML = lines.map(l =>',
    '    "<div><b>" + esc(l[0]) + ":</b> " + esc(l[1]) + "</div>"',
    '  ).join("");',
    '',
    '  const ask = "Please provide the incident report for a " + off +',
    '    " reported on " + date + " at " + loc +',
    '    (div ? " (" + div + " division)" : "") +',
    '    ". The incident number is not shown in the city incidents layer; " +',
    '    "please match on date, location and offense.";',
    '  const askUrl = RECORDS_URL + "?requestDescription=" + encodeURIComponent(ask);',
    '  const q = [off, loc, date].filter(Boolean).join(" ");',
    '  const news = "https://www.google.com/search?q=" + encodeURIComponent(',
    '    q + " Charlotte NC"',
    '  ) + "&tbm=nws";',
    '',
    '  let links = "";',
    '  if (known && known.link) {',
    '    links += "<div><a href=\\"" + esc(known.link) + "\\" target=\\"_blank\\" rel=\\"noopener\\">" +',
    '      "Open the report</a> — link supplied by you, not by the city layer.</div>";',
    '  }',
    '  links += "<div><a href=\\"" + askUrl + "\\" target=\\"_blank\\" rel=\\"noopener\\">" +',
    '    "Request the report from the city</a> — the request is pre-filled with this incident.</div>" +',
    '    "<div style=\\"margin-top:6px\\"><a href=\\"" + news + "\\" target=\\"_blank\\" rel=\\"noopener\\">" +',
    '    "Search news coverage</a> — a search, not a citation; it often finds nothing.</div>";',
    '  $("incLinks").innerHTML = links;',
    '',
    '  card.style.display = "block";',
    '  card.scrollIntoView({behavior: "smooth", block: "nearest"});',
    '}',
    '',
])

PATCH_MAP = "\n".join([
    '  mapPts = pts;',
    '  Plotly.react("map", [{',
    '    lat: pts.map(i => latAll[i]), lon: pts.map(i => lonAll[i]),',
    '    type: "scattermap", mode: "markers",',
    '    marker: {size: 4, opacity: 0.45, color: "#C0392B"},',
    '    text: pts.map(i => locAll[i]),',
    '    hoverinfo: "text", name: "Incidents"',
    '  }], {',
    '    margin: {l:0,r:0,t:0,b:0},',
    '    map: {style: "carto-positron", center: {lat: 35.2271, lon: -80.8431}, zoom: 10}',
    '  }, {responsive:true});',
    '',
    '  const mapEl = $("map");',
    '  if (mapEl && !mapEl.dataset.clickBound) {',
    '    mapEl.dataset.clickBound = "1";',
    '    mapEl.on("plotly_click", ev => {',
    '      const p = ev.points && ev.points[0];',
    '      if (p && p.pointNumber != null) showIncident(mapPts[p.pointNumber]);',
    '    });',
    '  }',
])


def load_numbers():
    """Read incident_numbers.csv if present. Columns: date, location, number, link."""
    if not NUMBERS.exists():
        return {}
    out = {}
    with NUMBERS.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            date = (row.get("date") or "").strip()
            loc = (row.get("location") or "").strip()
            if not date or not loc:
                continue
            out[f"{date}|{loc}"] = {
                "number": (row.get("number") or "").strip(),
                "link": (row.get("link") or "").strip(),
            }
    return out


def main():
    if not SRC.exists():
        raise SystemExit("dashboard.html not found. Run visualize.py first.")

    html = SRC.read_text(encoding="utf-8")

    anchor = '  <div class="card">\n    <h2>Incident map</h2>'
    if anchor not in html:
        raise SystemExit("Could not find the incident map card in dashboard.html.")
    html = html.replace(anchor, CARD_HTML + anchor, 1)

    numbers = load_numbers()
    print(f"incident_numbers.csv: {len(numbers)} entries" if numbers
          else "incident_numbers.csv: not present, cards will show no incident numbers")

    init_marker = "\ntry {\n  init();"
    if init_marker not in html:
        raise SystemExit("Could not find init() in dashboard.html.")
    script = SCRIPT.replace("__NUMBERS__", json.dumps(numbers, separators=(",", ":")))
    html = html.replace(init_marker, script + init_marker, 1)

    old = "\n".join([
        '  Plotly.react("map", [{',
        '    lat: pts.map(i => latAll[i]), lon: pts.map(i => lonAll[i]),',
        '    type: "scattermap", mode: "markers",',
        '    marker: {size: 4, opacity: 0.45, color: "#C0392B"},',
        '    text: pts.map(i => locAll[i]),',
        '    hoverinfo: "text", name: "Incidents"',
        '  }], {',
        '    margin: {l:0,r:0,t:0,b:0},',
        '    map: {style: "carto-positron", center: {lat: 35.2271, lon: -80.8431}, zoom: 10}',
        '  }, {responsive:true});',
    ])
    if old not in html:
        raise SystemExit("Could not find the map Plotly.react call in dashboard.html.")
    html = html.replace(old, PATCH_MAP, 1)

    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.name} ({OUT.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
