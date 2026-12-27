"""Project-wide paths, dates and farming areas.

A hydrological year runs from 1 September to 31 August and is named by its end
year: 2025/26 is 2026. Hydrological month 1 is September.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

# Resolved from the source tree, so the package must be installed with `pip install -e`.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
DOCS_DIR = PROJECT_ROOT / "docs"

HYDRO_YEAR_START_MONTH = 9

STUDY_START = date(1981, 9, 1)
STUDY_END = date(2026, 8, 31)

# Python ranges exclude their upper bound.
STUDY_YEARS = range(1982, 2027)
BASELINE_YEARS = range(1991, 2021)
DROUGHT_YEARS = range(2019, 2026)
RECOVERY_YEAR = 2026
# First years tried for the balance; the main result starts in DROUGHT_YEARS[0].
START_YEARS = range(2015, 2021)


@dataclass(frozen=True, slots=True)
class Area:
    """A farming area represented by one point, in decimal degrees."""

    name: str
    latitude: float
    longitude: float


AREAS: tuple[Area, ...] = (
    Area("Loukkos", 35.19, -6.15),
    Area("Gharb", 34.57, -5.95),
    Area("Zaer", 33.82, -6.07),
    Area("Saiss", 33.89, -5.55),
    Area("Chaouia", 33.00, -7.62),
    Area("Doukkala", 32.65, -8.43),
    Area("Abda", 32.30, -9.24),
    Area("Tadla", 32.34, -6.36),
    Area("Haouz", 31.63, -8.00),
    Area("Souss", 30.47, -8.88),
    Area("Moulouya", 34.92, -2.32),
    Area("Tafilalet", 31.93, -4.43),
)
