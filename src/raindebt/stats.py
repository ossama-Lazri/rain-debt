"""Tendances, scénarios de remboursement et tests de robustesse.

La simulation tire au hasard des campagnes passées entières. Elle les suppose
indépendantes et suppose que le passé représente l'avenir : ses résultats sont des
scénarios, pas des prévisions.
"""

from dataclasses import dataclass
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

from raindebt import config
from raindebt.climate import AREA_NAMES, AnalysisError, year_index
from raindebt.debt import DEBT_PERIOD, baseline_mean
from raindebt.french import (
    CONCLUSIONS,
    NBSP,
    SCENARIOS,
    VARIABLES,
    area_name,
    areas,
    capital,
    in_areas,
    median_words,
    number,
    percent,
    plural,
    say,
    season,
    year_count,
)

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
    """Statistique de Mann-Kendall, valeur p bilatérale et pente, par zone."""

    s: np.ndarray
    p_value: np.ndarray
    slope: np.ndarray


@dataclass(frozen=True, slots=True)
class Scenario:
    """Choix d'une période de référence et des campagnes tirées au hasard."""

    name: str
    baseline: range
    sampled: range


MAIN = Scenario("main", config.BASELINE_YEARS, ALL_YEARS)
RECENT = Scenario("recent 20 years sampled", config.BASELINE_YEARS, RECENT_YEARS)
EARLY = Scenario("baseline 1982-2011", EARLY_BASELINE, ALL_YEARS)
ALTERNATIVES = (RECENT, EARLY)


def year_slice(years: range) -> slice:
    """Donner la position de campagnes consécutives dans les tableaux."""
    return slice(year_index(years.start), year_index(years.stop))


def require_complete(label: str, values: np.ndarray) -> None:
    """S'arrêter s'il manque une valeur, car NaN fausserait les résultats."""
    missing = int(np.isnan(values).sum())
    if missing:
        raise AnalysisError(
            f"{label} : {missing} {plural(missing, 'campagne')} sans valeur "
            "(voir la liste ci-dessus) ; les tendances et les scénarios "
            "exigent des séries complètes"
        )


def mann_kendall(values: np.ndarray) -> Trend:
    """Chercher une tendance dans chaque ligne et estimer sa pente de Theil-Sen."""
    count = values.shape[1]
    first, second = np.triu_indices(count, k=1)
    change = (values[:, np.newaxis, :] - values[:, :, np.newaxis])[:, first, second]
    s = np.sign(change).sum(axis=1)

    # La somme de (t - 1)(2t + 5) par campagne vaut t(t - 1)(2t + 5) par égalité.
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
    """Appliquer la correction de Benjamini-Hochberg, car on teste plusieurs zones."""
    order = np.argsort(p_values)
    count = len(p_values)
    scaled = p_values[order] * count / np.arange(1, count + 1)
    adjusted = np.empty_like(scaled)
    adjusted[order] = np.minimum.accumulate(scaled[::-1])[::-1]
    return np.minimum(adjusted, 1)


def trend_table(variables: dict[str, np.ndarray]) -> pd.DataFrame:
    """Tester chaque variable, en corrigeant les valeurs p entre les zones."""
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
    """Donner l'année où chaque solde atteint 0, par zone et par simulation.

    Une campagne tirée s'applique à toutes les zones à la fois. Une zone sans dette
    reçoit 0 ; une simulation sans remboursement reçoit `horizon + 1`.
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
    """Donner l'année où la moitié des simulations a remboursé, par zone."""
    medians = np.quantile(years, 0.5, axis=1, method="inverted_cdf").astype(int)
    return np.where(
        medians > horizon, f"more than {horizon}", medians.astype(str)
    ).tolist()


def run_scenario(rain: np.ndarray, scenario: Scenario) -> pd.DataFrame:
    """Calculer le solde final et les scénarios de remboursement de chaque zone."""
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
    """Dire si les deux conclusions principales changent dans un autre scénario."""
    last = f"repaid_within_{HORIZON_YEARS}_years"
    conclusions = {
        f"dette restante à la fin de {season(config.RECOVERY_YEAR)}": (
            lambda table: table["balance_2026_mm"] < 0
        ),
        f"dette remboursée en {year_count(HORIZON_YEARS)} dans au moins la moitié des "
        "simulations": lambda table: table[last] >= 0.5,
    }
    lines = []
    for text, test in conclusions.items():
        before, after = test(main).to_numpy(), test(other).to_numpy()
        changed = main["area"][before != after].tolist()
        where = f"changement {in_areas(changed)}" if changed else "aucun changement"
        lines.append(
            f"{text} : {areas(int(after.sum()), len(after))}, contre "
            f"{areas(int(before.sum()), len(before))} dans le scénario principal "
            f"({where})"
        )
    return lines


def print_trends(trends: pd.DataFrame) -> None:
    """Afficher les tests de tendance, un tableau par variable."""
    first, last = season(ALL_YEARS[0]), season(ALL_YEARS[-1])
    for name, table in trends.groupby("variable", sort=False):
        say(f"\nTendance pour {VARIABLES[name]}, de {first} à {last}")
        shown = pd.DataFrame(
            {
                "zone": table["area"].map(area_name),
                "pente (mm par décennie)": table["slope_mm_per_decade"].map(
                    number, digits=1
                ),
                "valeur p": table["p_value"].map(p_text),
                "valeur p corrigée": table["p_adjusted"].map(p_text),
                "conclusion": table["conclusion"].map(CONCLUSIONS),
            }
        )
        print(shown.to_string(index=False))


def p_text(value: float) -> str:
    """Écrire une valeur p, sans afficher 0 pour une valeur très petite."""
    return f"<{NBSP}0,001" if value < 0.001 else number(value, 3)


def print_repayment(table: pd.DataFrame, title: str) -> None:
    """Afficher les soldes et les parts de simulations remboursées."""
    shares = {
        year_count(limit): table[f"repaid_within_{limit}_years"].map(
            percent, short=True
        )
        for limit in REPORTED_YEARS
    }
    shown = pd.DataFrame(
        {
            "zone": table["area"].map(area_name),
            "solde (mm)": table["balance_2026_mm"].map(number),
            "écart moyen (mm)": table["mean_sampled_anomaly_mm"].map(number),
            **shares,
            "durée médiane": table["median_years"].map(median_words),
        }
    )
    say(f"\n{capital(title)}")
    print(shown.to_string(index=False))


def run_statistics(
    rain: np.ndarray, et0: np.ndarray, folder: Path = config.PROCESSED_DIR
) -> None:
    """Calculer, enregistrer et afficher tendances, scénarios et robustesse."""
    require_complete("pluie", rain)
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
        f"Scénarios : part des {number(SIMULATIONS)} simulations où la dette est "
        "remboursée",
    )
    say("écart moyen : écart à la normale moyen des campagnes tirées au hasard.")
    for scenario, table in zip(ALTERNATIVES, others, strict=True):
        print_repayment(table, f"Robustesse : {SCENARIOS[scenario.name]}")
        for line in describe_changes(main, table):
            say(f"- {line}")

    say(
        "\nCe sont des scénarios, pas des prévisions. Ils supposent que les campagnes"
        "\nsont indépendantes et que le passé représente l'avenir. Une dette est"
        "\nremboursée dès que le solde atteint 0 ; une campagne sèche peut ensuite en"
        "\ncréer une nouvelle."
    )
    say(f"trends.csv, repayment.csv et robustness.csv enregistrés dans {folder}")
