"""Rainfall and temperature as arrays, and reference evapotranspiration.

Arrays are ordered by area (as in config), then hydrological year, then month.
"""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from raindebt import config

FIRST_YEAR = config.STUDY_YEARS[0]
AREA_NAMES = [area.name for area in config.AREAS]
LATITUDES = np.array([area.latitude for area in config.AREAS])

SOLAR_CONSTANT = 0.0820  # MJ per m2 per minute
MM_PER_MJ = 0.408  # evaporation equivalent of 1 MJ per m2


class AnalysisError(Exception):
    """The processed tables cannot be analysed."""


def year_index(year: int) -> int:
    """Return the position of a hydrological year in the arrays."""
    return year - FIRST_YEAR


def read_table(path: Path, columns: list[str], dates: list[str]) -> pd.DataFrame:
    """Read selected columns of a processed file."""
    if not path.exists():
        raise AnalysisError(f"{path} not found; run 'python -m raindebt clean' first")
    try:
        return pd.read_csv(path, usecols=columns, parse_dates=dates)
    except ValueError as error:
        raise AnalysisError(f"{path}: {error}") from error


def to_array(frame: pd.DataFrame, axes: dict[str, Sequence], value: str) -> np.ndarray:
    """Reshape a long table to one dimension per key; absent rows become NaN."""
    keys = list(axes)
    index = pd.MultiIndex.from_product(axes.values(), names=keys)
    series = frame.set_index(keys)[value]
    if series.index.has_duplicates:
        raise AnalysisError(f"{value}: duplicate {', '.join(keys)} keys")
    unexpected = series.index.difference(index)
    if len(unexpected):
        raise AnalysisError(
            f"{value}: {len(unexpected)} unexpected rows, first {unexpected[0]}"
        )
    shape = tuple(len(labels) for labels in axes.values())
    return series.reindex(index).to_numpy(dtype=float).reshape(shape)


def build_rain_cube(
    monthly: pd.DataFrame,
    areas: Sequence[str] = AREA_NAMES,
    years: Sequence[int] = config.STUDY_YEARS,
) -> np.ndarray:
    """Return monthly rain with shape (area, year, month) after checking totals."""
    axes = {"area": areas, "hydro_year": years, "hydro_month": range(1, 13)}
    cube = to_array(monthly, axes, "rain_mm")
    verify_totals(cube, monthly, areas)
    return cube


def verify_totals(
    cube: np.ndarray, monthly: pd.DataFrame, areas: Sequence[str]
) -> None:
    """Check that each area has the same total in the cube and in the table."""
    expected = monthly.groupby("area")["rain_mm"].sum().reindex(areas).to_numpy()
    found = np.nansum(cube, axis=(1, 2))
    if not np.allclose(found, expected, rtol=0, atol=1e-6):
        raise AnalysisError(f"cube totals {found} differ from table totals {expected}")


def study_days() -> np.ndarray:
    """Return every day of the study period."""
    end = np.datetime64(config.STUDY_END) + np.timedelta64(1, "D")
    return np.arange(np.datetime64(config.STUDY_START), end)


def day_of_year(days: np.ndarray) -> np.ndarray:
    """Return the calendar day number, 1 on 1 January."""
    return (days - days.astype("datetime64[Y]")).astype(int) + 1


def extraterrestrial_radiation(latitude: np.ndarray, day: np.ndarray) -> np.ndarray:
    """Return Ra in MJ per m2 per day, with shape (area, day) (FAO-56, eq. 21)."""
    phi = np.radians(np.asarray(latitude, dtype=float))[:, np.newaxis]
    angle = 2 * np.pi * np.asarray(day) / 365
    distance = 1 + 0.033 * np.cos(angle)
    declination = 0.409 * np.sin(angle - 1.39)
    sunset = np.arccos(np.clip(-np.tan(phi) * np.tan(declination), -1, 1))
    return (
        (24 * 60 / np.pi)
        * SOLAR_CONSTANT
        * distance
        * (
            sunset * np.sin(phi) * np.sin(declination)
            + np.cos(phi) * np.cos(declination) * np.sin(sunset)
        )
    )


def reference_evapotranspiration(
    t_max: np.ndarray, t_min: np.ndarray, radiation: np.ndarray
) -> np.ndarray:
    """Return Hargreaves-Samani ET0 in mm per day (FAO-56, eq. 52)."""
    t_mean = (t_max + t_min) / 2
    spread = np.sqrt(np.maximum(t_max - t_min, 0))
    return 0.0023 * (t_mean + 17.8) * spread * MM_PER_MJ * radiation


def sum_by_hydro_year(daily: np.ndarray, days: np.ndarray, years: range) -> np.ndarray:
    """Sum (area, day) values to (area, year); a missing day makes its year NaN."""
    month = config.HYDRO_YEAR_START_MONTH
    first = np.datetime64(f"{years[0] - 1}-{month:02d}")
    starts = np.arange(
        first, first + np.timedelta64(12 * len(years), "M"), np.timedelta64(12, "M")
    ).astype("datetime64[D]")
    return np.add.reduceat(daily, np.searchsorted(days, starts), axis=1)


def load_rain_cube(folder: Path) -> np.ndarray:
    """Load monthly rain as a cube."""
    columns = ["area", "hydro_year", "hydro_month", "rain_mm"]
    return build_rain_cube(read_table(folder / "monthly.csv", columns, []))


def load_annual_et0(folder: Path) -> np.ndarray:
    """Compute annual ET0 with shape (area, year) from daily temperatures."""
    columns = ["area", "date", "t_max", "t_min"]
    daily = read_table(folder / "daily.csv.gz", columns, ["date"])
    days = study_days()
    axes = {"area": AREA_NAMES, "date": pd.DatetimeIndex(days)}
    t_max, t_min = (to_array(daily, axes, name) for name in ("t_max", "t_min"))
    radiation = extraterrestrial_radiation(LATITUDES, day_of_year(days))
    et0 = reference_evapotranspiration(t_max, t_min, radiation)
    return sum_by_hydro_year(et0, days, config.STUDY_YEARS)
