# Charlotte Crime Uncovered

An interactive dashboard built from the City of Charlotte's CMPD incidents and
homicide layers, with neighborhood context from the Quality of Life Explorer and
311 service requests. Filters and charts run in the browser, so the pages need
no server.

Everything on the dashboard describes places and reports, not people. See
"What the data does and does not say" below.

## Quick start

You need Windows, Python 3.9 or newer, and these packages:

```text
pip install pandas requests
```

Open Command Prompt, go to the folder that holds the scripts, and run the whole
pipeline. Every new Command Prompt window starts in `C:\Users\<you>`, so the
`cd` line is needed each time:

```text
cd /d "C:\path\to\this\folder"
python run_all.py
```

`run_all.py` prints a numbered, timestamped line for each step, passes the
child scripts' output through live, and opens the finished pages when it ends.
It takes a few minutes on a full run, mostly the downloads.

| Command | What it does |
| --- | --- |
| `python run_all.py` | Downloads fresh data, analyses, builds every page, opens the results. |
| `python run_all.py --rebuild` | Skips the downloads and rebuilds the pages from the CSVs already on disk. |
| `python run_all.py --since 2025-01-01` | Start date for incidents and 311 requests. |
| `python run_all.py --days 180` | Days of history in the time-lapse. |
| `python run_all.py --no-open` | Build everything without opening the browser. |

A step is skipped, with a message, if its script or its input file is missing.
The overlay steps are also skipped if `visualize.py` failed, so they never patch
an out-of-date dashboard. If any step fails, the run finishes the rest and lists
the failed steps at the end.

## What you get

| Output | What it is |
| --- | --- |
| `dashboard.html` | The base dashboard: map, filters, monthly and weekday charts, top streets, categories, offenses, patrol divisions, homicide charts. |
| `dashboard_race.html` | The base dashboard plus the race-of-residents card. |
| `dashboard_click.html` | The base dashboard plus the click-a-dot incident card. |
| `dashboard_full.html` | The dashboard with the 311, neighborhood-context and violent-offense-attribute cards added. This is the one to open. |
| `watch.html` | A time-lapse of incidents you can play, pause and scrub. |

`dashboard_full.html` builds on the newest of `dashboard_click.html`,
`dashboard_race.html` and `dashboard.html`, so cards from earlier overlays are
kept. The overlay scripts never change `dashboard.html`.

## Files

### Downloads

| File | What it does | Writes |
| --- | --- | --- |
| `fetch_incidents.py` | Pulls CMPD incident reports, excluding non-criminal 800-series NIBRS codes and unfounded cases. | `incidents.csv` |
| `fetch_homicide.py` | Pulls the CMPD homicide layer. | `homicide.csv` |
| `fetch_violent.py` | Pulls monthly FBI UCR Part I violent crime counts for the CMPD jurisdiction. | `violent_crime.csv` |
| `fetch_extras.py` | Pulls 311 requests and Quality of Life variables by neighborhood. | `npa_311.csv`, `npa_context.csv` |
| `fetch_violent_attr.py` | Pulls the violent crime attribute table with a live progress bar. About 273,000 rows. | `npa_violent_attr.csv` |
| `get_race.py` | Pulls race and ethnicity percentages by neighborhood from the Quality of Life service. | `npa_race.csv` |

No API key is needed for any of them. They read the City of Charlotte ArcGIS
service at `gis.charlottenc.gov`.

### Processing and building

| File | What it does | Reads | Writes |
| --- | --- | --- | --- |
| `tags.py` | Adds category and place-type flags. | `incidents.csv` | `incidents_tagged.csv` |
| `analyze.py` | Analyses the violent crime counts. | `violent_crime.csv` | `analysis_summary.csv` |
| `report.py` | Builds the written report from the analysis. | `analysis_summary.csv` | report output |
| `patterns.py` | Looks for patterns in the incidents. | `incidents.csv` | pattern output |
| `visualize.py` | Builds the base dashboard. | `incidents_tagged.csv`, `homicide.csv` | `dashboard.html` |

### Overlays and extras

| File | What it does | Writes |
| --- | --- | --- |
| `race_card.py` | Adds the race card. | `dashboard_race.html` |
| `map_click.py` | Adds the incident card shown when you click a map dot. | `dashboard_click.html` |
| `extras_overlay.py` | Adds the 311, neighborhood-context and violent-attribute cards. | `dashboard_full.html` |
| `watch.py` | Builds the time-lapse from `incidents.csv`. | `watch.html` |
| `run_all.py` | Runs everything above in order. | |
| `inspect_attr.py` | Optional. Prints the structure of `npa_violent_attr.csv`. | |
| `incident_numbers.csv` | Optional. Incident numbers and report links you supply. | |

## Running steps by hand

The order matters. Each step reads files the earlier ones wrote:

```text
python fetch_incidents.py --since 2025-01-01
python tags.py
python fetch_homicide.py
python fetch_violent.py
python fetch_extras.py --since 2025-01-01
python fetch_violent_attr.py
python get_race.py
python analyze.py
python report.py
python patterns.py
python visualize.py
python race_card.py
python map_click.py
python extras_overlay.py
python watch.py --days 180
start dashboard_full.html
start watch.html
```

Type each command on its own line and press Enter after each one. Pasting
several commands at once can run them together.

## The cards

