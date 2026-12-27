"""Tests de la configuration du projet."""

from datetime import date, timedelta

from raindebt import config


def test_twelve_unique_areas() -> None:
    assert len(config.AREAS) == 12
    assert len({area.name for area in config.AREAS}) == 12
    assert len({(area.latitude, area.longitude) for area in config.AREAS}) == 12


def test_coordinates_are_in_study_region() -> None:
    """Une inversion ou un signe moins oublié place le point hors de la région."""
    for area in config.AREAS:
        assert 27.0 <= area.latitude <= 36.0, area
        assert -14.0 <= area.longitude <= -1.0, area


def test_study_period_has_45_hydrological_years() -> None:
    assert len(config.STUDY_YEARS) == 45
    first, last = config.STUDY_YEARS[0], config.STUDY_YEARS[-1]
    start_month = config.HYDRO_YEAR_START_MONTH
    assert config.STUDY_START == date(first - 1, start_month, 1)
    assert config.STUDY_END == date(last, start_month, 1) - timedelta(days=1)


def test_baseline_is_30_years_within_study_period() -> None:
    assert len(config.BASELINE_YEARS) == 30
    assert set(config.BASELINE_YEARS) <= set(config.STUDY_YEARS)


def test_seven_drought_years_precede_recovery_year() -> None:
    assert len(config.DROUGHT_YEARS) == 7
    assert config.DROUGHT_YEARS[-1] + 1 == config.RECOVERY_YEAR
