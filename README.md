# Charlotte Crime Uncovered

An open-source data toolkit for reporting on crime in Charlotte and Mecklenburg County. It pulls from the Charlotte Open Data Portal (ArcGIS REST services) and the FBI Crime Data Explorer, normalizes the results, and produces Excel reports, charts, and a browser dashboard.

This is a sister project to Charlotte City Council Agenda Toolkit. The same rules apply: the toolkit finds and organizes numbers; it does not verify them. Every figure must be checked against the source before publication.

## What it does

- `fetch_violent.py` — pulls monthly FBI UCR Part I violent crime counts from the CMPD Violent Crime layer, filtered to the CMPD jurisdiction, and writes `violent_crime.csv`.
- `fetch_incidents.py` — pulls CMPD incident reports for a date window, excluding non-criminal 800-series NIBRS codes and unfounded cases, and writes `incidents.csv`.
- `fetch_homicide.py` — pulls the CMPD Homicide layer and writes `homicide.csv`.
- `fetch_demographics.py` — pulls CMPD Violent Crime Attribute (victim and offender demographics) and writes `demographics.csv`.
- `fetch_fbi.py` — pulls agency-level figures for the Charlotte-Mecklenburg Police Department (ORI NC0600100) from the FBI Crime Data Explorer and writes `fbi_compare.csv`.
- `analyze.py` — computes year-over-year change, per-100,000 rates, and offense breakdowns from the CSVs.
- `report.py` — writes `crime_report.xlsx` with formatted tables.
- `patterns.py` — writes `patterns.xlsx`: hotspots by NPA, repeat locations, clearance rates, seasonal patterns.
- `visualize.py` — builds `dashboard.html`.
- `run_all.py` — runs the pipeline end to end.

## Requirements

Python 3.10 or newer.

    pip install -r requirements.txt

Dependencies: `requests`, `pandas`, `openpyxl`, `plotly`.

## Quick start

    python fetch_violent.py
    python fetch_incidents.py --since 2025-01-01
    python fetch_homicide.py
    python fetch_demographics.py
    python fetch_fbi.py
    python analyze.py
    python report.py
    python patterns.py
    python visualize.py

Or run the whole sequence with `python run_all.py`.

## Data sources

All endpoints are hardcoded; there is no discovery step.

**Charlotte Open Data Portal** (ArcGIS REST, no key required, JSON output):

- Violent Crime: `https://gis.charlottenc.gov/arcgis/rest/services/ODP/ViolentCrimeData/MapServer/0/query`
- Violent Crime Attribute: `https://gis.charlottenc.gov/arcgis/rest/services/ODP/ViolentCrimeAttribute/MapServer/0/query`
- CMPD Incidents: `https://gis.charlottenc.gov/arcgis/rest/services/CMPD/CMPDIncidents/MapServer/0/query`
- CMPD Homicide: `https://gis.charlottenc.gov/arcgis/rest/services/ODP/Homicide/MapServer/0/query`

**FBI Crime Data Explorer** — agency-level UCR/NIBRS figures for ORI NC0600100, used for the state and national comparison. An API key is required and is read from the `FBI_API_KEY` environment variable.

**CMPD published reports** — the quarterly and year-end Public Safety Reports on charlottenc.gov are the official figures. The portal data is documentation-grade and will not reconcile exactly with them.

## Known limitations

Read these before citing anything the toolkit produces.

The portal is not the official count. CMPD directs users to its published Crime Statistics Report for official figures. Portal data includes unfounded cases and non-criminal reports unless filtered, which the fetch scripts do by default. State in any published piece that figures are portal-derived and unfounded-filtered.

Units are mixed. In the Violent Crime layer, homicide, rape, and aggravated assault are victim counts while robbery is an incident count, per FBI UCR convention. Filter to the combined offense row rather than summing across offense types, or the total will double-count.

Rates depend on the denominator. Per-100,000 figures use the FBI's population for the CMPD service area (City of Charlotte plus unincorporated Mecklenburg County), not the city population alone.

The 2024 baseline was elevated. Violent crime in 2024 ran roughly twice the national rate, so a 2025 decline returns the city toward its recent norm rather than below it. Year-over-year percentages should be read against a multi-year series.

Categories and hotspot labels are computed from report geography, not verified addresses. Neighborhood Profile Area boundaries are the city's, not the public's mental map of a neighborhood.

## Files

- `fetch_violent.py`, `fetch_incidents.py`, `fetch_homicide.py`, `fetch_demographics.py`, `fetch_fbi.py` — data pulls
- `analyze.py` — rates and year-over-year change
- `report.py` — formatted Excel report
- `patterns.py` — hotspot, clearance, and seasonal analysis
- `visualize.py` — dashboard builder
- `run_all.py` — pipeline runner
- `requirements.txt`
- `LICENSE` — MIT
