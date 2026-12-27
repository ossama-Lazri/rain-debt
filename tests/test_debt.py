"""Tests for the rain debt and the drought index."""

import numpy as np
import pytest

from raindebt import config, debt


def test_periods_select_the_right_years() -> None:
    years = np.array(config.STUDY_YEARS)
    assert years[debt.BASELINE][[0, -1]].tolist() == [1991, 2020]
    assert years[debt.DEBT_PERIOD].tolist() == list(range(2019, 2027))


def test_hand_calculated_debt() -> None:
    # Balance: -100, -50, -200, then -140 after the wet year.
    anomaly = np.array([[-100.0, 50.0, -150.0, 60.0]])
    result = debt.compute_debt(anomaly, normal=np.array([240.0]))
    assert result.before.item() == 200
    assert result.repaid_share.item() == pytest.approx(0.3)
    assert result.remaining.item() == 140
    assert result.months_of_normal_rain.item() == pytest.approx(10)
    assert result.m3_per_hectare.item() == 2000


def test_area_without_debt_has_no_repaid_share() -> None:
    result = debt.compute_debt(np.array([[-50.0, 80.0, 40.0]]), np.array([300.0]))
    assert result.before.item() == 0
    assert np.isnan(result.repaid_share.item())
    assert result.remaining.item() == 0


def test_repaid_share_can_be_negative_or_above_one() -> None:
    anomaly = np.array([[-100.0, -20.0], [-100.0, 150.0]])
    result = debt.compute_debt(anomaly, np.array([300.0, 300.0]))
    np.testing.assert_allclose(result.repaid_share, [-0.2, 1.5])
    np.testing.assert_allclose(result.remaining, [120, 0])


def test_missing_year_gives_missing_debt() -> None:
    result = debt.compute_debt(np.array([[np.nan, -20.0, 5.0]]), np.array([300.0]))
    assert np.isnan(result.before.item())
    assert np.isnan(result.repaid_share.item())
    assert np.isnan(result.remaining.item())


def test_ties_share_their_average_rank() -> None:
    ranks = debt.average_ranks(np.array([[10.0, 30.0, 10.0, np.nan, 50.0]]))
    np.testing.assert_array_equal(ranks, [[1.5, 3, 1.5, np.nan, 4]])


def test_index_is_centred_on_zero_and_keeps_the_order() -> None:
    values = np.random.default_rng(0).gamma(2, 100, size=(3, 45))
    index = debt.standardised_index(values)
    np.testing.assert_allclose(index.mean(axis=1), 0, atol=1e-12)
    np.testing.assert_allclose(np.median(index, axis=1), 0, atol=1e-12)
    np.testing.assert_array_equal(np.argsort(index), np.argsort(values))


def test_index_ignores_but_keeps_missing_years() -> None:
    index = debt.standardised_index(np.array([[1.0, np.nan, 2.0, 3.0]]))
    assert np.isnan(index[0, 1])
    assert index[0, 2] == pytest.approx(0)


def test_missing_values_are_reported_by_area_and_year() -> None:
    values = np.zeros((12, 45))
    values[2, [0, 44]] = np.nan
    assert debt.describe_missing("rain", values) == ["rain, Zaer: 1982, 2026"]
