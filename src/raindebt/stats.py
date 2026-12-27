"""Trends, repayment scenarios and robustness checks.

The simulation resamples whole past years. It treats years as independent and assumes
that the past represents the future, so its results are scenarios, not forecasts.
"""

from dataclasses import dataclass
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

from raindebt import config
from raindebt.climate import AREA_NAMES, AnalysisError, year_index
from raindebt.debt import DEBT_PERIOD, baseline_mean

SIGNIFICANCE = 0.05
NO_TREND_EVIDENCE = "no clear evidence of a trend"

SEED = 42
SIMULATIONS = 10_000
HORIZON_YEARS = 30
REPORTED_YEARS = (5, 10, 20, 30)

ALL_YEARS = config.STUDY_YEARS
RECENT_YEARS = config.STUDY_YEARS[-20:]
EARLY_BASELINE = range(1982, 2012)


@dataclass(frozen=True, slots=True)
class Trend:
    """Mann-Kendall statistic, two-sided p-value and slope per step, per area."""

    s: np.ndarray
    p_value: np.ndarray
    slope: np.ndarray


@dataclass(frozen=True, slots=True)
class Scenario:
    """A choice of baseline and of the years that can be resampled."""

    name: str
    baseline: range
    sampled: range


MAIN = Scenario("main", config.BASELINE_YEARS, ALL_YEARS)
RECENT = Scenario("recent 20 years sampled", config.BASELINE_YEARS, RECENT_YEARS)
EARLY = Scenario("baseline 1982-2011", EARLY_BASELINE, ALL_YEARS)
ALTERNATIVES = (RECENT, EARLY)


def year_slice(years: range) -> slice:
    """Return the array positions of consecutive hydrological years."""
    return slice(year_index(years.start), year_index(years.stop))


def require_complete(label: str, values: np.ndarray) -> None:
    """Stop if a value is missing, since NaN would silently distort the results."""
    missing = int(np.isnan(values).sum())
    if missing:
        raise AnalysisError(
            f"{label}: {missing} missing annual values (listed above); "
            "trends and scenarios need complete series"
        )


def mann_kendall(values: np.ndarray) -> Trend:
    """Test each row for a monotonic trend and estimate its Theil-Sen slope."""
    count = values.shape[1]
    first, second = np.triu_indices(count, k=1)
    change = (values[:, np.newaxis, :] - values[:, :, np.newaxis])[:, first, second]
    s = np.sign(change).sum(axis=1)

    # Summing (t - 1)(2t + 5) over years equals t(t - 1)(2t + 5) over groups of ties.
    ties = (values[:, :, np.newaxis] == values[:, np.newaxis, :]).sum(axis=2)
    tie_term = ((ties - 1) * (2 * ties + 5)).sum(axis=1)
    variance = (count * (count - 1) * (2 * count + 5) - tie_term) / 18

    corrected = s - np.sign(s)
    z = np.zeros_like(corrected)
    np.divide(corrected, np.sqrt(variance), out=z, where=variance > 0)
    normal_cdf = np.vectorize(NormalDist().cdf, otypes=[float])
    return Trend(
        s=s,
        p_value=2 * normal_cdf(-np.abs(z)),
        slope=np.median(change / (second - first), axis=1),
    )


def adjust_p_values(p_values: np.ndarray) -> np.ndarray:
    """Apply the Benjamini-Hochberg correction for testing several areas."""
    order = np.argsort(p_values)
    count = len(p_values)
    scaled = p_values[order] * count / np.arange(1, count + 1)
    adjusted = np.empty_like(scaled)
    adjusted[order] = np.minimum.accumulate(scaled[::-1])[::-1]
    return np.minimum(adjusted, 1)


def trend_table(variables: dict[str, np.ndarray]) -> pd.DataFrame:
    """Test every variable, adjusting p-values across areas for each one."""
    tables = []
    for name, values in variables.items():
        trend = mann_kendall(values)
        adjusted = adjust_p_values(trend.p_value)
        direction = np.where(trend.s > 0, "increasing", "decreasing")
        tables.append(
            pd.DataFrame(
                {
                    "variable": name,
                    "area": AREA_NAMES,
                    "slope_mm_per_decade": 10 * trend.slope,
                    "s": trend.s.astype(int),
                    "p_value": trend.p_value,
                    "p_adjusted": adjusted,
                    "conclusion": np.where(
                        adjusted < SIGNIFICANCE, direction, NO_TREND_EVIDENCE
                    ),
                }
            )
        )
    return pd.concat(tables, ignore_index=True)


def simulate_repayment(
    balance: np.ndarray,
    anomalies: np.ndarray,
    seed: int = SEED,
    simulations: int = SIMULATIONS,
    horizon: int = HORIZON_YEARS,
) -> np.ndarray:
    """Return the first year each balance reaches 0, with shape (area, simulation).

    Each sampled year is applied to all areas together. Areas that start at or above
    0 get 0, and simulations that do not repay get `horizon + 1`.
    """
    rng = np.random.default_rng(seed)
    sampled = rng.integers(anomalies.shape[1], size=(simulations, horizon))
    paths = balance[:, np.newaxis, np.newaxis] + np.cumsum(
        anomalies[:, sampled], axis=2
    )
    reached = paths >= 0
    years = np.where(reached.any(axis=2), reached.argmax(axis=2) + 1, horizon + 1)
    return np.where(balance[:, np.newaxis] >= 0, 0, years)


