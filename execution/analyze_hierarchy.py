
from pathlib import Path
import pandas as pd

# --------------------------------------------------
# 1. LOAD ORIGINAL DATASET
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_FILE = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "power_generation_jan_2024.xlsx"
)

if not DATA_FILE.exists():
    raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")

df = pd.read_excel(DATA_FILE)

print("=" * 75)
print("GRIDPULSE INDIA - DATA HIERARCHY ANALYSIS")
print("=" * 75)

print(f"Total records: {len(df)}")


# --------------------------------------------------
# 2. IDENTIFY GENERATION COLUMNS
# --------------------------------------------------

actual_columns = [
    col for col in df.columns
    if "actual" in str(col).lower()
    and "%" not in str(col)
]

for col in actual_columns:
    df[col] = pd.to_numeric(df[col], errors="coerce")

print("\n1. GENERATION COLUMNS IDENTIFIED")
print("-" * 75)

for col in actual_columns:
    print(col)


# --------------------------------------------------
# 3. CATEGORY DISTRIBUTION
# --------------------------------------------------

print("\n2. CATEGORY DISTRIBUTION")
print("-" * 75)

print(
    df["Category"]
    .value_counts(dropna=False)
    .head(30)
    .to_string()
)


# --------------------------------------------------
# 4. STATIONS FIELD DISTRIBUTION
# --------------------------------------------------

print("\n3. STATIONS FIELD DISTRIBUTION")
print("-" * 75)

print(
    df["Stations"]
    .value_counts(dropna=False)
    .head(30)
    .to_string()
)


# --------------------------------------------------
# 5. CATEGORY AND STATIONS RELATIONSHIP
# --------------------------------------------------

print("\n4. CATEGORY AND STATIONS COMBINATIONS")
print("-" * 75)

category_station = (
    df.groupby(
        ["Sector Category", "Category", "Stations"],
        dropna=False
    )
    .size()
    .reset_index(name="Record Count")
    .sort_values("Record Count", ascending=False)
)

print(
    category_station
    .head(40)
    .to_string(index=False)
)


# --------------------------------------------------
# 6. COMPARE MISSING AND NON-MISSING STATIONS
# --------------------------------------------------

print("\n5. STATIONS FIELD COMPLETENESS")
print("-" * 75)

for category_type, mask in [
    ("Category = Total", 
     df["Category"].astype("string").str.strip().str.casefold().eq("total")),
    ("Other categories",
     ~df["Category"].astype("string").str.strip().str.casefold().eq("total").fillna(False))
]:
    subset = df[mask]

    print(f"\n{category_type}")
    print(f"Records: {len(subset)}")
    print(f"Stations present: {subset['Stations'].notna().sum()}")
    print(f"Stations missing: {subset['Stations'].isna().sum()}")


# --------------------------------------------------
# 7. PRELIMINARY ROW GROUPING
# --------------------------------------------------

def classify_record(row):

    category = str(row["Category"]).strip().casefold()
    station = row["Stations"]

    if category == "total":
        return "Aggregate or total record"

    if category in {"nan", "none", ""}:
        return "Category missing - review"

    if pd.notna(station):
        return "Grouped category with station/fuel detail"

    return "Possible plant/entity named in Category"


df_analysis = df.copy()

df_analysis["Preliminary Type"] = df_analysis.apply(
    classify_record,
    axis=1
)

print("\n6. PRELIMINARY ROW TYPE COUNTS")
print("-" * 75)

print(
    df_analysis["Preliminary Type"]
    .value_counts()
    .to_string()
)


# --------------------------------------------------
# 8. COMPARE GENERATION VALUES BY GROUP
# --------------------------------------------------

print("\n7. GENERATION BY SECTOR, CATEGORY AND STATIONS")
print("-" * 75)

if actual_columns:

    grouped = (
        df.groupby(
            ["Sector Category", "Category", "Stations"],
            dropna=False
        )[actual_columns]
        .sum(min_count=1)
        .reset_index()
    )

    grouped = category_station.merge(
        grouped,
        on=["Sector Category", "Category", "Stations"],
        how="left"
    )

    print(
        grouped
        .head(40)
        .to_string(index=False)
    )

else:
    print("No actual generation columns identified.")


# --------------------------------------------------
# 9. EXAMPLES OF POSSIBLE PLANT RECORDS
# --------------------------------------------------

print("\n8. POSSIBLE PLANT/ENTITY RECORDS")
print("-" * 75)

possible_plants = df_analysis[
    df_analysis["Preliminary Type"]
    == "Possible plant/entity named in Category"
]

print(
    possible_plants[
        ["Regions", "State", "Sector Category", "Category", "Stations"]
        + actual_columns[:2]
    ]
    .head(20)
    .to_string(index=False)
)


# --------------------------------------------------
# 10. EXAMPLES OF AGGREGATE RECORDS
# --------------------------------------------------

print("\n9. AGGREGATE RECORD EXAMPLES")
print("-" * 75)

totals = df_analysis[
    df_analysis["Preliminary Type"]
    == "Aggregate or total record"
]

print(
    totals[
        ["Regions", "State", "Sector Category", "Category", "Stations"]
        + actual_columns[:2]
    ]
    .head(25)
    .to_string(index=False)
)


# --------------------------------------------------
# 11. IMPORTANT DATA SAFETY CHECK
# --------------------------------------------------

print("\n10. FINAL DATA SAFETY CHECK")
print("-" * 75)

print(f"Original records: {len(df)}")
print(f"Total records identified: {len(totals)}")
print(f"Possible plant/entity records: {len(possible_plants)}")

print("\nNo records were deleted.")
print("No missing values were filled.")
print("No source data was modified.")
print("\nHierarchy analysis completed.")