**Race card.** Shows the racial composition of the neighborhoods in the current
filter, from the Quality of Life Explorer. The percentages describe who lives in
the area, not who is involved in incidents, and the card says so on its face.
Nothing is joined to an individual record; the only connection is the
neighborhood.

**Incident card.** Clicking a map dot opens the fields the city publishes for
that row, plus two links: a records request to the city's JustFOIA portal with
the incident details pre-filled, and a news search. The news search is a search,
not a citation, and often finds nothing. The map draws an evenly spaced sample
capped at 40,000 dots, so only drawn dots are clickable. Every count, KPI and
chart uses all rows.

**311 requests in view.** Counts 311 requests in the neighborhoods in the
current filter, for the top 25 request types since the `--since` date, with
everything else grouped as "All other types". 311 requests are residents
reporting conditions such as trash, vehicles and lighting. They are not crimes.

**Neighborhood context.** A table for the neighborhoods with the most incidents
in view: household income, vacant land, bachelor's degree share, tree canopy,
home ownership, rental cost, housing code violations, student absenteeism, 311
request rate and violent crime rate, from the Quality of Life Explorer. To add
or remove variables, edit `QOL_NAMES` at the top of `fetch_extras.py`. The names
must match the layer names the service reports.

**Violent offenses by recorded attribute.** Pick an attribute from the menu and
see the breakdown of reported violent offenses in the neighborhoods in view,
over the last three years in the data. These are aggregate counts published by
the city, with no individual records. The card uses rows whose `ROW_TYPE`
mentions an NPA or neighborhood, and uses only the "Violent Crime" total rows
when they exist so subtotals are not counted twice.

**Time-lapse.** `watch.html` plays incidents day by day on a dark map. Dots
fade as they age. Red is violent, orange is property and blue is everything
else, chosen from keywords in the NIBRS description. A daily-count chart sits
under the map with a marker that follows the playback. Controls: Play, a date
slider, a speed menu and a trail length menu. The map uses the publicly released
coordinates and needs an internet connection to load the map tiles and Plotly.

## What the data does and does not say

The incidents layer gives the date reported, the NIBRS offense description, the
location, the patrol division, the clearance status, the neighborhood (NPA) and
the coordinates. It carries no report narrative, no incident number, no report
link, and no description of any person. Categories and place types are derived
from the NIBRS description, so an incident can count in more than one.

Weapon and intimate-partner detail come from the homicide layer only.

Joining neighborhood data to incidents says something about a place, for
example "this area had 1,400 incidents and 62% of its residents are Black". It
says nothing about who committed or was a victim of any incident. Read every
neighborhood-level card that way.

## Incident numbers

The city layer has no incident number, so the incident card cannot show one
unless you supply it. Put a file called `incident_numbers.csv` in the folder
with these columns:

```text
date,location,number,link
2025-12-03,1200 TRYON ST,2025-123456,https://example.org/report
```

`date` and `location` must match the row exactly as it appears in the incidents
data. Matching rows show the number and the link on the card; the rest show
nothing extra.

## Troubleshooting

| What you see | Why, and what to do |
| --- | --- |
| `can't open file ... No such file or directory` | You are in the wrong folder. Run `cd /d "C:\path\to\this\folder"` first. |
| `The directory name is invalid` | The folder path is wrong or the folder does not exist. Check it with `dir`. |
| `SyntaxError: unterminated triple-quoted string literal` | A script was saved cut off. Re-paste the whole file, including its last lines. |
| `No race file found` or `npa_race.csv missing` | Run `python get_race.py` first. |
| `No npa_311.csv or npa_context.csv found` | Run `python fetch_extras.py` first. |
| `dashboard.html not found` | Run `python visualize.py` first. |
| `incidents.csv not found` | Run `python fetch_incidents.py` first. |
| A download seems stuck | The City's server is slow on large tables. `fetch_violent_attr.py` shows a progress bar and saves what it has if you press Ctrl+C. |
| A command ran together with the next one | Run one command per line and press Enter after each. |
| `race card: no printed by extras_overlay.py` | `map_click.py` built from the plain dashboard, so the race card was dropped. Run `race_card.py` first and point `map_click.py` at `dashboard_race.html`. |

## Notes

`visualize.py` reads columns positionally; keep `COLS` in step with the JS.

The race card reads percentages on the 0-100 scale, and treats a value of 1.0
or below as a fraction.

The overlays find their insertion points by exact text in `dashboard.html`. If
you change the page template in `visualize.py`, check that the markers still
exist: the closing `</div>` before `<footer>`, the `try { init();` block, and
the `catch (e) { showError` line inside `draw()`.

`dashboard.html` is about 16 MB; the browser parses the incident array before
the first chart appears.

The 311 download sends 27 small grouped requests instead of downloading
millions of rows, because the server does not page grouped queries reliably.

## Data sources

CMPD incidents, homicide and violent crime layers: City of Charlotte ArcGIS
services (`CMPD/CMPDIncidents`, `ODP/CMPD_Homicide`, `ODP/ViolentCrimeData`,
`ODP/ViolentCrimeAttribute`).

311 service requests: `ODP/ServiceRequests311`.

Race, income, housing and other neighborhood variables: Charlotte-Mecklenburg
Quality of Life Explorer, `QOL/Quality_of_Life_Latest_Profile_Data`.
