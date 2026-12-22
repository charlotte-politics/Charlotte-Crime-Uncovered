"""Tag incidents with readable categories derived from the NIBRS description.

The CMPD incidents layer carries no weapon or domestic flag, so tags are built
from HIGHEST_NIBRS_DESCRIPTION plus the place fields. Rules live in tags.json
so they can be edited without touching this code.

Run after fetch_incidents.py and before visualize.py.
Writes incidents_tagged.csv.
"""

import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
SRC = HERE / "incidents.csv"
OUT = HERE / "incidents_tagged.csv"
RULES = HERE / "tags.json"

DEFAULT_RULES = {
    "categories": {
        "Violent": [
            "Murder", "Manslaughter", "Rape", "Sexual Assault", "Robbery",
            "Aggravated Assault", "Simple Assault", "Kidnapping", "Intimidation",
            "Human Trafficking", "Arson"
        ],
        "Property": [
            "Burglary", "Larceny", "Theft", "Motor Vehicle Theft", "Shoplifting",
            "Fraud", "Embezzlement", "Extortion", "Forgery", "Counterfeiting",
            "Stolen Property", "Vandalism", "Damage", "Trespass"
        ],
        "Vehicle": [
            "Motor Vehicle Theft", "Theft From Motor Vehicle", "Motor Vehicle"
        ],
        "Drugs": ["Drug", "Narcotic"],
        "Weapons": ["Weapon Law Violations", "Weapons"],
        "Disorder": [
            "Disorderly Conduct", "Drunkenness", "Driving Under the Influence",
            "Liquor", "Curfew", "Vagrancy", "All Other Offenses"
        ],
        "Sex Offenses": [
            "Sex", "Rape", "Prostitution", "Pornography", "Incest"
        ],
        "Family / Domestic": [
            "Family Offenses", "Child", "Neglect", "Abuse", "Domestic"
        ]
    },
    "keywords": {
        "Gun": ["Gun", "Firearm", "Shooting", "Weapon"],
        "Knife": ["Knife", "Cutting"],
        "Vehicle": ["Motor Vehicle", "Vehicle"],
        "Domestic": ["Domestic", "Family", "Child", "Abuse", "Neglect"],
        "Alcohol": ["Liquor", "Drunkenness", "Driving Under the Influence"],
        "Drugs": ["Drug", "Narcotic"],
        "Fraud": ["Fraud", "Forgery", "Counterfeit", "Embezzlement", "Extortion"]
    },
    "place_flags": {
        "Retail": ["Store", "Shop", "Mall", "Retail", "Convenience"],
        "Residence": ["Residence", "Home", "Apartment", "House"],
        "Street": ["Street", "Highway", "Road", "Alley", "Parking"],
        "School": ["School", "College", "University"],
        "Transit": ["Bus", "Transit", "Station", "Airport"]
    }
}


def load_rules():
    if not RULES.exists():
        RULES.write_text(json.dumps(DEFAULT_RULES, indent=2), encoding="utf-8")
        print(f"Wrote default {RULES.name}")
        return DEFAULT_RULES
    return json.loads(RULES.read_text(encoding="utf-8"))


def match_any(text, words):
    t = str(text).upper()
    return any(w.upper() in t for w in words)


def main():
    if not SRC.exists():
        raise SystemExit("incidents.csv not found. Run fetch_incidents.py first.")

    rules = load_rules()
    df = pd.read_csv(SRC, low_memory=False)
    print(f"Loaded {len(df)} incidents")

    desc = df.get("HIGHEST_NIBRS_DESCRIPTION", pd.Series([""] * len(df))).astype(str)
    place = df.get("PLACE_TYPE_DESCRIPTION", pd.Series([""] * len(df))).astype(str)
    loc_type = df.get("LOCATION_TYPE_DESCRIPTION", pd.Series([""] * len(df))).astype(str)

    for cat, words in rules["categories"].items():
        df[f"cat_{cat}"] = desc.map(lambda x, w=words: match_any(x, w))

    for tag, words in rules["keywords"].items():
        df[f"tag_{tag}"] = desc.map(lambda x, w=words: match_any(x, w))

    for flag, words in rules["place_flags"].items():
        df[f"place_{flag}"] = place.map(
            lambda x, w=words: match_any(x, w)
        ) | loc_type.map(lambda x, w=words: match_any(x, w))

    for cat in rules["categories"]:
        n = int(df[f"cat_{cat}"].sum())
        print(f"  {cat:<20} {n:>7}")
    for tag in rules["keywords"]:
        n = int(df[f"tag_{tag}"].sum())
        print(f"  tag {tag:<16} {n:>7}")

    df.to_csv(OUT, index=False)
    print(f"\nWrote {len(df)} rows to {OUT.name}")


if __name__ == "__main__":
    main()
