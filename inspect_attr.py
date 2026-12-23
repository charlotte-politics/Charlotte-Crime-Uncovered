import pandas as pd

df = pd.read_csv("npa_violent_attr.csv", low_memory=False)
print("rows:", len(df))
print("years:", df["CALENDAR_YEAR"].min(), "to", df["CALENDAR_YEAR"].max())

print("\nROW_TYPE -> number of distinct geographies")
print(df.groupby("ROW_TYPE")["GEOGRAPHY"].nunique().to_string())

print("\nOFFENSE_DESCRIPTION values")
print(df["OFFENSE_DESCRIPTION"].value_counts().head(15).to_string())

print("\nATTRIBUTE -> distinct values")
for attr, g in df.groupby("ATTRIBUTE"):
    vals = g["ATTRIBUTE_VALUE"].astype(str).unique()
    print(f"  {attr}: {len(vals)} values, e.g. {list(vals[:8])}")

print("\nSample rows")
print(df.sample(8, random_state=1).to_string(index=False))
