
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


# ---------------------------------------------------------
# 1. PROJECT PATHS
# ---------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]

DATA_PATH = (
    BASE_DIR
    / "data"
    / "processed"
    / "npp_monthly_generation_plant_candidates.csv"
)

OUTPUT_PATH = (
    BASE_DIR
    / "reports"
    / "generation_model_evaluation.json"
)


# ---------------------------------------------------------
# 2. FEATURE SELECTION
# ---------------------------------------------------------

TARGET = "monthly_actual_generation_gwh"

NUMERIC_FEATURES = [
    "monitored_capacity_mw",
    "annual_target_generation_gwh",
    "monthly_program_generation_gwh",
    "monthly_previous_year_generation_gwh",
]

CATEGORICAL_FEATURES = [
    "region",
    "state",
    "sector",
]

FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES


# ---------------------------------------------------------
# 3. LOAD AND VALIDATE DATA
# ---------------------------------------------------------

def load_data():

    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_PATH}"
        )

    df = pd.read_csv(DATA_PATH)

    required_columns = FEATURES + [TARGET]

    missing_columns = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    # Keep only plant-candidate records.
    if "record_type" in df.columns:
        df = df[df["record_type"] == "plant_candidate"].copy()

    # Convert numerical columns safely.
    for col in NUMERIC_FEATURES + [TARGET]:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    # Target must exist to evaluate a record.
    df = df.dropna(subset=[TARGET]).copy()

    if len(df) < 20:
        raise ValueError(
            "Not enough records for model evaluation."
        )

    # Avoid training on invalid target values.
    if (df[TARGET] < 0).any():
        raise ValueError(
            "Negative generation values detected. "
            "Inspect the source data before training."
        )

    return df


# ---------------------------------------------------------
# 4. PREPROCESSING
# ---------------------------------------------------------

def create_preprocessor():

    numeric_pipeline = Pipeline(
        steps=[
            (
                "imputer",
                SimpleImputer(strategy="median")
            )
        ]
    )

    categorical_pipeline = Pipeline(
        steps=[
            (
                "imputer",
                SimpleImputer(strategy="most_frequent")
            ),
            (
                "encoder",
                OneHotEncoder(handle_unknown="ignore")
            )
        ]
    )

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "numeric",
                numeric_pipeline,
                NUMERIC_FEATURES
            ),
            (
                "categorical",
                categorical_pipeline,
                CATEGORICAL_FEATURES
            ),
        ]
    )

    return preprocessor


# ---------------------------------------------------------
# 5. MODEL DEFINITIONS
# ---------------------------------------------------------

def create_models():

    return {
        "Baseline - Mean Prediction": DummyRegressor(
            strategy="mean"
        ),

        "Linear Regression": LinearRegression(),

        "Random Forest": RandomForestRegressor(
            n_estimators=300,
            max_depth=None,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1
        ),
    }


# ---------------------------------------------------------
# 6. MODEL EVALUATION
# ---------------------------------------------------------

def evaluate_model(
    model_name,
    model,
    X_train,
    X_test,
    y_train,
    y_test
):

    pipeline = Pipeline(
        steps=[
            ("preprocessing", create_preprocessor()),
            ("model", model)
        ]
    )

    pipeline.fit(X_train, y_train)

    predictions = pipeline.predict(X_test)

    mae = mean_absolute_error(
        y_test,
        predictions
    )

    rmse = np.sqrt(
        mean_squared_error(y_test, predictions)
    )

    r2 = r2_score(
        y_test,
        predictions
    )

    return {
        "model": model_name,
        "MAE": round(float(mae), 4),
        "RMSE": round(float(rmse), 4),
        "R2": round(float(r2), 4),
        "pipeline": pipeline
    }


# ---------------------------------------------------------
# 7. MAIN EXECUTION
# ---------------------------------------------------------

def main():

    print("=" * 70)
    print("GRIDPULSE INDIA - GENERATION ML EXPERIMENT")
    print("=" * 70)

    df = load_data()

    print(f"\nDataset records: {len(df)}")
    print(f"Reporting period: {df['reporting_period'].iloc[0]}")
    print(f"Prediction target: {TARGET}")

    X = df[FEATURES]
    y = df[TARGET]

    # Fixed random split for reproducibility.
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        random_state=42
    )

    print(f"\nTraining records: {len(X_train)}")
    print(f"Testing records: {len(X_test)}")

    models = create_models()

    results = []

    for model_name, model in models.items():

        print(f"\nTraining: {model_name}")

        result = evaluate_model(
            model_name,
            model,
            X_train,
            X_test,
            y_train,
            y_test
        )

        print(f"MAE : {result['MAE']}")
        print(f"RMSE: {result['RMSE']}")
        print(f"R2  : {result['R2']}")

        results.append(result)

    # -----------------------------------------------------
    # 8. COMPARE MODELS
    # -----------------------------------------------------

    print("\n" + "=" * 70)
    print("MODEL COMPARISON")
    print("=" * 70)

    comparison = []

    for result in results:

        comparison.append({
            "model": result["model"],
            "MAE": result["MAE"],
            "RMSE": result["RMSE"],
            "R2": result["R2"]
        })

    comparison_df = pd.DataFrame(comparison)

    print(
        comparison_df.to_string(index=False)
    )

    best_model = min(
        comparison,
        key=lambda item: item["RMSE"]
    )

    print("\nBest model by test RMSE:")
    print(best_model["model"])

    # -----------------------------------------------------
    # 9. RANDOM FOREST FEATURE IMPORTANCE
    # -----------------------------------------------------

    rf_result = next(
        item for item in results
        if item["model"] == "Random Forest"
    )

    rf_pipeline = rf_result["pipeline"]

    transformed_features = (
        rf_pipeline
        .named_steps["preprocessing"]
        .get_feature_names_out()
    )

    importances = (
        rf_pipeline
        .named_steps["model"]
        .feature_importances_
    )

    importance_df = pd.DataFrame({
        "feature": transformed_features,
        "importance": importances
    }).sort_values(
        "importance",
        ascending=False
    )

    print("\nTop 10 Random Forest features:")
    print(
        importance_df.head(10).to_string(index=False)
    )

    # -----------------------------------------------------
    # 10. SAVE RESULTS
    # -----------------------------------------------------

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output = {
        "experiment": "Monthly Power Generation Estimation",
        "reporting_period": str(df["reporting_period"].iloc[0]),
        "target": TARGET,
        "features": FEATURES,
        "total_records": len(df),
        "training_records": len(X_train),
        "testing_records": len(X_test),
        "split": "80% training / 20% testing",
        "random_state": 42,
        "metrics": comparison,
        "best_model_by_rmse": best_model["model"],
        "top_random_forest_features": [
            {
                "feature": str(row["feature"]),
                "importance": round(
                    float(row["importance"]), 6
                )
            }
            for _, row in importance_df.head(10).iterrows()
        ],
        "limitations": [
            "Cross-sectional estimation, not future forecasting.",
            "All records belong to one reporting month.",
            "Random split results are not temporal validation.",
            "Plant candidate labels are provisional source classifications."
        ]
    }

    with open(
        OUTPUT_PATH,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            output,
            file,
            indent=4
        )

    print("\nResults saved to:")
    print(OUTPUT_PATH)

    print("\nGENERATION ML EXPERIMENT COMPLETED.")


if __name__ == "__main__":
    main()