def median_text(years: np.ndarray, horizon: int = HORIZON_YEARS) -> list[str]:
    """Return the year by which half the simulations have repaid, per area."""
    medians = np.quantile(years, 0.5, axis=1, method="inverted_cdf").astype(int)
    return np.where(
        medians > horizon, f"more than {horizon}", medians.astype(str)
    ).tolist()


def run_scenario(rain: np.ndarray, scenario: Scenario) -> pd.DataFrame:
    """Compute the 2026 balance and the repayment scenarios of each area."""
    normal = baseline_mean(rain, year_slice(scenario.baseline))
    anomaly = rain - normal[:, np.newaxis]
    balance = anomaly[:, DEBT_PERIOD].sum(axis=1)
    pool = anomaly[:, year_slice(scenario.sampled)]
    years = simulate_repayment(balance, pool)
    within = {
        f"repaid_within_{limit}_years": (years <= limit).mean(axis=1)
        for limit in REPORTED_YEARS
    }
    return pd.DataFrame(
        {
            "area": AREA_NAMES,
            "scenario": scenario.name,
            "balance_2026_mm": balance,
            "mean_sampled_anomaly_mm": pool.mean(axis=1),
            **within,
            "median_years": median_text(years),
        }
    )


def describe_changes(main: pd.DataFrame, other: pd.DataFrame) -> list[str]:
    """State which of the two main conclusions change in another scenario."""
    last = f"repaid_within_{HORIZON_YEARS}_years"
    conclusions = {
        "still in debt in 2026": lambda table: table["balance_2026_mm"] < 0,
        f"repaid within {HORIZON_YEARS} years in at least half of simulations": (
            lambda table: table[last] >= 0.5
        ),
    }
    lines = []
    for text, test in conclusions.items():
        before, after = test(main).to_numpy(), test(other).to_numpy()
        changed = main["area"][before != after].tolist()
        lines.append(
            f"{text}: {before.sum()} areas -> {after.sum()} areas; "
            f"changes for {', '.join(changed) or 'no area'}"
        )
    return lines


def print_trends(trends: pd.DataFrame) -> None:
    """Print the trend tests, one table per variable."""
    first, last = ALL_YEARS[0], ALL_YEARS[-1]
    for name, table in trends.groupby("variable", sort=False):
        print(f"\nTrend in {name}, {first} to {last}")
        shown = table.drop(columns=["variable", "s"]).round(
            {"slope_mm_per_decade": 1, "p_value": 3, "p_adjusted": 3}
        )
        print(shown.to_string(index=False))


def print_repayment(table: pd.DataFrame, title: str) -> None:
    """Print balances and repayment probabilities in percent."""
    percent = {
        f"{limit} y %": (100 * table[f"repaid_within_{limit}_years"]).round()
        for limit in REPORTED_YEARS
    }
    shown = pd.DataFrame(
        {
            "area": table["area"],
            "balance mm": table["balance_2026_mm"].round(),
            "mean year mm": table["mean_sampled_anomaly_mm"].round(),
            **percent,
            "median years": table["median_years"],
        }
    )
    print(f"\n{title}")
    print(shown.to_string(index=False, float_format="{:.0f}".format))


def run_statistics(
    rain: np.ndarray, et0: np.ndarray, folder: Path = config.PROCESSED_DIR
) -> None:
    """Compute, save and print trends, repayment scenarios and robustness checks."""
    require_complete("rain", rain)
    require_complete("ET0", et0)

    trends = trend_table({"rain": rain, "ET0": et0})
    main = run_scenario(rain, MAIN)
    others = [run_scenario(rain, scenario) for scenario in ALTERNATIVES]

    trends.to_csv(folder / "trends.csv", index=False, float_format="%.6g")
    main.to_csv(folder / "repayment.csv", index=False, float_format="%.4f")
    robustness = pd.concat([main, *others], ignore_index=True)
    robustness.to_csv(folder / "robustness.csv", index=False, float_format="%.4f")

    print_trends(trends)
    print_repayment(
        main,
        f"Repayment scenarios: share of {SIMULATIONS:,} simulations repaid within "
        "5, 10, 20 and 30 years",
    )
    print("mean year: average anomaly of the years that can be drawn.")
    for scenario, table in zip(ALTERNATIVES, others, strict=True):
        print_repayment(table, f"Robustness: {scenario.name}")
        for line in describe_changes(main, table):
            print(f"- {line}")

    print(
        "\nThese are scenarios, not forecasts. They treat years as independent and"
        "\nassume that the past represents the future. Repaid means that the balance"
        "\nreached 0 at least once; a later dry year can create a new debt."
    )
    print(f"Saved trends.csv, repayment.csv and robustness.csv to {folder}")
