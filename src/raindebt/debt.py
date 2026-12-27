"""Rain debt since September 2018 and standardised drought indices."""

from dataclasses import dataclass
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

from raindebt import config
from raindebt.climate import AREA_NAMES, load_annual_et0, load_rain_cube, year_index

M3_PER_HECTARE_PER_MM = 10

BASELINE = slice(
    year_index(config.BASELINE_YEARS.start), year_index(config.BASELINE_YEARS.stop)
)
DEBT_YEARS = range(config.DROUGHT_YEARS.start, config.RECOVERY_YEAR + 1)
DEBT_PERIOD = slice(year_index(DEBT_YEARS.start), year_index(DEBT_YEARS.stop))


@dataclass(frozen=True, slots=True)
class Debt:
    """Rain debt per area, in mm unless stated otherwise."""

    before: np.ndarray
    recovery_anomaly: np.ndarray
    repaid_share: np.ndarray
    remaining: np.ndarray
    months_of_normal_rain: np.ndarray
    m3_per_hectare: np.ndarray


def baseline_mean(annual: np.ndarray, baseline: slice = BASELINE) -> np.ndarray:
    """Return the baseline mean per area; a missing baseline year gives NaN."""
    return annual[:, baseline].mean(axis=1)


def cumulative_balance(anomaly: np.ndarray) -> np.ndarray:
    """Accumulate anomalies from zero; negative values mean debt."""
    return np.cumsum(anomaly, axis=1)


def balance_by_start_year(anomaly: np.ndarray) -> np.ndarray:
    """Return the recovery-year balance per area (rows) and start year (columns)."""
    first, last = year_index(config.START_YEARS.start), year_index(config.RECOVERY_YEAR)
    period = anomaly[:, first : last + 1]
    # Summing backwards gives, for each year, the total from that year to the last.
    totals = cumulative_balance(period[:, ::-1])[:, ::-1]
    return totals[:, : len(config.START_YEARS)]


def compute_debt(anomaly: np.ndarray, normal: np.ndarray) -> Debt:
    """Compute the debt from the anomalies of the drought years and the wet year.

    The last column of `anomaly` is the wet year. The repaid share is NaN without
    debt, negative if the wet year was below normal, and above 1 if it brought more
    than the debt.
    """
    balance = cumulative_balance(anomaly)
    before = np.maximum(-balance[:, -2], 0)
    recovery = anomaly[:, -1]
    repaid = np.full_like(before, np.nan)
    np.divide(recovery, before, out=repaid, where=before > 0)
    return Debt(
        before=before,
        recovery_anomaly=recovery,
        repaid_share=repaid,
        remaining=np.maximum(-balance[:, -1], 0),
        months_of_normal_rain=before / (normal / 12),
        m3_per_hectare=before * M3_PER_HECTARE_PER_MM,
    )


def average_ranks(values: np.ndarray) -> np.ndarray:
    """Rank each row from 1 (lowest); ties share their mean rank, NaN stays NaN."""
    current, others = values[:, :, np.newaxis], values[:, np.newaxis, :]
    lower = (current > others).sum(axis=2)
    equal = (current == others).sum(axis=2)
    return np.where(np.isnan(values), np.nan, lower + (equal + 1) / 2)


def standardised_index(values: np.ndarray) -> np.ndarray:
    """Convert each row to normal scores; negative means drier than its median."""
    count = np.isfinite(values).sum(axis=1, keepdims=True)
    probability = (average_ranks(values) - 0.44) / (count + 0.12)
    valid = np.isfinite(probability)
    index = np.full_like(probability, np.nan)
    if valid.any():
        inverse_normal = np.vectorize(NormalDist().inv_cdf, otypes=[float])
        index[valid] = inverse_normal(probability[valid])
    return index


def describe_missing(label: str, values: np.ndarray) -> list[str]:
    """List the years with NaN for each affected area."""
    years = np.array(config.STUDY_YEARS)
    missing = np.isnan(values)
    return [
        f"{label}, {AREA_NAMES[row]}: {', '.join(map(str, years[missing[row]]))}"
        for row in np.flatnonzero(missing.any(axis=1))
    ]


def annual_table(columns: dict[str, np.ndarray]) -> pd.DataFrame:
    """Turn (area, year) arrays into one row per area and year."""
    index = pd.MultiIndex.from_product(
        [AREA_NAMES, config.STUDY_YEARS], names=["area", "hydro_year"]
    )
    flat = {name: values.ravel() for name, values in columns.items()}
    return pd.DataFrame(flat, index=index).reset_index()


