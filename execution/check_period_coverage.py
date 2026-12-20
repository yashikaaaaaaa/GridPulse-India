from pathlib import Path
import pandas as pd

files = [
    "data/processed/npp_monthly_generation_all.csv",
    "data/processed/npp_daily_fuel_generation.csv",
    "data/processed/cea_energy_2026-10.csv",
    "data/processed/generation_classified.csv",
]

period_columns = [
    "reporting_period",
    "reporting_date",
    "reporting_month",
    "month",
    "date",
]

for file in files:
    path = Path(file)

    print("\n" + "=" * 65)
    print("FILE:", file)

    if not path.exists():
        print("NOT FOUND")
        continue

    df = pd.read_csv(path)

    print("Rows:", len(df))
    print("Columns:", df.columns.tolist())

    for column in period_columns:
        if column in df.columns:
            periods = sorted(
                df[column].dropna().astype(str).unique()
            )
            print(f"Period coverage ({column}):", periods[:30])