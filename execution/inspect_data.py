
from pathlib import Path
import pandas as pd


# ==========================================
# GRIDPULSE INDIA - DATASET INSPECTION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_FILE = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "power_generation_jan_2024.xlsx"
)


def inspect_dataset():

    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_FILE}"
        )

    workbook = pd.ExcelFile(DATA_FILE)

    print("\nGRIDPULSE INDIA - DATASET INSPECTION")
    print("=" * 60)

    print("\nAvailable sheets:")
    print(workbook.sheet_names)

    for sheet in workbook.sheet_names:

        df = pd.read_excel(
            DATA_FILE,
            sheet_name=sheet
        )

        print(f"\nSHEET: {sheet}")
        print("=" * 60)

        # 1. Dataset dimensions
        print("\n1. DATASET DIMENSIONS")
        print(f"Rows: {df.shape[0]}")
        print(f"Columns: {df.shape[1]}")

        # 2. Column names and data types
        print("\n2. COLUMN INFORMATION")
        print(df.dtypes.to_string())

        # 3. First five records
        print("\n3. FIRST FIVE RECORDS")
        print(df.head().to_string(index=False))

        # 4. Missing values
        print("\n4. MISSING VALUES")
        missing = df.isnull().sum()
        print(missing.to_string())

        print(
            f"\nTotal missing cells: {df.isnull().sum().sum()}"
        )

        # 5. Duplicate records
        print("\n5. DUPLICATE RECORDS")
        print(f"Duplicate rows: {df.duplicated().sum()}")

        # 6. Sector category distribution
        print("\n6. SECTOR CATEGORY DISTRIBUTION")

        if "Sector Category" in df.columns:
            print(
                df["Sector Category"]
                .value_counts(dropna=False)
                .to_string()
            )

        # 7. Generation category distribution
        print("\n7. GENERATION CATEGORY DISTRIBUTION")

        if "Category" in df.columns:
            print(
                df["Category"]
                .value_counts(dropna=False)
                .to_string()
            )

        # 8. Region distribution
        print("\n8. REGION DISTRIBUTION")

        if "Regions" in df.columns:
            print(
                df["Regions"]
                .value_counts(dropna=False)
                .to_string()
            )

        # 9. State distribution
        print("\n9. STATE DISTRIBUTION")

        if "State" in df.columns:
            print(
                df["State"]
                .value_counts(dropna=False)
                .to_string()
            )

        # 10. Rows with missing state
        print("\n10. ROWS WITH MISSING STATE")

        if "State" in df.columns:
            missing_state = df[df["State"].isna()]

            if missing_state.empty:
                print("No missing state records.")
            else:
                print(missing_state.to_string(index=False))

        # 11. Identify total and summary rows
        print("\n11. TOTAL / SUMMARY RECORDS")

        text_columns = [
            "Regions",
            "State",
            "Sector Category",
            "Category",
            "Stations"
        ]

        available_columns = [
            column
            for column in text_columns
            if column in df.columns
        ]

        if available_columns:

            total_mask = (
                df[available_columns]
                .astype("string")
                .apply(
                    lambda column: column.str.contains(
                        r"\btotal\b",
                        case=False,
                        na=False,
                        regex=True
                    )
                )
                .any(axis=1)
            )

            total_rows = df[total_mask]

            print(f"Total/summary rows: {len(total_rows)}")

            if not total_rows.empty:
                print(
                    total_rows[available_columns]
                    .to_string(index=False)
                )

        # 12. Numeric summary
        print("\n12. NUMERICAL SUMMARY")

        print(
            df.describe(include="number")
            .to_string()
        )

        print("\n" + "=" * 60)
        print(f"INSPECTION COMPLETED: {sheet}")
        print("=" * 60)


if __name__ == "__main__":
    inspect_dataset()
