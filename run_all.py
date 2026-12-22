"""Run the Charlotte Crime Uncovered pipeline end to end.

Steps are skipped with a message if the required input file is missing, so a
partial run still produces what it can. Child output is passed through live.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent

STEPS = [
    ("fetch_violent.py", None),
    ("fetch_incidents.py", "incidents.csv"),
    ("fetch_homicide.py", None),
    ("fetch_demographics.py", None),
    ("analyze.py", "violent_crime.csv"),
    ("report.py", "analysis_summary.csv"),
    ("patterns.py", "incidents.csv"),
    ("visualize.py", "analysis_summary.csv"),
]


def stamp():
    return time.strftime("%H:%M:%S")


def main():
    total = len(STEPS)
    failed = []
    started = time.time()
    env = dict(os.environ, PYTHONUNBUFFERED="1")

    for i, (script, needs) in enumerate(STEPS, 1):
        path = HERE / script
        if not path.exists():
            print(f"{stamp()} [{i}/{total}] SKIP   {script} (file not found)", flush=True)
            continue
        if needs and not (HERE / needs).exists():
            print(f"{stamp()} [{i}/{total}] SKIP   {script} (needs {needs})", flush=True)
            continue

        print(f"{stamp()} [{i}/{total}] RUN    {script} ...", flush=True)
        t0 = time.time()
        result = subprocess.run([sys.executable, str(path)], cwd=HERE, env=env)
        elapsed = time.time() - t0

        if result.returncode != 0:
            failed.append(script)
            print(f"{stamp()} [{i}/{total}] FAILED {script} ({elapsed:.1f}s)", flush=True)
        else:
            print(f"{stamp()} [{i}/{total}] done   {script} ({elapsed:.1f}s)", flush=True)

    print(f"\n{stamp()} Pipeline finished in {time.time() - started:.1f}s.", flush=True)
    if failed:
        print("Failed steps:", ", ".join(failed), flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
