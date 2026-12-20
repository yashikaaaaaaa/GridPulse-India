
import json
from pathlib import Path

import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error


# ============================================================
# 1. PROJECT PATHS AND CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

DATA_FILE = (
    ROOT / "data" / "processed"
    / "npp_daily_generation_timeseries.csv"
)

REPORT_DIR = ROOT / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

RESULT_FILE = REPORT_DIR / "forecast_results.json"
FORECAST_CSV = REPORT_DIR / "forecast_next_7_days.csv"

TARGET = "national_total_mu"
FORECAST_HORIZON = 7
TEST_FRACTION = 0.20

FEATURE_LAGS = [1, 2, 3, 7, 14]


# ============================================================
# 2. LOAD AND VALIDATE HISTORICAL DATA
# ============================================================

def load_data():

    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Historical dataset not found: {DATA_FILE}"
        )

    df = pd.read_csv(DATA_FILE)

    required = ["reporting_date", TARGET]

    for column in required:
        if column not in df.columns:
            raise ValueError(
                f"Required column missing: {column}"
            )

    df["reporting_date"] = pd.to_datetime(
        df["reporting_date"],
        errors="coerce"
    )

    df[TARGET] = pd.to_numeric(
        df[TARGET],
        errors="coerce"
    )

    df = df.dropna(
        subset=["reporting_date", TARGET]
    )

    df = df.sort_values("reporting_date")

    if df["reporting_date"].duplicated().any():
        raise ValueError(
            "Duplicate reporting dates found."
        )

    if (df[TARGET] <= 0).any():
        raise ValueError(
            "National generation contains zero or negative values."
        )

    df = df.set_index("reporting_date")

    # Require continuous daily observations.
    expected_dates = pd.date_range(
        start=df.index.min(),
        end=df.index.max(),
        freq="D"
    )

    missing_dates = expected_dates.difference(df.index)

    if len(missing_dates) > 0:
        raise ValueError(
            f"Missing calendar dates: "
            f"{[d.strftime('%Y-%m-%d') for d in missing_dates]}"
        )

    print("\nHISTORICAL DATA VALIDATION")
    print("-" * 55)
    print("Observations:", len(df))
    print("Start date:", df.index.min().date())
    print("End date:", df.index.max().date())
    print("Missing dates:", len(missing_dates))
    print("Target:", TARGET)
    print("Unit: MU")

    return df[TARGET].astype(float)


# ============================================================
# 3. FEATURE ENGINEERING
# ============================================================

def create_features(series):

    records = []

    for current_date in series.index:

        row = {}

        for lag in FEATURE_LAGS:
            previous_date = (
                current_date - pd.Timedelta(days=lag)
            )

            row[f"lag_{lag}"] = (
                series.loc[previous_date]
                if previous_date in series.index
                else np.nan
            )

        previous_7_days = pd.date_range(
            end=current_date - pd.Timedelta(days=1),
            periods=7,
            freq="D"
        )

        previous_14_days = pd.date_range(
            end=current_date - pd.Timedelta(days=1),
            periods=14,
            freq="D"
        )

        row["rolling_mean_7"] = (
            series.reindex(previous_7_days).mean()
        )

        row["rolling_mean_14"] = (
            series.reindex(previous_14_days).mean()
        )

        day_of_week = current_date.day_of_week
        day_of_year = current_date.day_of_year

        row["day_of_week_sin"] = np.sin(
            2 * np.pi * day_of_week / 7
        )

        row["day_of_week_cos"] = np.cos(
            2 * np.pi * day_of_week / 7
        )

        row["day_of_year_sin"] = np.sin(
            2 * np.pi * day_of_year / 365.25
        )

        row["day_of_year_cos"] = np.cos(
            2 * np.pi * day_of_year / 365.25
        )

        records.append(row)

    features = pd.DataFrame(
        records,
        index=series.index
    )

    return features


# ============================================================
# 4. METRIC CALCULATION
# ============================================================

def calculate_metrics(actual, predicted):

    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)

    mae = mean_absolute_error(
        actual,
        predicted
    )

    rmse = np.sqrt(
        mean_squared_error(actual, predicted)
    )

    mape = np.mean(
        np.abs((actual - predicted) / actual)
    ) * 100

    return {
        "mae_mu": round(float(mae), 4),
        "rmse_mu": round(float(rmse), 4),
        "mape_percent": round(float(mape), 4)
    }


