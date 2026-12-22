"""Build dashboard.html from the analysis outputs.

Reads analysis_summary.csv, analysis_detail.csv and incidents.csv if present,
and writes a single self-contained HTML file with embedded Plotly charts.
"""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

HERE = Path(__file__).parent
OUT = HERE / "dashboard.html"


def main():
    summary = HERE / "analysis_summary.csv"
    if not summary.exists():
        raise SystemExit("analysis_summary.csv not found. Run analyze.py first.")

    s = pd.read_csv(summary)
    s["year"] = s["year"].astype(str)

    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=("Violent crime, CMPD jurisdiction", "Year-over-year change",
                        "Offense breakdown", "Incidents by month"),
        specs=[[{"type": "xy"}, {"type": "xy"}],
               [{"type": "xy"}, {"type": "xy"}]],
    )

    fig.add_trace(go.Bar(x=s["year"], y=s["violent_count"], name="Violent offenses",
                         marker_color="#1F3864"), row=1, col=1)

    fig.add_trace(go.Scatter(x=s["year"], y=s["yoy_pct"], name="YoY %",
                             mode="lines+markers", line=dict(color="#C0392B")),
                  row=1, col=2)

    detail = HERE / "analysis_detail.csv"
    if detail.exists():
        d = pd.read_csv(detail)
        d["year"] = d["year"].astype(str)
        for offense, grp in d.groupby("offense"):
            fig.add_trace(go.Bar(x=grp["year"], y=grp["count"], name=str(offense)),
                          row=2, col=1)

    inc = HERE / "incidents.csv"
    if inc.exists():
        i = pd.read_csv(inc)
        if "DATE_REPORTED" in i.columns:
            i["DATE_REPORTED"] = pd.to_datetime(i["DATE_REPORTED"], errors="coerce")
            m = i.groupby(i["DATE_REPORTED"].dt.month).size().reset_index(name="count")
            m.columns = ["month", "count"]
            fig.add_trace(go.Scatter(x=m["month"], y=m["count"], mode="lines+markers",
                                     name="Incidents", line=dict(color="#2E7D32")),
                          row=2, col=2)

    fig.update_layout(
        title="Charlotte Crime Uncovered",
        height=900,
        template="plotly_white",
        barmode="group",
        legend=dict(orientation="h", y=-0.15),
    )

    html = fig.to_html(include_plotlyjs="cdn", full_html=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT.name}")


if __name__ == "__main__":
    main()
