"""Pluie et température sous forme de tableaux, et évapotranspiration de référence.

Les tableaux sont ordonnés par zone (comme dans config), par campagne, puis par mois.
"""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from raindebt import config

FIRST_YEAR = config.STUDY_YEARS[0]
AREA_NAMES = [area.name for area in config.AREAS]
LATITUDES = np.array([area.latitude for area in config.AREAS])

SOLAR_CONSTANT = 0.0820  # MJ par m² et par minute
MM_PER_MJ = 0.408  # évaporation équivalente à 1 MJ par m²


class AnalysisError(Exception):
    """Les tables traitées ne peuvent pas être analysées."""


def year_index(year: int) -> int:
    """Donner la position d'une campagne dans les tableaux."""
    return year - FIRST_YEAR


def read_table(path: Path, columns: list[str], dates: list[str]) -> pd.DataFrame:
    """Lire les colonnes utiles d'un fichier traité."""
    if not path.exists():
        raise AnalysisError(
            f"{path} est introuvable ; lancer d'abord « python -m raindebt clean »"
        )
    try:
        return pd.read_csv(path, usecols=columns, parse_dates=dates)
    except ValueError as error:
        raise AnalysisError(f"{path}: {error}") from error


def to_array(frame: pd.DataFrame, axes: dict[str, Sequence], value: str) -> np.ndarray:
    """Donner une dimension à chaque clé ; une ligne absente devient NaN."""
    keys = list(axes)
    index = pd.MultiIndex.from_product(axes.values(), names=keys)
    series = frame.set_index(keys)[value]
    if series.index.has_duplicates:
        raise AnalysisError(f"{value}: clés en double ({', '.join(keys)})")
    unexpected = series.index.difference(index)
    if len(unexpected):
        raise AnalysisError(
            f"{value}: lignes inattendues : {len(unexpected)}, dont {unexpected[0]}"
        )
    shape = tuple(len(labels) for labels in axes.values())
    return series.reindex(index).to_numpy(dtype=float).reshape(shape)


def build_rain_cube(
    monthly: pd.DataFrame,
    areas: Sequence[str] = AREA_NAMES,
    years: Sequence[int] = config.STUDY_YEARS,
) -> np.ndarray:
    """Donner la pluie par zone, campagne et mois, après contrôle des totaux."""
    axes = {"area": areas, "hydro_year": years, "hydro_month": range(1, 13)}
    cube = to_array(monthly, axes, "rain_mm")
    verify_totals(cube, monthly, areas)
    return cube


def verify_totals(
    cube: np.ndarray, monthly: pd.DataFrame, areas: Sequence[str]
) -> None:
    """Vérifier que chaque zone a le même total dans le cube et dans la table."""
    expected = monthly.groupby("area")["rain_mm"].sum().reindex(areas).to_numpy()
    found = np.nansum(cube, axis=(1, 2))
    if not np.allclose(found, expected, rtol=0, atol=1e-6):
        raise AnalysisError(
            f"les totaux du cube {found} diffèrent de ceux de la table {expected}"
        )


def study_days() -> np.ndarray:
    """Donner tous les jours de la période étudiée."""
    end = np.datetime64(config.STUDY_END) + np.timedelta64(1, "D")
    return np.arange(np.datetime64(config.STUDY_START), end)


def day_of_year(days: np.ndarray) -> np.ndarray:
    """Donner le numéro du jour dans l'année, 1 pour le 1er janvier."""
    return (days - days.astype("datetime64[Y]")).astype(int) + 1


def extraterrestrial_radiation(latitude: np.ndarray, day: np.ndarray) -> np.ndarray:
    """Donner Ra en MJ par m² et par jour, par zone et jour (FAO-56, éq. 21)."""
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
    """Donner l'ET0 de Hargreaves-Samani en mm par jour (FAO-56, éq. 52)."""
    t_mean = (t_max + t_min) / 2
    spread = np.sqrt(np.maximum(t_max - t_min, 0))
    return 0.0023 * (t_mean + 17.8) * spread * MM_PER_MJ * radiation


def sum_by_hydro_year(daily: np.ndarray, days: np.ndarray, years: range) -> np.ndarray:
    """Additionner par campagne ; un jour manquant rend la campagne NaN."""
    month = config.HYDRO_YEAR_START_MONTH
    first = np.datetime64(f"{years[0] - 1}-{month:02d}")
    starts = np.arange(
        first, first + np.timedelta64(12 * len(years), "M"), np.timedelta64(12, "M")
    ).astype("datetime64[D]")
    return np.add.reduceat(daily, np.searchsorted(days, starts), axis=1)


def load_rain_cube(folder: Path) -> np.ndarray:
    """Charger la pluie mensuelle sous forme de cube."""
    columns = ["area", "hydro_year", "hydro_month", "rain_mm"]
    return build_rain_cube(read_table(folder / "monthly.csv", columns, []))


def load_annual_et0(folder: Path) -> np.ndarray:
    """Calculer l'ET0 par zone et campagne avec les températures du jour."""
    columns = ["area", "date", "t_max", "t_min"]
    daily = read_table(folder / "daily.csv.gz", columns, ["date"])
    days = study_days()
    axes = {"area": AREA_NAMES, "date": pd.DatetimeIndex(days)}
    t_max, t_min = (to_array(daily, axes, name) for name in ("t_max", "t_min"))
    radiation = extraterrestrial_radiation(LATITUDES, day_of_year(days))
    et0 = reference_evapotranspiration(t_max, t_min, radiation)
    return sum_by_hydro_year(et0, days, config.STUDY_YEARS)
