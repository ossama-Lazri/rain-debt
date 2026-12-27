"""Turn the raw files into checked daily and monthly tables.

`rain_mm` is ERA5 rainfall. `rain_power_mm` is NASA POWER rainfall, kept only for
comparison. Temperatures come from NASA POWER.
"""

import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from raindebt import config
from raindebt.config import Area
from raindebt.fetch import (
    ERA5,
    POWER,
    FetchError,
    Source,
    era5_series,
    get_object,
    read_fill_value,
)

POWER_COLUMNS = {
    "PRECTOTCORR": "rain_power_mm",
    "T2M": "t_mean",
    "T2M_MAX": "t_max",
    "T2M_MIN": "t_min",
}
RAIN = ["rain_mm", "rain_power_mm"]
TEMPERATURES = ["t_mean", "t_max", "t_min"]
MONTH_KEY = ["area", "hydro_year", "hydro_month"]

MAX_TEMPERATURE_GAP_DAYS = 3
MIN_VALID_RAIN_SHARE = 0.9

# Daily totals above this are reported for review but never changed.
EXTREME_RAIN_MM = 200

# A NASA POWER storm is unsupported when ERA5 has less than this share of its rain
# over the three days centred on it.
STORM_MM = 50
MIN_SUPPORT_SHARE = 0.2
COMPARISON_PERIODS = {"1982-2019": 1982, "2020-2025": 2020, "2026": 2026}

# ERA5 answers with the centre of a 0.25 degree cell, POWER with the exact point.
COORDINATE_TOLERANCE = {ERA5.name: 0.25, POWER.name: 0.001}

# Problems that make the daily table ambiguous, so processing stops.
STRUCTURAL_CHECKS = ["duplicate_dates", "outside_period"]


class CleanError(Exception):
    """The raw data cannot be turned into reliable tables."""


def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build a JSON object, refusing repeated keys that json would overwrite."""
    result = dict(pairs)
    if len(result) != len(pairs):
        keys = pd.Series([key for key, _ in pairs])
        repeated = keys[keys.duplicated()].unique()
        raise CleanError(f"{len(repeated)} duplicate keys, first: {repeated[0]}")
    return result


def load_payload(source: Source, area: Area, raw_dir: Path) -> dict[str, Any]:
    """Read one raw file."""
    path = source.path(area, raw_dir)
    if not path.exists():
        raise CleanError(f"{path} not found; run 'python -m raindebt fetch' first")
    return json.loads(
        path.read_text(encoding="utf-8"), object_pairs_hook=reject_duplicate_keys
    )


def read_power(payload: dict[str, Any]) -> tuple[pd.DataFrame, float, float]:
    """Return NASA POWER values by day text, then latitude and longitude."""
    values = {
        column: get_object(payload, "properties", "parameter", name)
        for name, column in POWER_COLUMNS.items()
    }
    frame = pd.DataFrame(values).astype(float)
    longitude, latitude = get_object(payload, "geometry")["coordinates"][:2]
    return frame.mask(frame.eq(read_fill_value(payload))), latitude, longitude


def read_era5(payload: dict[str, Any]) -> tuple[pd.DataFrame, float, float]:
    """Return ERA5 rain by day text, then latitude and longitude."""
    frame = era5_series(payload).astype(float).to_frame("rain_mm")
    return frame, payload["latitude"], payload["longitude"]


READERS = {ERA5.name: read_era5, POWER.name: read_power}


def load_area(source: Source, area: Area, raw_dir: Path) -> pd.DataFrame:
    """Load one raw file as daily rows, with missing values as NaN."""
    path = source.path(area, raw_dir)
    try:
        payload = load_payload(source, area, raw_dir)
        frame, latitude, longitude = READERS[source.name](payload)
        dates = pd.to_datetime(frame.index)
        distance = max(abs(latitude - area.latitude), abs(longitude - area.longitude))
    except (CleanError, FetchError, KeyError, TypeError, ValueError) as error:
        raise CleanError(f"{path}: {type(error).__name__}: {error}") from error

    if distance > COORDINATE_TOLERANCE[source.name]:
        raise CleanError(
            f"{path}: file is for {latitude}, {longitude} but config.py has "
            f"{area.latitude}, {area.longitude}; run 'fetch --force'"
        )
    return (
        frame.rename_axis("date")
        .reset_index()
        .assign(area=area.name, date=dates)
        .sort_values("date", ignore_index=True)[["area", "date", *frame.columns]]
    )


def load_source(source: Source, areas: Sequence[Area], raw_dir: Path) -> pd.DataFrame:
    """Load every area of one source into a tidy daily table."""
    return pd.concat(
        [load_area(source, area, raw_dir) for area in areas], ignore_index=True
    )


def check_dates(daily: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Count date problems per area. A missing day is a date with no row at all."""
    in_period = daily["date"].between(pd.Timestamp(start), pd.Timestamp(end))
    duplicate = daily.duplicated(["area", "date"])
    expected_days = len(pd.date_range(start, end))
    return (
        daily.assign(
            usable=in_period & ~duplicate, duplicate=duplicate, outside=~in_period
        )
        .groupby("area", sort=False)
        .agg(
            days=("usable", "sum"),
            duplicate_dates=("duplicate", "sum"),
            outside_period=("outside", "sum"),
        )
        .assign(missing_days=lambda report: expected_days - report["days"])
        .drop(columns="days")
        .reset_index()
    )


