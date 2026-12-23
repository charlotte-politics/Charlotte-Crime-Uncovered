"""Run the Charlotte Crime Uncovered pipeline end to end.

    python run_all.py                 # fetch everything, analyse, build, open
    python run_all.py --rebuild       # skip the fetch steps, just rebuild
    python run_all.py --since 2025-01-01 --days 180 --no-open

Steps are skipped with a message if the script or its required input file is
missing, so a partial run still produces what it can. Overlay steps are also
skipped if visualize.py failed, so they never patch a stale dashboard.
Child output is passed through live.
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent

OPEN_PAGES = [
    "dashboard.html",
    "dashboard_race.html",
    "dashboard_click.html",
    "dashboard_full.html",
    "watch.html",
]

# (script, required input file, kind, must-not-have-failed, extra args builder)
STEPS = [
    ("fetch_violent.py",      None,                   "fetch", None,           lambda a: []),
    ("fetch_incidents.py",    None,                   "fetch", None,           lambda a: ["--since", a.since]),
    ("fetch_homicide.py",     None,                   "fetch", None,           lambda a: []),
    ("fetch_extras.py",       None,                   "fetch", None,           lambda a: ["--since", a.since]),
    ("fetch_violent_attr.py", None,                   "fetch", None,           lambda a: []),
    ("get_race.py",           None,                   "fetch", None,           lambda a: []),
    ("tags.py",               "incidents.csv",        "build", None,           lambda a: []),
    ("analyze.py",            "violent_crime.csv",    "build", None,           lambda a: []),
    ("report.py",             "analysis_summary.csv", "build", None,           lambda a: []),
    ("patterns.py",           "incidents.csv",        "build", None,           lambda a: []),
    ("visualize.py",          "analysis_summary.csv", "build", None,           lambda a: []),
    ("race_card.py",          "npa_race.csv",         "build", "visualize.py", lambda a: []),
    ("map_click.py",          "dashboard.html",       "build", "visualize.py", lambda a: []),
    ("extras_overlay.py",     "dashboard.html",       "build", "visualize.py", lambda a: []),
    ("watch.py",              "incidents.csv",        "build", None,           lambda a: ["--days", str(a.days)]),
]


def stamp():
    return time.strftime("%H:%M:%S")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="skip the fetch steps")
    ap.add_argument("--since", default="2025-01-01", help="start date for incidents and 311")
    ap.add_argument("--days", type=int, default=180, help="days in the watch.html time-lapse")
    ap.add_argument("--no-open", action="store_true", help="do not open the results")
    args = ap.parse_args()

    plan = [s for s in STEPS if not (args.rebuild and s[2] == "fetch")]
    total = len(plan)
    failed = []
    started = time.time()
    env = dict(os.environ, PYTHONUNBUFFERED="1")

    for i, (script, needs, kind, after, build_args) in enumerate(plan, 1):
        path = HERE / script
        tag = f"{stamp()} [{i}/{total}]"
        if not path.exists():
            print(f"{tag} SKIP   {script} (file not found)", flush=True)
            continue
        if needs and not (HERE / needs).exists():
            print(f"{tag} SKIP   {script} (needs {needs})", flush=True)
            continue
        if after and after in failed:
            print(f"{tag} SKIP   {script} ({after} failed)", flush=True)
            continue

        print(f"{tag} RUN    {script} ...", flush=True)
        t0 = time.time()
        result = subprocess.run([sys.executable, str(path), *build_args(args)], cwd=HERE, env=env)
        elapsed = time.time() - t0

        if result.returncode != 0:
            failed.append(script)
            print(f"{tag} FAILED {script} ({elapsed:.1f}s)", flush=True)
        else:
            print(f"{tag} done   {script} ({elapsed:.1f}s)", flush=True)

    print(f"\n{stamp()} Pipeline finished in {time.time() - started:.1f}s.", flush=True)
    if failed:
        print("Failed steps:", ", ".join(failed), flush=True)

    if not args.no_open:
        for name in OPEN_PAGES:
            p = HERE / name
            if p.exists():
                os.startfile(p)
                print(f"opened  {name}", flush=True)
                time.sleep(0.5)
            else:
                print(f"missing {name} (not built)", flush=True)

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
