from pathlib import Path
import time

HERE = Path(__file__).parent

DATA = ["incidents.csv", "incidents_tagged.csv", "homicide.csv", "violent_crime.csv",
        "analysis_summary.csv", "npa_race.csv", "npa_311.csv", "npa_context.csv",
        "npa_violent_attr.csv"]
PAGES = ["dashboard.html", "dashboard_race.html", "dashboard_click.html",
         "dashboard_race_click.html", "dashboard_full.html", "watch.html"]
CARDS = {'id="cRace"': "race", 'id="c311"': "311", 'id="ctxTable"': "context",
         'id="cAttr"': "violent attributes", "JustFOIA": "incident card",
         'id="cHomYear"': "homicides"}


def when(p):
    return time.strftime("%b %d %H:%M", time.localtime(p.stat().st_mtime))


print("DATA FILES")
for name in DATA:
    p = HERE / name
    if not p.exists():
        print(f"  MISSING  {name}")
        continue
    with open(p, encoding="utf-8", errors="ignore") as f:
        lines = sum(1 for _ in f) - 1
    print(f"  ok       {name:<24} {lines:>9,} lines   {when(p)}")

print("\nPAGES")
for name in PAGES:
    p = HERE / name
    if not p.exists():
        print(f"  MISSING  {name}")
        continue
    text = p.read_text(encoding="utf-8", errors="ignore")
    found = [label for key, label in CARDS.items() if key in text]
    print(f"  ok       {name:<28} {p.stat().st_size/1e6:5.1f} MB   {when(p)}")
    print(f"           cards: {', '.join(found) if found else 'none of the overlay cards'}")

print("\nNEXT STEP")
if not (HERE / "npa_311.csv").exists() or not (HERE / "npa_context.csv").exists():
    print("  Run: python fetch_extras.py --since 2025-01-01")
elif not (HERE / "dashboard_full.html").exists():
    print("  Run: python extras_overlay.py")
else:
    print("  Run: start dashboard_full.html  and scroll to the bottom of the page")
