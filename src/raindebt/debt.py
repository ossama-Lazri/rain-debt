"""Dette de pluie depuis septembre 2018 et indices de sécheresse."""

from dataclasses import dataclass
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

from raindebt import config
from raindebt.climate import AREA_NAMES, load_annual_et0, load_rain_cube, year_index
from raindebt.french import area_name, number, repaid_text, say, season

M3_PER_HECTARE_PER_MM = 10

BASELINE = slice(
    year_index(config.BASELINE_YEARS.start), year_index(config.BASELINE_YEARS.stop)
)
DEBT_YEARS = range(config.DROUGHT_YEARS.start, config.RECOVERY_YEAR + 1)
DEBT_PERIOD = slice(year_index(DEBT_YEARS.start), year_index(DEBT_YEARS.stop))


@dataclass(frozen=True, slots=True)
class Debt:
    """Dette de pluie par zone, en mm sauf indication contraire."""

    before: np.ndarray
    recovery_anomaly: np.ndarray
    repaid_share: np.ndarray
    remaining: np.ndarray
    months_of_normal_rain: np.ndarray
    m3_per_hectare: np.ndarray


def baseline_mean(annual: np.ndarray, baseline: slice = BASELINE) -> np.ndarray:
    """Donner la moyenne de référence par zone ; NaN s'il manque une campagne."""
    return annual[:, baseline].mean(axis=1)


def cumulative_balance(anomaly: np.ndarray) -> np.ndarray:
    """Cumuler les écarts à partir de zéro ; un solde négatif est une dette."""
    return np.cumsum(anomaly, axis=1)


def balance_by_start_year(anomaly: np.ndarray) -> np.ndarray:
    """Donner le solde final par zone (lignes) et par début (colonnes)."""
    first, last = year_index(config.START_YEARS.start), year_index(config.RECOVERY_YEAR)
    period = anomaly[:, first : last + 1]
    # Cumuler à rebours donne le total de chaque campagne jusqu'à la dernière.
    totals = cumulative_balance(period[:, ::-1])[:, ::-1]
    return totals[:, : len(config.START_YEARS)]


