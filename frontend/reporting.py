from __future__ import annotations

from datetime import date

import pandas as pd


def filter_daily_date_range(
    frame: pd.DataFrame,
    date_column: str,
    start: date,
    end: date,
) -> pd.DataFrame:
    if frame.empty or date_column not in frame.columns:
        return frame.iloc[0:0].copy()

    start, end = min(start, end), max(start, end)
    dates = pd.to_datetime(frame[date_column], errors="coerce").dt.date
    return frame.loc[dates.between(start, end)].copy()


def available_week_ranges(
    frame: pd.DataFrame,
    date_column: str,
) -> list[tuple[str, date, date]]:
    if frame.empty or date_column not in frame.columns:
        return []

    dates = pd.to_datetime(frame[date_column], errors="coerce").dropna().dt.normalize()
    weeks = dates.dt.to_period("W-SUN").drop_duplicates().sort_values()
    return [
        (
            f"{week.start_time:%d %b} - {week.end_time:%d %b %Y}",
            week.start_time.date(),
            week.end_time.date(),
        )
        for week in weeks
    ]


def weekly_fuel_generation(
    frame: pd.DataFrame,
    start: date,
    end: date,
) -> pd.DataFrame:
    week = filter_daily_date_range(frame, "reporting_date", start, end)
    if "record_type" in week.columns:
        week = week[week["record_type"].isin(["fuel_category", "import_category"])]

    category_column = "fuel_category" if "fuel_category" in week.columns else "fuel_group"
    if category_column not in week.columns or "today_actual_mu" not in week.columns:
        return pd.DataFrame(columns=["fuel_category", "today_actual_mu"])

    week["today_actual_mu"] = pd.to_numeric(week["today_actual_mu"], errors="coerce")
    week = week.dropna(subset=["today_actual_mu"])
    week = week[week["today_actual_mu"] >= 0]
    return (
        week.groupby(category_column, as_index=False)["today_actual_mu"]
        .sum()
        .rename(columns={category_column: "fuel_category"})
    )