# ============================================================
# 5. CHRONOLOGICAL TRAIN-TEST SPLIT
# ============================================================

def prepare_training_data(series):

    features = create_features(series)

    dataset = features.copy()

    dataset["target"] = series

    dataset = dataset.dropna()

    if len(dataset) < 30:
        raise ValueError(
            "Insufficient observations after feature engineering."
        )

    # Split by date, never randomly.
    split_position = int(
        len(series) * (1 - TEST_FRACTION)
    )

    split_date = series.index[split_position]

    train = dataset[
        dataset.index < split_date
    ]

    test = dataset[
        dataset.index >= split_date
    ]

    if len(train) < 20 or len(test) < 5:
        raise ValueError(
            "Not enough training or testing observations."
        )

    X_train = train.drop(columns=["target"])
    y_train = train["target"]

    X_test = test.drop(columns=["target"])
    y_test = test["target"]

    print("\nCHRONOLOGICAL SPLIT")
    print("-" * 55)
    print("Training observations:", len(train))
    print("Testing observations:", len(test))
    print("Test starts:", split_date.date())

    return (
        X_train,
        y_train,
        X_test,
        y_test,
        test.index
    )


# ============================================================
# 6. TRAIN AND EVALUATE MODELS
# ============================================================

def train_models(series):

    (
        X_train,
        y_train,
        X_test,
        y_test,
        test_dates
    ) = prepare_training_data(series)

    models = {
        "Linear Regression": LinearRegression(),

        "Random Forest": RandomForestRegressor(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1
        )
    }

    results = {}
    predictions = {}

    # Seasonal naive baseline.
    seasonal_prediction = X_test["lag_7"].values

    predictions["Seasonal Naive"] = (
        seasonal_prediction
    )

    results["Seasonal Naive"] = calculate_metrics(
        y_test,
        seasonal_prediction
    )

    # Machine learning models.
    for name, model in models.items():

        print(f"\nTraining {name}...")

        model.fit(X_train, y_train)

        predicted = model.predict(X_test)

        predictions[name] = predicted

        results[name] = calculate_metrics(
            y_test,
            predicted
        )

    print("\nMODEL EVALUATION RESULTS")
    print("=" * 65)

    for name, metrics in results.items():

        print(f"\n{name}")

        for metric, value in metrics.items():
            print(f"  {metric}: {value}")

    # Select model with the lowest test MAE.
    best_name = min(
        results,
        key=lambda name: results[name]["mae_mu"]
    )

    print("\nBest model:", best_name)

    return (
        results,
        best_name,
        models,
        test_dates,
        y_test,
        predictions
    )


# ============================================================
# 7. RECURSIVE SEVEN-DAY FORECAST
# ============================================================

def forecast_future(
    series,
    best_name,
    models,
    feature_columns
):

    forecast_series = series.copy()

    forecast_rows = []

    last_date = forecast_series.index.max()

    model = models.get(best_name)

    for step in range(1, FORECAST_HORIZON + 1):

        forecast_date = (
            last_date + pd.Timedelta(days=step)
        )

        # Build features using actual history and
        # previously predicted future values.
        extended_features = create_features(
            forecast_series
        )

        row = {}

        for lag in FEATURE_LAGS:

            previous_date = (
                forecast_date - pd.Timedelta(days=lag)
            )

            row[f"lag_{lag}"] = (
                forecast_series.loc[previous_date]
                if previous_date in forecast_series.index
                else np.nan
            )

        previous_7_days = pd.date_range(
            end=forecast_date - pd.Timedelta(days=1),
            periods=7,
            freq="D"
        )

        previous_14_days = pd.date_range(
            end=forecast_date - pd.Timedelta(days=1),
            periods=14,
            freq="D"
        )

        row["rolling_mean_7"] = (
            forecast_series.reindex(
                previous_7_days
            ).mean()
        )

        row["rolling_mean_14"] = (
            forecast_series.reindex(
                previous_14_days
            ).mean()
        )

        day_of_week = forecast_date.day_of_week
        day_of_year = forecast_date.day_of_year

        row["day_of_week_sin"] = np.sin(
            2 * np.pi * day_of_week / 7
        )

        row["day_of_week_cos"] = np.cos(
            2 * np.pi * day_of_week / 7
        )

        row["day_of_year_sin"] = np.sin(
            2 * np.pi * day_of_year / 365.25
        )

        row["day_of_year_cos"] = np.cos(
            2 * np.pi * day_of_year / 365.25
        )

        X_future = pd.DataFrame(
            [row],
            columns=feature_columns
        )

        if best_name == "Seasonal Naive":
            predicted = float(row["lag_7"])
        else:
            predicted = float(
                model.predict(X_future)[0]
            )

        forecast_series.loc[forecast_date] = predicted

        forecast_rows.append({
            "reporting_date": forecast_date.strftime(
                "%Y-%m-%d"
            ),
            "predicted_national_generation_mu": round(
                predicted, 2
            ),
            "forecast_step": step
        })

    return forecast_rows


