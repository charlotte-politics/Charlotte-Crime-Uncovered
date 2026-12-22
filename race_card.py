"""Add a race overlay to dashboard.html -> dashboard_race.html.

Reads the race CSV in this folder (any name containing "race") and writes a copy
of dashboard.html with one extra card: the racial composition of the
neighborhoods in the current filter. It does not change dashboard.html.

    python race_card.py
    start dashboard_race.html
"""

import json
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
SRC = HERE / "dashboard.html"
OUT = HERE / "dashboard_race.html"

KEYS = {
    "npa": ["npa", "neighborhood profile area", "profile area"],
    "white": ["white"],
    "black": ["black", "african american"],
    "asian": ["asian"],
    "hispanic": ["hispanic", "latino"],
    "other": ["other", "two or more", "multiple"],
}

RACE_ORDER = ["White", "Black", "Asian", "Hispanic", "Other"]
RACE_COLORS = {
    "White": "#4C72B0",
    "Black": "#C0392B",
    "Asian": "#2E7D32",
    "Hispanic": "#D35400",
    "Other": "#7F8C8D",
}


def find_race_file():
    hits = [p for p in HERE.iterdir()
            if p.suffix.lower() in (".xlsx", ".xls", ".csv")
            and "race" in p.name.lower()]
    if not hits:
        raise SystemExit("No race file found in this folder.")
    return sorted(hits, key=lambda p: p.stat().st_mtime)[-1]


def read_table(path):
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path, low_memory=False)
    else:
        df = pd.read_excel(path)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def pick_columns(df):
    lower = {c: c.lower() for c in df.columns}
    found = {}
    for key, fragments in KEYS.items():
        for frag in fragments:
            hit = next((c for c in df.columns if frag in lower[c]), None)
            if hit:
                found[key] = hit
                break
    missing = [k for k in KEYS if k not in found]
    if missing:
        raise SystemExit(
            "Could not find these columns: " + ", ".join(missing) + "\n"
            "Columns present:\n  " + "\n  ".join(df.columns)
        )
    return found


def normalise_npa(value):
    if pd.isna(value):
        return ""
    s = str(value).strip()
    s = re.sub(r"^npa\s*", "", s, flags=re.I)
    s = re.sub(r"\.0$", "", s)
    return s


def build_race_table(df, cols):
    """Percentages on the 0-100 scale. A column whose max is <= 1 is read as fractions."""
    scale = {}
    for key in ["white", "black", "asian", "hispanic", "other"]:
        col = pd.to_numeric(df[cols[key]], errors="coerce").dropna()
        scale[key] = 100.0 if (len(col) and col.max() <= 1.0) else 1.0

    out = {}
    for _, row in df.iterrows():
        npa = normalise_npa(row[cols["npa"]])
        if not npa:
            continue
        entry = {}
        for key, label in zip(["white", "black", "asian", "hispanic", "other"], RACE_ORDER):
            v = pd.to_numeric(row[cols[key]], errors="coerce")
            if pd.notna(v):
                entry[label] = round(float(v) * scale[key], 1)
        if entry:
            out[npa] = entry
    return out


CARD = "\n".join([
    '  <div class="card">',
    '    <h2>Race of residents in view</h2>',
    '    <p class="note" id="raceNote">Residents of the neighborhood(s) in the current filter, from the',
    '    Quality of Life Explorer. This describes who lives in the area, not who is involved in incidents.</p>',
    '    <div id="cRace" class="chart"></div>',
    '  </div>',
    '',
])

SCRIPT = "\n".join([
    '',
    '// ---- race overlay -------------------------------------------------------',
    '// RACE maps NPA -> {White, Black, Asian, Hispanic, Other} as percentages.',
    '// It describes residents, not incidents. Nothing here is joined to a person.',
    'const RACE = __RACE__;',
    'const RACE_ORDER = ["White", "Black", "Asian", "Hispanic", "Other"];',
    'const RACE_COLORS = __RACE_COLORS__;',
    '',
    'function drawRace(rows) {',
    '  const el = $("cRace");',
    '  if (!el) return;',
    '',
    '  const inView = new Map();',
    '  rows.forEach(r => {',
    '    const n = r[C_NPA];',
    '    if (n) inView.set(n, (inView.get(n) || 0) + 1);',
    '  });',
    '',
    '  const known = [...inView.keys()].filter(n => RACE[n]);',
    '  if (!known.length) {',
    '    $("raceNote").textContent = "No race data for the neighborhood(s) in the current filter.";',
    '    Plotly.purge(el);',
    '    return;',
    '  }',
    '',
    '  const shown = known.sort((a, b) => inView.get(b) - inView.get(a)).slice(0, 12);',
    '  const traces = RACE_ORDER.map(label => ({',
    '    x: shown.map(n => RACE[n][label] || 0),',
    '    y: shown.map(n => "NPA " + n),',
    '    name: label,',
    '    type: "bar",',
    '    orientation: "h",',
    '    marker: {color: RACE_COLORS[label]},',
    '    hovertemplate: "%{y} — " + label + ": %{x:.1f}%<extra></extra>"',
    '  }));',
    '',
    '  $("raceNote").textContent = shown.length === 1',
    '    ? "Residents of this neighborhood, from the Quality of Life Explorer. " +',
    '      inView.get(shown[0]).toLocaleString() + " incidents in view here. " +',
    '      "Composition describes who lives in the area, not who is involved in incidents."',
    '    : "Residents of the top " + shown.length + " neighborhoods in view, from the Quality of Life " +',
    '      "Explorer. Composition describes who lives in the area, not who is involved in incidents.";',
    '',
    '  Plotly.react(el, traces, {',
    '    barmode: "stack",',
    '    margin: {t: 10, r: 20, b: 50, l: 90},',
    '    xaxis: {title: "Share of residents (%)", range: [0, 100]},',
    '    legend: {orientation: "h", y: -0.18}',
    '  }, {responsive: true});',
    '}',
    '',
])


def main():
    if not SRC.exists():
        raise SystemExit("dashboard.html not found. Run visualize.py first.")

    race_path = find_race_file()
    print(f"Reading race file: {race_path.name}")
    df = read_table(race_path)
    cols = pick_columns(df)
    print("  columns used: " + ", ".join(f"{k}={v}" for k, v in cols.items()))

    table = build_race_table(df, cols)
    if not table:
        raise SystemExit("The race file had no usable NPA rows.")
    print(f"  {len(table)} neighborhoods with race data")

    html = SRC.read_text(encoding="utf-8")

    marker = "\n</div>\n\n<footer>"
    if marker not in html:
        raise SystemExit("Could not find where to insert the card in dashboard.html.")
    html = html.replace(marker, CARD + marker, 1)

    init_marker = "\ntry {\n  init();"
    if init_marker not in html:
        raise SystemExit("Could not find init() in dashboard.html.")
    script = (SCRIPT
              .replace("__RACE__", json.dumps(table, separators=(",", ":")))
              .replace("__RACE_COLORS__", json.dumps(RACE_COLORS)))
    html = html.replace(init_marker, script + init_marker, 1)

    call_marker = "    drawHomicides();\n  } catch (e) {"
    if call_marker not in html:
        raise SystemExit("Could not find drawHomicides() call in dashboard.html.")
    html = html.replace(call_marker, "    drawHomicides();\n    drawRace(rows);\n  } catch (e) {", 1)

    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.name} ({OUT.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
