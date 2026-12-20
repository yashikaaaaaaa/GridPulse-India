
from pathlib import Path
import pandas as pd

# 1. Locate and load the original dataset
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

print("=" * 65)
print("GRIDPULSE INDIA - RECORD CLASSIFICATION")
print("=" * 65)

print(f"\nTotal records: {len(df)}")
print(f"Total columns: {len(df.columns)}")


# 2. Check required columns
required_columns = [
    "Sector Category",
    "Category",
    "Regions",
    "State",
    "Stations"
]

missing_columns = [
    col for col in required_columns
    if col not in df.columns
]

if missing_columns:
    raise ValueError(f"Missing columns: {missing_columns}")


# 3. Sector category distribution
print("\n\n1. SECTOR CATEGORY DISTRIBUTION")
print("-" * 65)

print(df["Sector Category"].value_counts(dropna=False).to_string())


# 4. Category distribution
print("\n\n2. CATEGORY DISTRIBUTION")
print("-" * 65)

print(df["Category"].value_counts(dropna=False).to_string())


# 5. Sector and category combinations
print("\n\n3. SECTOR AND CATEGORY COMBINATIONS")
print("-" * 65)

combinations = (
    df.groupby(
        ["Sector Category", "Category"],
        dropna=False
    )
    .size()
    .reset_index(name="Record Count")
    .sort_values("Record Count", ascending=False)
)

print(combinations.to_string(index=False))


# 6. Identify summary records
total_mask = (
    df["Category"]
    .astype("string")
    .str.strip()
    .str.casefold()
    .eq("total")
    .fillna(False)
)

summary_records = df[total_mask]
other_records = df[~total_mask]

print("\n\n4. PRELIMINARY RECORD CLASSIFICATION")
print("-" * 65)

print(f"Summary records (Category = Total): {len(summary_records)}")
print(f"Other records: {len(other_records)}")


# 7. Display summary record examples
display_columns = [
    "Regions",
    "State",
    "Sector Category",
    "Category",
    "Stations"
]

print("\n\n5. EXAMPLES OF SUMMARY RECORDS")
print("-" * 65)

print(
    summary_records[display_columns]
    .head(25)
    .to_string(index=False)
)


# 8. Display other record examples
print("\n\n6. EXAMPLES OF OTHER RECORDS")
print("-" * 65)

print(
    other_records[display_columns]
    .head(20)
    .to_string(index=False)
)


# 9. Inspect missing State values
missing_state = df[df["State"].isna()]

print("\n\n7. RECORDS WITH MISSING STATE")
print("-" * 65)

print(f"Number of records: {len(missing_state)}")

if not missing_state.empty:
    print(
        missing_state[display_columns]
        .to_string(index=False)
    )


# 10. Inspect missing Station values
missing_station = df[df["Stations"].isna()]

print("\n\n8. RECORDS WITH MISSING STATION")
print("-" * 65)

print(f"Number of records: {len(missing_station)}")

print(
    missing_station[display_columns]
    .head(20)
    .to_string(index=False)
)


# 11. Final summary
print("\n\n9. FINAL SUMMARY")
print("-" * 65)

print(f"Total records: {len(df)}")
print(f"Summary records: {len(summary_records)}")
print(f"Other records: {len(other_records)}")
print(f"Missing State records: {len(missing_state)}")
print(f"Missing Station records: {len(missing_station)}")

print("\nClassification inspection completed.")
print("Original dataset has NOT been modified.")
