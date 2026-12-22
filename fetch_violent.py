"""Build dashboard.html: a hotspot map plus the trends a citizen cares about."""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

HERE = Path(__file__).parent
OUT = HERE / "dashboard.html"

NON_CRIMINAL_PREFIX = "8"
TOP_N = 25


def load_incidents():
    path = HERE / "incidents.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path, low_memory=False)
    if "HIGHEST_NIBRS_CODE" in df.columns:
        df = df[~df["HIGHEST_NIBRS_CODE"].astype(str).str.startswith(NON_CRIMINAL_PREFIX)]
    if "DATE_REPORTED" in df.columns:
        df["DATE_REPORTED"] = pd.to_datetime(df["DATE_REPORTED"], errors="coerce")
    for col in ("LATITUDE_PUBLIC", "LONGITUDE_PUBLIC"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def street_name(series):
    s = series.astype(str).str.upper().str.strip()
    s = s[s.ne("") & s.ne("NAN") & s.ne("NONE")]
    return s.str.replace(r"^\d+\s+", "", regex=True)


def top_streets(df, n=TOP_N):
    if "LOCATION" not in df.columns:
        return pd.DataFrame()
    counts = street_name(df["LOCATION"]).value_counts().head(n)
    out = counts.reset_index()
    out.columns = ["street", "incidents"]
    return out


def block_hotspots(df, n=TOP_N):
    if "LOCATION" not in df.columns:
        return pd.DataFrame()
    s = df["LOCATION"].astype(str).str.upper().str.strip()
    s = s[s.ne("") & s.ne("NAN") & s.ne("NONE")]
    counts = s.value_counts().head(n)
    out = counts.reset_index()
    out.columns = ["address", "incidents"]
    return out


def main():
    summary = HERE / "analysis_summary.csv"
    if not summary.exists():
        raise SystemExit("analysis_summary.csv not found. Run analyze.py first.")

    s = pd.read_csv(summary)
    s["year"] = s["year"].astype(str)

    inc = load_incidents()

    fig = make_subplots(
        rows=4, cols=2,
        subplot_titles=(
            "Violent crime, CMPD jurisdiction", "Year-over-year change",
            "Offense breakdown", "Incidents by month",
            "Incident map (hotspots)", "Incidents by hour of day",
            "Top streets", "Incidents by patrol division",
        ),
        specs=[[{"type": "xy"}, {"type": "xy"}],
               [{"type": "xy"}, {"type": "xy"}],
               [{"type": "mapbox"}, {"type": "xy"}],
               [{"type": "xy"}, {"type": "xy"}]],
        vertical_spacing=0.07,
        row_heights=[0.22, 0.22, 0.34, 0.22],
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

    if inc is not None and "DATE_REPORTED" in inc.columns:
        m = inc.groupby(inc["DATE_REPORTED"].dt.month).size().reset_index(name="count")
        m.columns = ["month", "count"]
        fig.add_trace(go.Scatter(x=m["month"], y=m["count"], mode="lines+markers",
                                 name="Incidents by month", line=dict(color="#2E7D32")),
                      row=2, col=2)

        h = inc.groupby(inc["DATE_REPORTED"].dt.hour).size().reset_index(name="count")
        h.columns = ["hour", "count"]
        fig.add_trace(go.Bar(x=h["hour"], y=h["count"], name="By hour",
                             marker_color="#D35400"), row=3, col=2)

    if inc is not None and {"LATITUDE_PUBLIC", "LONGITUDE_PUBLIC"} <= set(inc.columns):
        pts = inc.dropna(subset=["LATITUDE_PUBLIC", "LONGITUDE_PUBLIC"])
        pts = pts[pts["LATITUDE_PUBLIC"].between(35.0, 35.5)
                  & pts["LONGITUDE_PUBLIC"].between(-81.1, -80.5)]
        if not pts.empty:
            fig.add_trace(go.Scattermapbox(
                lat=pts["LATITUDE_PUBLIC"], lon=pts["LONGITUDE_PUBLIC"],
                mode="markers",
                marker=dict(size=4, opacity=0.55, color="#C0392B"),
                text=pts.get("HIGHEST_NIBRS_DESCRIPTION", ""),
                hoverinfo="text",
                name="Incidents",
            ), row=3, col=1)
            fig.update_layout(mapbox=dict(
                style="carto-positron",
                center=dict(lat=35.2271, lon=-80.8431),
                zoom=10,
            ))

    if inc is not None:
        streets = top_streets(inc)
        if not streets.empty:
            fig.add_trace(go.Bar(
                x=streets["incidents"], y=streets["street"], orientation="h",
                name="Top streets", marker_color="#8E44AD",
            ), row=4, col=1)

        if "CMPD_PATROL_DIVISION" in inc.columns:
            div = inc["CMPD_PATROL_DIVISION"].astype(str).value_counts().head(15).reset_index()
            div.columns = ["division", "incidents"]
            fig.add_trace(go.Bar(x=div["division"], y=div["incidents"],
                                 name="By patrol division", marker_color="#E67E22"),
                          row=4, col=2)

    fig.update_layout(
        title="Charlotte Crime Uncovered",
        height=2000,
        template="plotly_white",
        barmode="group",
        legend=dict(orientation="h", y=-0.05),
    )
    fig.update_yaxes(autorange="reversed", row=4, col=1)

    OUT.write_text(fig.to_html(include_plotlyjs="cdn", full_html=True), encoding="utf-8")
    print(f"Wrote {OUT.name}")

    if inc is not None:
        streets = top_streets(inc)
        blocks = block_hotspots(inc)
        if not streets.empty:
            print("\nTop streets:")
            print(streets.head(10).to_string(index=False))
        if not blocks.empty:
            print("\nTop addresses (block level):")
            print(blocks.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
