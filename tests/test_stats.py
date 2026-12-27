"""Tests des tendances et des scénarios de remboursement."""

import numpy as np
import pytest

from raindebt import config, stats
from raindebt.climate import AnalysisError


def test_mann_kendall_on_a_rising_series() -> None:
    result = stats.mann_kendall(np.arange(5.0)[np.newaxis])
    assert result.s.item() == 10
    assert result.slope.item() == 1
    # Variance 5 * 4 * 15 / 18, donc z = 9 / 4.0825 = 2.2045.
    assert result.p_value.item() == pytest.approx(0.0275, abs=1e-4)


def test_mann_kendall_on_a_constant_series() -> None:
    result = stats.mann_kendall(np.full((1, 10), 3.0))
    assert result.s.item() == 0
    assert result.slope.item() == 0
    assert result.p_value.item() == 1


def test_mann_kendall_corrects_for_ties() -> None:
    # S = 5; variance (4 * 3 * 13 - 2 * 1 * 9) / 18 = 7.6667; z = 4 / 2.7689.
    result = stats.mann_kendall(np.array([[1.0, 2.0, 2.0, 3.0]]))
    assert result.s.item() == 5
    assert result.p_value.item() == pytest.approx(0.1486, abs=1e-4)


def test_theil_sen_resists_an_outlier() -> None:
    values = np.arange(11.0)
    values[5] = 1000
    assert stats.mann_kendall(values[np.newaxis]).slope.item() == pytest.approx(1)


def test_benjamini_hochberg_by_hand() -> None:
    adjusted = stats.adjust_p_values(np.array([0.04, 0.01, 0.03, 0.9]))
    np.testing.assert_allclose(adjusted, [0.16 / 3, 0.04, 0.16 / 3, 0.9])


def test_same_seed_gives_same_results() -> None:
    anomalies = np.random.default_rng(1).normal(0, 100, size=(3, 45))
    balance = np.array([-100.0, -300.0, -50.0])
    first = stats.simulate_repayment(balance, anomalies, seed=42, simulations=200)
    again = stats.simulate_repayment(balance, anomalies, seed=42, simulations=200)
    other = stats.simulate_repayment(balance, anomalies, seed=43, simulations=200)
    np.testing.assert_array_equal(first, again)
    assert not np.array_equal(first, other)


def test_repayment_years_by_hand() -> None:
    # Écarts constants : pas de dette, 3 ans exactement, jamais.
    balance = np.array([0.0, -30.0, -30.0])
    anomalies = np.array([[-5.0, -5.0], [10.0, 10.0], [-1.0, -1.0]])
    years = stats.simulate_repayment(balance, anomalies, simulations=4)
    assert years.tolist() == [[0] * 4, [3] * 4, [31] * 4]
    assert stats.median_text(years) == ["0", "3", "more than 30"]


def test_all_areas_share_the_sampled_years() -> None:
    row = np.random.default_rng(2).normal(0, 50, size=45)
    years = stats.simulate_repayment(
        np.array([-100.0, -100.0]), np.stack([row, row]), simulations=300
    )
    np.testing.assert_array_equal(years[0], years[1])


def test_median_needs_half_of_the_simulations() -> None:
    years = np.array([[5, 5, 31, 31], [5, 31, 31, 31]])
    assert stats.median_text(years) == ["5", "more than 30"]


def test_scenarios_use_the_intended_years() -> None:
    years = np.array(config.STUDY_YEARS)
    recent, early = stats.ALTERNATIVES
    assert years[stats.year_slice(recent.sampled)].tolist() == list(range(2007, 2027))
    assert years[stats.year_slice(early.baseline)].tolist() == list(range(1982, 2012))


def test_missing_values_stop_the_statistics() -> None:
    values = np.ones((12, 45))
    values[0, 0] = np.nan
    with pytest.raises(AnalysisError, match="pluie : 1 campagne sans"):
        stats.require_complete("pluie", values)