def compute_debt(anomaly: np.ndarray, normal: np.ndarray) -> Debt:
    """Calculer la dette avec les écarts de la sécheresse et de la dernière campagne.

    La dernière colonne de `anomaly` est la campagne de remboursement. La part
    remboursée est NaN sans dette, négative si cette campagne est plus sèche que la
    normale, et supérieure à 1 si elle apporte plus que la dette.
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
    """Classer chaque ligne à partir de 1 ; rang moyen si égalité, NaN conservé."""
    current, others = values[:, :, np.newaxis], values[:, np.newaxis, :]
    lower = (current > others).sum(axis=2)
    equal = (current == others).sum(axis=2)
    return np.where(np.isnan(values), np.nan, lower + (equal + 1) / 2)


def standardised_index(values: np.ndarray) -> np.ndarray:
    """Convertir en scores normaux ; négatif : plus sec que la médiane."""
    count = np.isfinite(values).sum(axis=1, keepdims=True)
    probability = (average_ranks(values) - 0.44) / (count + 0.12)
    valid = np.isfinite(probability)
    index = np.full_like(probability, np.nan)
    if valid.any():
        inverse_normal = np.vectorize(NormalDist().inv_cdf, otypes=[float])
        index[valid] = inverse_normal(probability[valid])
    return index


def describe_missing(label: str, values: np.ndarray) -> list[str]:
    """Lister les campagnes manquantes de chaque zone concernée."""
    years = np.array([season(year) for year in config.STUDY_YEARS])
    missing = np.isnan(values)
    return [
        f"{label}, {area_name(AREA_NAMES[row])} : {', '.join(years[missing[row]])}"
        for row in np.flatnonzero(missing.any(axis=1))
    ]


def annual_table(columns: dict[str, np.ndarray]) -> pd.DataFrame:
    """Donner une ligne par zone et par campagne."""
    index = pd.MultiIndex.from_product(
        [AREA_NAMES, config.STUDY_YEARS], names=["area", "hydro_year"]
    )
    flat = {name: values.ravel() for name, values in columns.items()}
    return pd.DataFrame(flat, index=index).reset_index()


def debt_table(debt: Debt, normal: np.ndarray) -> pd.DataFrame:
    """Donner une ligne par zone avec sa dette."""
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
    """Donner une ligne par zone et par campagne de début."""
    index = pd.MultiIndex.from_product(
        [AREA_NAMES, config.START_YEARS], names=["area", "start_year"]
    )
    return pd.DataFrame({"balance_2026_mm": balance.ravel()}, index=index).reset_index()


def print_missing(problems: list[str]) -> None:
    """Signaler chaque valeur annuelle manquante, ou leur absence."""
    say(f"Séries annuelles incomplètes : {len(problems)}")
    for problem in problems:
        say(f"  {problem}")


def print_debt(table: pd.DataFrame) -> None:
    """Afficher la dette de chaque zone et la façon de la lire."""
    recovery = season(config.RECOVERY_YEAR)
    shown = pd.DataFrame(
        {
            "zone": table["area"].map(area_name),
            "normale": table["normal_rain_mm"].map(number),
            "dette avant": table["debt_2025_mm"].map(number),
            "mois": table["debt_2025_months_of_normal_rain"].map(number, digits=1),
            "m³/ha": table["debt_2025_m3_per_ha"].map(number),
            "écart": table["anomaly_2026_mm"].map(number),
            "remboursé": [
                repaid_text(debt, share)
                for debt, share in zip(
                    table["debt_2025_mm"], table["repaid_share"], strict=True
                )
            ],
            "reste": table["remaining_debt_2026_mm"].map(number),
        }
    )
    say(f"\nDette de pluie avant {recovery} et remboursement en {recovery} (mm)")
    print(shown.to_string(index=False))
    baseline = config.BASELINE_YEARS
    say(
        f"\nnormale : pluie moyenne par campagne, de {season(baseline[0])} à "
        f"{season(baseline[-1])}."
        "\nmois : dette exprimée en mois de pluie normale."
        f"\nécart : pluie de {recovery} moins la normale."
        "\nremboursé : une valeur négative signifie que la dette a augmenté ;"
        "\n  au-dessus de 100 %, la pluie a apporté plus que la dette."
        "\nreste : reste à rembourser."
    )


def print_start_years(balance: np.ndarray) -> None:
    """Afficher le solde final selon la première campagne comptée."""
    frame = pd.DataFrame(
        balance,
        index=[area_name(name) for name in AREA_NAMES],
        columns=[season(year) for year in config.START_YEARS],
    )
    say(
        f"\nSolde à la fin de {season(config.RECOVERY_YEAR)} selon la première "
        "campagne comptée (mm)"
    )
    print(frame.map(number).to_string())


def print_indices(rain_index: np.ndarray, balance_index: np.ndarray) -> None:
    """Afficher les indices de sécheresse depuis le début de la sécheresse."""
    titles = {
        "Indice de sécheresse, pluie seule": rain_index,
        "Indice de sécheresse, pluie moins ET0": balance_index,
    }
    for title, values in titles.items():
        frame = pd.DataFrame(
            values[:, DEBT_PERIOD],
            index=[area_name(name) for name in AREA_NAMES],
            columns=[season(year) for year in DEBT_YEARS],
        )
        say(f"\n{title} (0 : médiane ; −1 ou moins : sec ; 1 ou plus : arrosé)")
        print(frame.map(number, digits=1).to_string())


def run_analysis(folder: Path = config.PROCESSED_DIR) -> tuple[np.ndarray, np.ndarray]:
    """Calculer, enregistrer et afficher la dette ; donner la pluie et l'ET0."""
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

    print_missing([*describe_missing("pluie", rain), *describe_missing("ET0", et0)])
    print_debt(debts)
    print_start_years(start_balance)
    print_indices(rain_index, balance_index)
    say(
        "\nLa dette de pluie ne mesure que la pluie, pas les barrages ni les nappes "
        "souterraines."
    )
    say(f"annual.csv, debt.csv et start_year.csv enregistrés dans {folder}")
    return rain, et0