# ============================================================
# 8. SAVE RESULTS FOR GRIDPULSE
# ============================================================

def save_results(
    series,
    results,
    best_name,
    models,
    test_dates,
    y_test,
    predictions,
    X_train
):

    feature_columns = list(X_train.columns)

    forecast_rows = forecast_future(
        series,
        best_name,
        models,
        feature_columns
    )

    test_predictions = []

    for name, values in predictions.items():

        for date, actual, predicted in zip(
            test_dates,
            y_test.values,
            values
        ):

            test_predictions.append({
                "model": name,
                "reporting_date": date.strftime(
                    "%Y-%m-%d"
                ),
                "actual_mu": round(float(actual), 2),
                "predicted_mu": round(float(predicted), 2)
            })

    pd.DataFrame(forecast_rows).to_csv(
        FORECAST_CSV,
        index=False
    )

    payload = {
        "project": "GridPulse India",

        "experiment": "NPP National Daily Generation Forecast",

        "status": "completed",

        "data_source": "National Power Portal (NPP)",

        "target": TARGET,

        "unit": "MU",

        "historical_data": {
            "observations": int(len(series)),
            "start_date": series.index.min().strftime(
                "%Y-%m-%d"
            ),
            "end_date": series.index.max().strftime(
                "%Y-%m-%d"
            )
        },

        "evaluation": {
            "method": "Chronological holdout",
            "test_fraction": TEST_FRACTION,
            "test_observations": int(len(test_dates)),
            "test_start_date": test_dates.min().strftime(
                "%Y-%m-%d"
            ),
            "test_end_date": test_dates.max().strftime(
                "%Y-%m-%d"
            ),
            "metrics": results,
            "test_predictions": test_predictions
        },

        "best_model": best_name,

        "forecast_horizon_days": FORECAST_HORIZON,

        "forecast": forecast_rows,

        "limitations": [
            "The historical dataset contains 90 daily observations.",
            "The source contains published reports, not live grid telemetry.",
            "Evaluation uses one-day-ahead predictions with previously observed actual values.",
            "Future predictions are recursive, so forecast errors may accumulate.",
            "Only national generation is forecast in this experiment.",
            "The experiment does not include weather, holidays, or real-time demand.",
            "Results should be treated as experimental estimates, not operational grid predictions."
        ]
    }

    with open(
        RESULT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            payload,
            file,
            indent=4
        )

    print("\n" + "=" * 65)
    print("GRIDPULSE FORECASTING EXPERIMENT COMPLETED")
    print("=" * 65)

    print("Best model:", best_name)

    print("\nNEXT SEVEN DAYS")

    for item in forecast_rows:
        print(
            item["reporting_date"],
            "->",
            item["predicted_national_generation_mu"],
            "MU"
        )

    print("\nSaved files:")
    print(RESULT_FILE)
    print(FORECAST_CSV)


# ============================================================
# 9. MAIN
# ============================================================

def main():

    print("=" * 65)
    print("GRIDPULSE INDIA - TIME SERIES FORECASTING")
    print("=" * 65)

    series = load_data()

    (
        results,
        best_name,
        models,
        test_dates,
        y_test,
        predictions
    ) = train_models(series)

    # Train the selected ML model again on all
    # available historical observations.
    features = create_features(series)

    full_dataset = features.copy()
    full_dataset["target"] = series

    full_dataset = full_dataset.dropna()

    X_full = full_dataset.drop(
        columns=["target"]
    )

    y_full = full_dataset["target"]

    if best_name in models:
        models[best_name].fit(
            X_full,
            y_full
        )

    save_results(
        series,
        results,
        best_name,
        models,
        test_dates,
        y_test,
        predictions,
        X_full
    )


if __name__ == "__main__":
    main()
