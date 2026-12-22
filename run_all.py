"""Run the Charlotte Crime Uncovered pipeline end to end.

Steps are skipped with a message if the required input file is missing, so a
partial run still produces what it can.
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent

STEPS = [
    ("fetch_violent.py", None),
    ("fetch_incidents.py", "incidents.csv"),
    ("fetch_homicide.py", None),
    ("fetch_demographics.py", None),
    ("fetch_fbi.py", None),
    ("analyze.py", "violent_crime.csv"),
    ("report.py", "analysis_summary.csv"),
    ("patterns.py", "incidents.csv"),
    ("visualize.py", "analysis_summary.csv"),
]


def main():
    failed = []
    for script, needs in STEPS:
        path = HERE / script
        if not path.exists():
            print(f"SKIP  {script} (file not found)")
            continue
        if needs and not (HERE / needs).exists():
            print(f"SKIP  {script} (needs {needs})")
            continue
        print(f"\n=== {script} ===")
        result = subprocess.run([sys.executable, str(path)], cwd=HERE)
        if result.returncode != 0:
            failed.append(script)
            print(f"FAILED {script}")

    print("\nPipeline finished.")
    if failed:
        print("Failed steps:", ", ".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