def unsupported_storms(daily: pd.DataFrame) -> pd.Series:
    """Flag NASA POWER storms that ERA5 does not show within one day."""
    nearby = daily.groupby("area", sort=False)["rain_mm"].transform(
        lambda rain: rain.rolling(3, center=True, min_periods=1).sum()
    )
    power = daily["rain_power_mm"]
    return power.ge(STORM_MM) & nearby.lt(MIN_SUPPORT_SHARE * power)


def check_values(daily: pd.DataFrame) -> pd.DataFrame:
    """Count missing and suspicious values per area."""
    return (
        daily.assign(
            no_rain=daily["rain_mm"].isna(),
            no_power_rain=daily["rain_power_mm"].isna(),
            no_temperature=daily[TEMPERATURES].isna().any(axis="columns"),
            negative=daily[RAIN].lt(0).any(axis="columns"),
            extreme=daily["rain_mm"].gt(EXTREME_RAIN_MM),
            inverted=daily["t_min"].gt(daily["t_max"]),
            unsupported=unsupported_storms(daily),
        )
        .groupby("area", sort=False)
        .agg(
            missing_rain=("no_rain", "sum"),
            missing_power_rain=("no_power_rain", "sum"),
            missing_temperature=("no_temperature", "sum"),
            negative_rain=("negative", "sum"),
            extreme_rain=("extreme", "sum"),
            t_min_above_t_max=("inverted", "sum"),
            power_unsupported_storms=("unsupported", "sum"),
        )
        .reset_index()
    )


def stop_on_structural_problems(report: pd.DataFrame, source: Source) -> None:
    """Raise an error naming the areas with duplicate or out-of-period dates."""
    failed = report[report[STRUCTURAL_CHECKS].gt(0).any(axis="columns")]
    if not failed.empty:
        table = failed[["area", *STRUCTURAL_CHECKS]].to_string(index=False)
        raise CleanError(f"structural problems in the {source.name} data:\n{table}")


def complete_calendar(
    era5: pd.DataFrame,
    power: pd.DataFrame,
    areas: Sequence[Area],
    start: date,
    end: date,
) -> pd.DataFrame:
    """Join both sources on a full calendar; days without data hold NaN."""
    names = [area.name for area in areas]
    return (
        pd.MultiIndex.from_product(
            [names, pd.date_range(start, end)], names=["area", "date"]
        )
        .to_frame(index=False)
        .merge(era5, how="left", on=["area", "date"], validate="one_to_one")
        .merge(power, how="left", on=["area", "date"], validate="one_to_one")
    )


def fill_short_gaps(series: pd.Series) -> pd.Series:
    """Interpolate gaps of up to 3 days and leave longer gaps untouched.

    `interpolate(limit=3)` alone would also fill the first 3 days of longer gaps.
    """
    missing = series.isna()
    gap_length = missing.groupby((~missing).cumsum()).transform("sum")
    return series.interpolate(limit_area="inside").where(
        ~missing | gap_length.le(MAX_TEMPERATURE_GAP_DAYS)
    )


def clean_values(daily: pd.DataFrame) -> pd.DataFrame:
    """Drop impossible rain values and fill short temperature gaps per area."""
    filled = daily.groupby("area", sort=False)[TEMPERATURES].transform(fill_short_gaps)
    rain = daily[RAIN].where(daily[RAIN].ge(0))
    return daily.assign(**rain, **filled)