def debt_table(debt: Debt, normal: np.ndarray) -> pd.DataFrame:
    """Turn the debt results into one row per area."""
    return pd.DataFrame(
        {
            "area": AREA_NAMES,
            "normal_rain_mm": normal,
            "debt_2025_mm": debt.before,
            "debt_2025_months_of_normal_rain": debt.months_of_normal_rain,
            "debt_2025_m3_per_ha": debt.m3_per_hectare,
            "anomaly_2026_mm": debt.recovery_anomaly,
            "repaid_share": debt.repaid_share,
            "remaining_debt_2026_mm": debt.remaining,
        }
    )


def start_year_table(balance: np.ndarray) -> pd.DataFrame:
    """Turn the balances per start year into one row per area and start year."""
    index = pd.MultiIndex.from_product(
        [AREA_NAMES, config.START_YEARS], names=["area", "start_year"]
    )
    return pd.DataFrame({"balance_2026_mm": balance.ravel()}, index=index).reset_index()


def print_missing(problems: list[str]) -> None:
    """Report every missing annual value, or state that there is none."""
    print(f"Areas with missing annual values: {len(problems)}")
    for problem in problems:
        print(f"  {problem}")


def print_debt(table: pd.DataFrame) -> None:
    """Print the debt per area and how to read it."""
    shown = pd.DataFrame(
        {
            "area": table["area"],
            "normal mm": table["normal_rain_mm"].round(),
            "debt 2025 mm": table["debt_2025_mm"].round(),
            "months": table["debt_2025_months_of_normal_rain"].round(1),
            "m3/ha": table["debt_2025_m3_per_ha"].round(),
            "2026 vs normal mm": table["anomaly_2026_mm"].round(),
            "repaid %": (table["repaid_share"] * 100).round(),
            "still owed mm": table["remaining_debt_2026_mm"].round(),
        }
    )
    print("\nRain debt, hydrological years 2019 to 2025, and the 2026 repayment")
    print(shown.to_string(index=False, float_format="{:g}".format))
    print(
        "\nnormal: mean annual rain, 1991 to 2020."
        "\nmonths: debt in months of normal rain."
        "\nrepaid: below 0 means 2026 was drier than normal and the debt grew;"
        "\n  above 100 means 2026 brought more than the debt;"
        "\n  NaN means there was no debt to repay."
    )


def print_start_years(balance: np.ndarray) -> None:
    """Print the recovery-year balance for each start year."""
    frame = pd.DataFrame(balance, index=AREA_NAMES, columns=list(config.START_YEARS))
    print(
        f"\nBalance in {config.RECOVERY_YEAR} by first hydrological year counted (mm)"
    )
    print(frame.round().to_string(float_format="{:.0f}".format))


def print_indices(rain_index: np.ndarray, balance_index: np.ndarray) -> None:
    """Print the drought indices from 2019 to 2026."""
    titles = {
        "Annual rain index": rain_index,
        "Rain minus ET0 index": balance_index,
    }
    for title, values in titles.items():
        frame = pd.DataFrame(
            values[:, DEBT_PERIOD], index=AREA_NAMES, columns=list(DEBT_YEARS)
        )
        print(f"\n{title} (0 = median year, -1 or less = dry, 1 or more = wet)")
        print(frame.round(1).to_string())


def run_analysis(folder: Path = config.PROCESSED_DIR) -> tuple[np.ndarray, np.ndarray]:
    """Compute, save and print the rain debt; return annual rain and ET0."""
    rain = load_rain_cube(folder).sum(axis=2)
    et0 = load_annual_et0(folder)
    surplus = rain - et0

    normal = baseline_mean(rain)
    anomaly = rain - normal[:, np.newaxis]
    balance = np.full_like(anomaly, np.nan)
    balance[:, DEBT_PERIOD] = cumulative_balance(anomaly[:, DEBT_PERIOD])
    debt = compute_debt(anomaly[:, DEBT_PERIOD], normal)
    rain_index = standardised_index(rain)
    balance_index = standardised_index(surplus)

    annual = annual_table(
        {
            "rain_mm": rain,
            "et0_mm": et0,
            "rain_minus_et0_mm": surplus,
            "anomaly_mm": anomaly,
            "anomaly_percent": 100 * anomaly / normal[:, np.newaxis],
            "balance_mm": balance,
            "rain_index": rain_index,
            "rain_minus_et0_index": balance_index,
        }
    )
    debts = debt_table(debt, normal)
    start_balance = balance_by_start_year(anomaly)
    annual.to_csv(folder / "annual.csv", index=False, float_format="%.3f")
    debts.to_csv(folder / "debt.csv", index=False, float_format="%.3f")
    start_year_table(start_balance).to_csv(
        folder / "start_year.csv", index=False, float_format="%.3f"
    )

    print_missing([*describe_missing("rain", rain), *describe_missing("ET0", et0)])
    print_debt(debts)
    print_start_years(start_balance)
    print_indices(rain_index, balance_index)
    print("\nRain debt describes rainfall only, not dam or groundwater levels.")
    print(f"Saved annual.csv, debt.csv and start_year.csv to {folder}")
    return rain, et0
