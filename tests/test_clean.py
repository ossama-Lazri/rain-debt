"""Tests du nettoyage et des totaux, sur de petites données fictives."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from raindebt import clean, config
from raindebt.fetch import ERA5, POWER

AREA = config.AREAS[0]
START, END = date(2020, 9, 1), date(2020, 9, 30)


def make_daily(start: date = START, end: date = END, **columns: Any) -> pd.DataFrame:
    """Créer des jours valides pour une zone, avec des colonnes modifiables."""
    values = {
        "rain_mm": 1.0,
        "rain_power_mm": 1.0,
        "t_mean": 20.0,
        "t_max": 25.0,
        "t_min": 15.0,
    }
    return pd.DataFrame(
        {"area": AREA.name, "date": pd.date_range(start, end)} | values | columns
    )


def write_power(
    folder: Path, rain: dict[str, float], fill_value: float = -999.0
) -> Path:
    """Écrire un fichier NASA POWER où toutes les températures valent 20."""
    parameter = {name: dict.fromkeys(rain, 20.0) for name in clean.POWER_COLUMNS}
    payload = {
        "geometry": {"coordinates": [AREA.longitude, AREA.latitude, 10.0]},
        "properties": {"parameter": parameter | {"PRECTOTCORR": rain}},
        "header": {"fill_value": fill_value},
    }
    path = POWER.path(AREA, folder)
    path.write_text(json.dumps(payload))
    return path


def write_era5(folder: Path, rain: dict[str, float | None]) -> Path:
    """Écrire un fichier ERA5."""
    payload = {
        "latitude": AREA.latitude + 0.1,
        "longitude": AREA.longitude - 0.1,
        "daily": {"time": list(rain), "precipitation_sum": list(rain.values())},
    }
    path = ERA5.path(AREA, folder)
    path.parent.mkdir()
    path.write_text(json.dumps(payload))
    return path


def test_hydro_year_changes_on_1_september() -> None:
    result = clean.add_hydro_calendar(make_daily(date(2020, 8, 31), date(2020, 9, 1)))
    assert result["hydro_year"].tolist() == [2020, 2021]
    assert result["hydro_month"].tolist() == [12, 1]


def test_january_belongs_to_the_year_in_progress() -> None:
    result = clean.add_hydro_calendar(make_daily(date(2020, 12, 31), date(2021, 1, 1)))
    assert result["hydro_year"].tolist() == [2021, 2021]
    assert result["hydro_month"].tolist() == [4, 5]


@pytest.mark.parametrize("marker", [-999.0, -99.0])
def test_missing_marker_becomes_nan(tmp_path: Path, marker: float) -> None:
    write_power(tmp_path, {"20200901": 2.5, "20200902": marker}, fill_value=marker)
    rain = clean.load_area(POWER, AREA, tmp_path)["rain_power_mm"]
    np.testing.assert_array_equal(rain, [2.5, np.nan])


def test_era5_null_becomes_nan(tmp_path: Path) -> None:
    write_era5(tmp_path, {"2020-09-01": 2.5, "2020-09-02": None})
    rain = clean.load_area(ERA5, AREA, tmp_path)["rain_mm"]
    np.testing.assert_array_equal(rain, [2.5, np.nan])


def test_duplicate_era5_date_is_detected(tmp_path: Path) -> None:
    path = write_era5(tmp_path, {"2020-09-01": 1.0, "2020-09-02": 2.0})
    path.write_text(path.read_text().replace("2020-09-02", "2020-09-01"))
    report = clean.check_dates(clean.load_area(ERA5, AREA, tmp_path), START, END)
    assert report["duplicate_dates"].item() == 1


def test_era5_and_power_rain_are_not_mixed_up() -> None:
    era5 = make_daily(rain_mm=2.0)[["area", "date", "rain_mm"]]
    power = make_daily(rain_power_mm=9.0).drop(columns="rain_mm")
    complete = clean.complete_calendar(era5, power, [AREA], START, END)
    month = clean.aggregate_monthly(clean.add_hydro_calendar(complete)).iloc[0]
    assert month["rain_mm"] == 60.0
    assert month["rain_power_mm"] == 270.0


def test_only_storms_absent_from_era5_are_unsupported() -> None:
    power, era5 = np.zeros(30), np.zeros(30)
    power[[5, 15, 25]] = [60.0, 60.0, 40.0]
    era5[16] = 30.0
    flags = clean.unsupported_storms(make_daily(rain_mm=era5, rain_power_mm=power))
    assert np.flatnonzero(flags).tolist() == [5]


def test_comparison_periods_split_at_2020_and_2026() -> None:
    years = pd.Series([1982, 2019, 2020, 2025, 2026])
    assert clean.comparison_period(years).tolist() == [
        "1982-2019",
        "1982-2019",
        "2020-2025",
        "2020-2025",
        "2026",
    ]


def test_rain_is_never_filled() -> None:
    rain = np.ones(30)
    rain[10] = np.nan
    result = clean.clean_values(make_daily(rain_mm=rain, rain_power_mm=rain))
    np.testing.assert_array_equal(result["rain_mm"], rain)
    np.testing.assert_array_equal(result["rain_power_mm"], rain)


def test_only_temperature_gaps_up_to_3_days_are_filled() -> None:
    expected = np.arange(30.0)
    expected[10:14] = np.nan
    expected[[0, 29]] = np.nan
    given = expected.copy()
    given[3:6] = np.nan
    result = clean.clean_values(make_daily(t_mean=given))
    np.testing.assert_allclose(result["t_mean"], expected)


def test_temperature_is_not_filled_across_areas() -> None:
    first = make_daily(t_mean=[*[10.0] * 29, np.nan])
    second = make_daily(t_mean=[np.nan, *[30.0] * 29]).assign(area="Other")
    result = clean.clean_values(pd.concat([first, second], ignore_index=True))
    assert result["t_mean"].isna().sum() == 2


def test_negative_rain_is_reported_and_removed() -> None:
    daily = make_daily(rain_mm=[-1.0, *[1.0] * 29])
    assert clean.check_values(daily)["negative_rain"].item() == 1
    assert np.isnan(clean.clean_values(daily)["rain_mm"].iloc[0])


@pytest.mark.parametrize(("missing", "total"), [(3, 27.0), (4, np.nan)])
def test_month_needs_90_percent_valid_rain_days(missing: int, total: float) -> None:
    rain = np.ones(30)
    rain[:missing] = np.nan
    daily = clean.add_hydro_calendar(make_daily(rain_mm=rain))
    month = clean.aggregate_monthly(daily).iloc[0]
    assert month["valid_rain_days"] == 30 - missing
    np.testing.assert_equal(month["rain_mm"], total)


def test_absent_days_are_reported_and_become_nan() -> None:
    daily = make_daily().drop(index=[4, 5])
    assert clean.check_dates(daily, START, END)["missing_days"].item() == 2
    era5 = daily[["area", "date", "rain_mm"]]
    power = daily.drop(columns="rain_mm")
    complete = clean.complete_calendar(era5, power, [AREA], START, END)
    assert len(complete) == 30
    assert complete["rain_mm"].isna().sum() == 2


def test_duplicate_dates_are_detected() -> None:
    daily = make_daily()
    report = clean.check_dates(pd.concat([daily, daily.head(2)]), START, END)
    assert report["duplicate_dates"].item() == 2
    with pytest.raises(clean.CleanError, match="dates inutilisables"):
        clean.stop_on_structural_problems(report, ERA5)


def test_duplicate_dates_inside_json_are_detected(tmp_path: Path) -> None:
    path = write_power(tmp_path, {"20200901": 1.0, "20200902": 2.0})
    path.write_text(path.read_text().replace("20200902", "20200901"))
    with pytest.raises(clean.CleanError, match="clés en double : 1, dont 20200901"):
        clean.load_area(POWER, AREA, tmp_path)


def test_dates_outside_period_are_detected() -> None:
    report = clean.check_dates(make_daily(end=date(2020, 10, 1)), START, END)
    assert report["outside_period"].item() == 1
    with pytest.raises(clean.CleanError, match="hors période"):
        clean.stop_on_structural_problems(report, ERA5)


def test_inverted_temperatures_are_reported() -> None:
    report = clean.check_values(make_daily(t_min=26.0))
    assert report["t_min_above_t_max"].item() == 30


def test_extreme_rain_is_reported_but_kept() -> None:
    daily = make_daily(rain_mm=[550.0, 200.0, *[1.0] * 28])
    assert clean.check_values(daily)["extreme_rain"].item() == 1
    assert clean.clean_values(daily)["rain_mm"].iloc[0] == 550.0


def test_missing_file_is_explained(tmp_path: Path) -> None:
    with pytest.raises(clean.CleanError, match="raindebt fetch"):
        clean.load_area(POWER, AREA, tmp_path)


def test_file_for_other_coordinates_is_rejected(tmp_path: Path) -> None:
    write_power(tmp_path, {"20200901": 1.0})
    moved = config.Area(AREA.name, 30.0, -8.0)
    with pytest.raises(clean.CleanError, match="fetch --force"):
        clean.load_area(POWER, moved, tmp_path)


def test_monthly_rows_and_keys_are_verified() -> None:
    daily = make_daily(date(2020, 9, 1), date(2021, 8, 31))
    monthly = clean.aggregate_monthly(clean.add_hydro_calendar(daily))
    clean.verify_monthly(monthly, areas=1, years=1)
    with pytest.raises(clean.CleanError, match="24 attendues, 12 obtenues"):
        clean.verify_monthly(monthly, areas=2, years=1)
    with pytest.raises(clean.CleanError, match="en double"):
        clean.verify_monthly(pd.concat([monthly, monthly]), areas=2, years=1)