def add_hydro_calendar(daily: pd.DataFrame) -> pd.DataFrame:
    """Add the hydrological year (named by its end) and month (1 = September)."""
    month = daily["date"].dt.month
    first = config.HYDRO_YEAR_START_MONTH
    return daily.assign(
        hydro_year=daily["date"].dt.year + month.ge(first).astype(int),
        hydro_month=(month - first) % 12 + 1,
    )


def aggregate_monthly(daily: pd.DataFrame) -> pd.DataFrame:
    """Aggregate to months; rain is NaN when too few days are valid."""
    return (
        daily.assign(month_length=daily["date"].dt.days_in_month)
        .groupby(MONTH_KEY, sort=False)
        .agg(
            rain_mm=("rain_mm", "sum"),
            t_mean=("t_mean", "mean"),
            t_max=("t_max", "mean"),
            t_min=("t_min", "mean"),
            valid_rain_days=("rain_mm", "count"),
            days_in_month=("month_length", "first"),
            rain_power_mm=("rain_power_mm", "sum"),
            valid_power_days=("rain_power_mm", "count"),
        )
        .reset_index()
        .assign(
            rain_mm=lambda m: m["rain_mm"].where(
                m["valid_rain_days"] >= MIN_VALID_RAIN_SHARE * m["days_in_month"]
            ),
            rain_power_mm=lambda m: m["rain_power_mm"].where(
                m["valid_power_days"] >= MIN_VALID_RAIN_SHARE * m["days_in_month"]
            ),
        )
        .drop(columns="valid_power_days")
    )


def verify_monthly(monthly: pd.DataFrame, areas: int, years: int) -> None:
    """Check the number of rows and that each area and month appears once."""
    expected = areas * years * 12
    if len(monthly) != expected:
        raise CleanError(f"expected {expected} monthly rows, got {len(monthly)}")
    duplicates = int(monthly.duplicated(MONTH_KEY).sum())
    if duplicates:
        raise CleanError(f"{duplicates} duplicate area and month keys")


def add_cleaning_counts(
    report: pd.DataFrame,
    before: pd.DataFrame,
    after: pd.DataFrame,
    monthly: pd.DataFrame,
) -> pd.DataFrame:
    """Add the filled temperature values and rejected months to the report."""
    filled = (
        (before[TEMPERATURES].isna() & after[TEMPERATURES].notna())
        .sum(axis="columns")
        .groupby(before["area"])
        .sum()
        .rename("temperatures_filled")
    )
    rejected = (
        monthly["rain_mm"]
        .isna()
        .groupby(monthly["area"])
        .sum()
        .rename("incomplete_months")
    )
    return report.merge(filled, on="area", validate="one_to_one").merge(
        rejected, on="area", validate="one_to_one"
    )


def comparison_period(hydro_year: pd.Series) -> pd.Series:
    """Label each year with its comparison period."""
    edges = [*COMPARISON_PERIODS.values(), config.STUDY_YEARS.stop]
    labels = list(COMPARISON_PERIODS)
    return pd.cut(hydro_year, edges, right=False, labels=labels).astype(str)


def compare_rain_sources(daily: pd.DataFrame, monthly: pd.DataFrame) -> pd.DataFrame:
    """Compare NASA POWER rain with ERA5 per area and period."""
    key = ["area", "period"]
    storms = (
        daily.assign(
            period=comparison_period(daily["hydro_year"]),
            storm=daily["rain_power_mm"].ge(STORM_MM),
            unsupported=unsupported_storms(daily),
        )
        .groupby(key, sort=False)
        .agg(
            power_storms=("storm", "sum"),
            unsupported_storms=("unsupported", "sum"),
        )
    )
    correlation = (
        monthly.assign(period=comparison_period(monthly["hydro_year"]))
        .groupby(key, sort=False)[RAIN]
        .apply(lambda rain: rain["rain_mm"].corr(rain["rain_power_mm"]))
        .rename("monthly_correlation")
    )
    return storms.merge(correlation, on=key, validate="one_to_one").reset_index()


