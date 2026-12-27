"""Tests du cube de pluie et de l'évapotranspiration."""

import numpy as np
import pandas as pd
import pytest

from raindebt import climate


def make_monthly() -> pd.DataFrame:
    """Deux zones, deux campagnes ; chaque valeur indique sa position."""
    index = pd.MultiIndex.from_product(
        [["A", "B"], [2001, 2002], range(1, 13)],
        names=["area", "hydro_year", "hydro_month"],
    )
    return pd.DataFrame({"rain_mm": np.arange(48.0)}, index=index).reset_index()


def test_cube_order_and_totals_do_not_depend_on_row_order() -> None:
    monthly = make_monthly()
    shuffled = monthly.sample(frac=1, random_state=1)
    cube = climate.build_rain_cube(shuffled, ["A", "B"], [2001, 2002])
    np.testing.assert_array_equal(cube, np.arange(48.0).reshape(2, 2, 12))
    assert cube.sum() == monthly["rain_mm"].sum()


def test_absent_month_stays_nan() -> None:
    monthly = make_monthly().drop(index=5)
    cube = climate.build_rain_cube(monthly, ["A", "B"], [2001, 2002])
    assert np.argwhere(np.isnan(cube)).tolist() == [[0, 0, 5]]


def test_wrong_totals_and_keys_are_rejected() -> None:
    monthly = make_monthly()
    cube = np.arange(48.0).reshape(2, 2, 12)
    with pytest.raises(climate.AnalysisError, match="diffèrent de ceux de la table"):
        climate.verify_totals(cube[::-1], monthly, ["A", "B"])
    with pytest.raises(climate.AnalysisError, match="lignes inattendues"):
        climate.build_rain_cube(monthly, ["A"], [2001, 2002])
    with pytest.raises(climate.AnalysisError, match="en double"):
        climate.build_rain_cube(pd.concat([monthly, monthly]), ["A", "B"], [2001, 2002])


def test_radiation_matches_fao_example_8() -> None:
    radiation = climate.extraterrestrial_radiation(np.array([-20.0]), np.array([246]))
    assert radiation.shape == (1, 1)
    assert radiation.item() == pytest.approx(32.2, abs=0.1)


def test_evapotranspiration_value_and_inverted_temperatures() -> None:
    et0 = climate.reference_evapotranspiration(
        np.array([26.2, 10.0]), np.array([10.2, 12.0]), np.array([10.0, 10.0])
    )
    # 0.0023 * (18.2 + 17.8) * sqrt(16) * 0.408 * 10
    np.testing.assert_allclose(et0, [1.3512960, 0.0])


def test_day_of_year() -> None:
    days = np.array(["2023-12-31", "2024-01-01", "2024-12-31"], dtype="datetime64[D]")
    assert climate.day_of_year(days).tolist() == [365, 1, 366]


def test_hydro_year_sums_split_on_1_september() -> None:
    days = np.arange("2019-09-01", "2021-09-01", dtype="datetime64[D]")
    daily = np.ones((2, len(days)))
    daily[1, 0] = np.nan
    totals = climate.sum_by_hydro_year(daily, days, range(2020, 2022))
    np.testing.assert_array_equal(totals, [[366, 365], [np.nan, 365]])