def summarise_climate(monthly: pd.DataFrame) -> pd.DataFrame:
    """Describe annual rain and temperature per area, using complete years only."""
    return (
        monthly.groupby(["area", "hydro_year"], sort=False)
        .agg(
            rain=("rain_mm", lambda rain: rain.sum(min_count=12)),
            temperature=("t_mean", "mean"),
        )
        .groupby("area", sort=False)
        .agg(
            mean_rain=("rain", "mean"),
            driest_year=("rain", "min"),
            wettest_year=("rain", "max"),
            mean_temp=("temperature", "mean"),
        )
        .round(1)
        .reset_index()
    )


def print_summary(
    daily: pd.DataFrame,
    monthly: pd.DataFrame,
    report: pd.DataFrame,
    comparison: pd.DataFrame,
) -> None:
    """Print table sizes, quality counts and plausibility checks."""
    print(f"Daily rows:   {len(daily):,}")
    print(f"Monthly rows: {len(monthly):,} (as expected, all keys unique)")

    print("\nQuality checks (rain is ERA5 unless the name says power)")
    print(report.set_index("area").T.to_string())

    incomplete = monthly[monthly["rain_mm"].isna()]
    print(f"\nMonths without a rain total: {len(incomplete)}")
    if not incomplete.empty:
        columns = [*MONTH_KEY, "valid_rain_days", "days_in_month"]
        print(incomplete[columns].to_string(index=False))

    extreme = daily.loc[daily["rain_mm"].gt(EXTREME_RAIN_MM)]
    print(f"\nDays above {EXTREME_RAIN_MM} mm, kept unchanged: {len(extreme)}")
    if not extreme.empty:
        print(extreme[["area", "date", "rain_mm"]].to_string(index=False))

    print(f"\nNASA POWER rain compared with ERA5 (storm = {STORM_MM} mm or more a day)")
    totals = comparison.groupby("period", sort=False).agg(
        power_storms=("power_storms", "sum"),
        unsupported_storms=("unsupported_storms", "sum"),
        median_correlation=("monthly_correlation", "median"),
        lowest_correlation=("monthly_correlation", "min"),
    )
    print(totals.round(2).to_string())

    print("\nPlausibility check (mm per hydrological year, degrees C)")
    print(summarise_climate(monthly).to_string(index=False))


def save_tables(
    daily: pd.DataFrame, tables: dict[str, pd.DataFrame], folder: Path
) -> None:
    """Write the compressed daily table and the smaller CSV files."""
    folder.mkdir(parents=True, exist_ok=True)
    options: dict[str, Any] = {"index": False, "float_format": "%.3f"}
    # A fixed timestamp keeps the compressed file identical between runs.
    gzip = {"method": "gzip", "mtime": 0}
    daily.to_csv(folder / "daily.csv.gz", compression=gzip, **options)
    for name, table in tables.items():
        table.to_csv(folder / f"{name}.csv", **options)


def load_checked(
    source: Source, areas: Sequence[Area], raw_dir: Path, start: date, end: date
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load one source and stop if its dates are unusable."""
    daily = load_source(source, areas, raw_dir)
    dates = check_dates(daily, start, end)
    stop_on_structural_problems(dates, source)
    return daily, dates


def run_clean() -> None:
    """Load, check, clean, aggregate and save the study data."""
    areas, start, end = config.AREAS, config.STUDY_START, config.STUDY_END

    era5, era5_dates = load_checked(ERA5, areas, config.RAW_DIR, start, end)
    power, power_dates = load_checked(POWER, areas, config.RAW_DIR, start, end)

    complete = complete_calendar(era5, power, areas, start, end)
    daily = complete.pipe(clean_values).pipe(add_hydro_calendar)
    monthly = aggregate_monthly(daily)
    verify_monthly(monthly, len(areas), len(config.STUDY_YEARS))

    report = era5_dates.merge(
        power_dates, on="area", suffixes=("_era5", "_power"), validate="one_to_one"
    ).merge(check_values(complete), on="area", validate="one_to_one")
    report = add_cleaning_counts(report, complete, daily, monthly)
    comparison = compare_rain_sources(daily, monthly)

    tables = {
        "monthly": monthly,
        "quality_report": report,
        "rain_source_comparison": comparison,
    }
    save_tables(daily, tables, config.PROCESSED_DIR)
    print_summary(daily, monthly, report, comparison)
    print(f"\nSaved to {config.PROCESSED_DIR}")
