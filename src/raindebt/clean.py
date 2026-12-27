"""Transformer les fichiers bruts en tables quotidiennes et mensuelles contrôlées.

`rain_mm` est la pluie ERA5. `rain_power_mm` est la pluie NASA POWER, gardée pour
comparaison. Les températures viennent de NASA POWER.
"""

import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from raindebt import config
from raindebt.config import Area
from raindebt.fetch import (
    ERA5,
    POWER,
    FetchError,
    Source,
    era5_series,
    get_object,
    read_fill_value,
)
from raindebt.french import CHECKS, PERIODS, area_name, number, say, season

POWER_COLUMNS = {
    "PRECTOTCORR": "rain_power_mm",
    "T2M": "t_mean",
    "T2M_MAX": "t_max",
    "T2M_MIN": "t_min",
}
RAIN = ["rain_mm", "rain_power_mm"]
TEMPERATURES = ["t_mean", "t_max", "t_min"]
MONTH_KEY = ["area", "hydro_year", "hydro_month"]

MAX_TEMPERATURE_GAP_DAYS = 3
MIN_VALID_RAIN_SHARE = 0.9

# Au-dessus, le total du jour est signalé pour vérification, jamais modifié.
EXTREME_RAIN_MM = 200

# Une forte pluie NASA POWER n'est pas confirmée si ERA5 en a moins que cette part
# sur les trois jours centrés sur elle.
STORM_MM = 50
MIN_SUPPORT_SHARE = 0.2
COMPARISON_PERIODS = {"1982-2019": 1982, "2020-2025": 2020, "2026": 2026}

# ERA5 répond avec le centre d'une maille de 0,25 degré, POWER avec le point exact.
COORDINATE_TOLERANCE = {ERA5.name: 0.25, POWER.name: 0.001}

# Problèmes qui rendent la table quotidienne ambiguë : le traitement s'arrête.
STRUCTURAL_CHECKS = ["duplicate_dates", "outside_period"]


class CleanError(Exception):
    """Les données brutes ne permettent pas d'obtenir des tables fiables."""


def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Construire un objet JSON en refusant les clés répétées, que json écraserait."""
    result = dict(pairs)
    if len(result) != len(pairs):
        keys = pd.Series([key for key, _ in pairs])
        repeated = keys[keys.duplicated()].unique()
        raise CleanError(f"clés en double : {len(repeated)}, dont {repeated[0]}")
    return result


def read_power(payload: dict[str, Any]) -> tuple[pd.DataFrame, float, float]:
    """Donner les valeurs NASA POWER par jour, puis la latitude et la longitude."""
    values = {
        column: get_object(payload, "properties", "parameter", name)
        for name, column in POWER_COLUMNS.items()
    }
    frame = pd.DataFrame(values).astype(float)
    longitude, latitude = get_object(payload, "geometry")["coordinates"][:2]
    return frame.mask(frame.eq(read_fill_value(payload))), latitude, longitude


def read_era5(payload: dict[str, Any]) -> tuple[pd.DataFrame, float, float]:
    """Donner la pluie ERA5 par jour, puis la latitude et la longitude."""
    frame = era5_series(payload).astype(float).to_frame("rain_mm")
    return frame, payload["latitude"], payload["longitude"]


READERS = {ERA5.name: read_era5, POWER.name: read_power}


def load_area(source: Source, area: Area, raw_dir: Path) -> pd.DataFrame:
    """Charger un fichier brut, un jour par ligne, valeurs manquantes en NaN."""
    path = source.path(area, raw_dir)
    if not path.exists():
        raise CleanError(
            f"{path} est introuvable ; lancer d'abord « python -m raindebt fetch »"
        )
    try:
        payload = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=reject_duplicate_keys
        )
        frame, latitude, longitude = READERS[source.name](payload)
        dates = pd.to_datetime(frame.index)
        distance = max(abs(latitude - area.latitude), abs(longitude - area.longitude))
    except (CleanError, FetchError, KeyError, TypeError, ValueError) as error:
        raise CleanError(f"{path} : {type(error).__name__} : {error}") from error

    if distance > COORDINATE_TOLERANCE[source.name]:
        raise CleanError(
            f"{path} : le fichier correspond au point {latitude}, {longitude}, mais "
            f"config.py indique {area.latitude}, {area.longitude} ; lancer "
            "« python -m raindebt fetch --force »"
        )
    return (
        frame.rename_axis("date")
        .reset_index()
        .assign(area=area.name, date=dates)
        .sort_values("date", ignore_index=True)[["area", "date", *frame.columns]]
    )


def load_source(source: Source, areas: Sequence[Area], raw_dir: Path) -> pd.DataFrame:
    """Réunir toutes les zones d'une source dans une table quotidienne."""
    return pd.concat(
        [load_area(source, area, raw_dir) for area in areas], ignore_index=True
    )


def check_dates(daily: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Compter les problèmes de dates par zone. Un jour absent n'a aucune ligne."""
    in_period = daily["date"].between(pd.Timestamp(start), pd.Timestamp(end))
    duplicate = daily.duplicated(["area", "date"])
    expected_days = len(pd.date_range(start, end))
    return (
        daily.assign(
            usable=in_period & ~duplicate, duplicate=duplicate, outside=~in_period
        )
        .groupby("area", sort=False)
        .agg(
            days=("usable", "sum"),
            duplicate_dates=("duplicate", "sum"),
            outside_period=("outside", "sum"),
        )
        .assign(missing_days=lambda report: expected_days - report["days"])
        .drop(columns="days")
        .reset_index()
    )


def unsupported_storms(daily: pd.DataFrame) -> pd.Series:
    """Repérer les fortes pluies NASA POWER absentes d'ERA5 à un jour près."""
    nearby = daily.groupby("area", sort=False)["rain_mm"].transform(
        lambda rain: rain.rolling(3, center=True, min_periods=1).sum()
    )
    power = daily["rain_power_mm"]
    return power.ge(STORM_MM) & nearby.lt(MIN_SUPPORT_SHARE * power)


def check_values(daily: pd.DataFrame) -> pd.DataFrame:
    """Compter les valeurs manquantes ou suspectes par zone."""
    return (
        daily.assign(
            no_rain=daily["rain_mm"].isna(),
            no_power_rain=daily["rain_power_mm"].isna(),
            no_temperature=daily[TEMPERATURES].isna().any(axis="columns"),
            negative=daily[RAIN].lt(0).any(axis="columns"),
            extreme=daily["rain_mm"].gt(EXTREME_RAIN_MM),
            inverted=daily["t_min"].gt(daily["t_max"]),
            unsupported=unsupported_storms(daily),
        )
        .groupby("area", sort=False)
        .agg(
            missing_rain=("no_rain", "sum"),
            missing_power_rain=("no_power_rain", "sum"),
            missing_temperature=("no_temperature", "sum"),
            negative_rain=("negative", "sum"),
            extreme_rain=("extreme", "sum"),
            t_min_above_t_max=("inverted", "sum"),
            power_unsupported_storms=("unsupported", "sum"),
        )
        .reset_index()
    )


def stop_on_structural_problems(report: pd.DataFrame, source: Source) -> None:
    """S'arrêter si des zones ont des dates en double ou hors période."""
    failed = report[report[STRUCTURAL_CHECKS].gt(0).any(axis="columns")]
    if not failed.empty:
        table = failed.assign(area=failed["area"].map(area_name))[
            ["area", *STRUCTURAL_CHECKS]
        ].rename(columns={"area": "zone", **CHECKS})
        raise CleanError(
            f"dates inutilisables dans les données {source.name} :\n"
            f"{table.to_string(index=False)}"
        )


def complete_calendar(
    era5: pd.DataFrame,
    power: pd.DataFrame,
    areas: Sequence[Area],
    start: date,
    end: date,
) -> pd.DataFrame:
    """Réunir les deux sources sur un calendrier complet ; NaN sans donnée."""
    names = [area.name for area in areas]
    return (
        pd.MultiIndex.from_product(
            [names, pd.date_range(start, end)], names=["area", "date"]
        )
        .to_frame(index=False)
        .merge(era5, how="left", on=["area", "date"], validate="one_to_one")
        .merge(power, how="left", on=["area", "date"], validate="one_to_one")
    )


def fill_short_gaps(series: pd.Series) -> pd.Series:
    """Interpoler les trous de 3 jours au plus et laisser les autres.

    Seul, `interpolate(limit=3)` remplirait aussi le début des trous plus longs.
    """
    missing = series.isna()
    gap_length = missing.groupby((~missing).cumsum()).transform("sum")
    return series.interpolate(limit_area="inside").where(
        ~missing | gap_length.le(MAX_TEMPERATURE_GAP_DAYS)
    )


def clean_values(daily: pd.DataFrame) -> pd.DataFrame:
    """Retirer les pluies impossibles et combler les petits trous de température."""
    filled = daily.groupby("area", sort=False)[TEMPERATURES].transform(fill_short_gaps)
    rain = daily[RAIN].where(daily[RAIN].ge(0))
    return daily.assign(**rain, **filled)


def add_hydro_calendar(daily: pd.DataFrame) -> pd.DataFrame:
    """Ajouter la campagne (désignée par sa fin) et son mois (1 = septembre)."""
    month = daily["date"].dt.month
    first = config.HYDRO_YEAR_START_MONTH
    return daily.assign(
        hydro_year=daily["date"].dt.year + month.ge(first).astype(int),
        hydro_month=(month - first) % 12 + 1,
    )


def aggregate_monthly(daily: pd.DataFrame) -> pd.DataFrame:
    """Regrouper par mois ; pluie NaN si trop peu de jours sont valides."""
    return (
        daily.assign(month_length=daily["date"].dt.days_in_month)
        .groupby(MONTH_KEY, sort=False)
        .agg(
            rain_mm=("rain_mm", "sum"),
            t_mean=("t_mean", "mean"),
            t_max=("t_max", "mean"),
            t_min=("t_min", "mean"),
            valid_rain_days=("rain_mm", "count"),
            days_in_month=("month_length", "first"),
            rain_power_mm=("rain_power_mm", "sum"),
            valid_power_days=("rain_power_mm", "count"),
        )
        .reset_index()
        .assign(
            rain_mm=lambda m: m["rain_mm"].where(
                m["valid_rain_days"] >= MIN_VALID_RAIN_SHARE * m["days_in_month"]
            ),
            rain_power_mm=lambda m: m["rain_power_mm"].where(
                m["valid_power_days"] >= MIN_VALID_RAIN_SHARE * m["days_in_month"]
            ),
        )
        .drop(columns="valid_power_days")
    )


def verify_monthly(monthly: pd.DataFrame, areas: int, years: int) -> None:
    """Vérifier le nombre de lignes et l'unicité de chaque mois par zone."""
    expected = areas * years * 12
    if len(monthly) != expected:
        raise CleanError(
            f"lignes mensuelles : {expected} attendues, {len(monthly)} obtenues"
        )
    duplicates = int(monthly.duplicated(MONTH_KEY).sum())
    if duplicates:
        raise CleanError(f"mois en double pour une même zone : {duplicates}")


def add_cleaning_counts(
    report: pd.DataFrame,
    before: pd.DataFrame,
    after: pd.DataFrame,
    monthly: pd.DataFrame,
) -> pd.DataFrame:
    """Ajouter au bilan les températures complétées et les mois écartés."""
    filled = (
        (before[TEMPERATURES].isna() & after[TEMPERATURES].notna())
        .sum(axis="columns")
        .groupby(before["area"])
        .sum()
        .rename("temperatures_filled")
    )
    rejected = (
        monthly["rain_mm"]
        .isna()
        .groupby(monthly["area"])
        .sum()
        .rename("incomplete_months")
    )
    return report.merge(filled, on="area", validate="one_to_one").merge(
        rejected, on="area", validate="one_to_one"
    )


def comparison_period(hydro_year: pd.Series) -> pd.Series:
    """Associer chaque campagne à sa période de comparaison."""
    edges = [*COMPARISON_PERIODS.values(), config.STUDY_YEARS.stop]
    labels = list(COMPARISON_PERIODS)
    return pd.cut(hydro_year, edges, right=False, labels=labels).astype(str)


def compare_rain_sources(daily: pd.DataFrame, monthly: pd.DataFrame) -> pd.DataFrame:
    """Comparer la pluie NASA POWER à ERA5, par zone et par période."""
    key = ["area", "period"]
    storms = (
        daily.assign(
            period=comparison_period(daily["hydro_year"]),
            storm=daily["rain_power_mm"].ge(STORM_MM),
            unsupported=unsupported_storms(daily),
        )
        .groupby(key, sort=False)
        .agg(
            power_storms=("storm", "sum"),
            unsupported_storms=("unsupported", "sum"),
        )
    )
    correlation = (
        monthly.assign(period=comparison_period(monthly["hydro_year"]))
        .groupby(key, sort=False)[RAIN]
        .apply(lambda rain: rain["rain_mm"].corr(rain["rain_power_mm"]))
        .rename("monthly_correlation")
    )
    return storms.merge(correlation, on=key, validate="one_to_one").reset_index()


def summarise_climate(monthly: pd.DataFrame) -> pd.DataFrame:
    """Résumer la pluie et la température par zone, sur les campagnes complètes."""
    return (
        monthly.groupby(["area", "hydro_year"], sort=False)
        .agg(
            rain=("rain_mm", lambda rain: rain.sum(min_count=12)),
            temperature=("t_mean", "mean"),
        )
        .groupby("area", sort=False)
        .agg(
            mean_rain=("rain", "mean"),
            driest_year=("rain", "min"),
            wettest_year=("rain", "max"),
            mean_temp=("temperature", "mean"),
        )
        .round(1)
        .reset_index()
    )


def print_summary(
    daily: pd.DataFrame,
    monthly: pd.DataFrame,
    report: pd.DataFrame,
    comparison: pd.DataFrame,
) -> None:
    """Afficher la taille des tables, les contrôles et les ordres de grandeur."""
    say(f"Lignes quotidiennes : {number(len(daily))}")
    say(f"Lignes mensuelles : {number(len(monthly))}, comme prévu, sans doublon")

    say("\nContrôles de qualité, en nombre de cas par zone")
    counts = report.assign(area=report["area"].map(area_name)).set_index("area")
    print(counts.rename(columns=CHECKS).T.rename_axis(None, axis=1).to_string())

    incomplete = monthly[monthly["rain_mm"].isna()]
    say(f"\nMois sans total de pluie : {len(incomplete)}")
    if not incomplete.empty:
        shown = pd.DataFrame(
            {
                "zone": incomplete["area"].map(area_name),
                "campagne": incomplete["hydro_year"].map(season),
                "mois (1 = septembre)": incomplete["hydro_month"],
                "jours valides": incomplete["valid_rain_days"],
                "jours du mois": incomplete["days_in_month"],
            }
        )
        print(shown.to_string(index=False))

    extreme = daily.loc[daily["rain_mm"].gt(EXTREME_RAIN_MM)]
    say(f"\nJours de plus de {EXTREME_RAIN_MM} mm, gardés tels quels : {len(extreme)}")
    if not extreme.empty:
        shown = pd.DataFrame(
            {
                "zone": extreme["area"].map(area_name),
                "date": extreme["date"].dt.strftime("%d/%m/%Y"),
                "pluie (mm)": extreme["rain_mm"].map(number),
            }
        )
        print(shown.to_string(index=False))

    say(
        "\nPluie NASA POWER comparée à ERA5 "
        f"(forte pluie : {STORM_MM} mm ou plus en un jour)"
    )
    totals = comparison.groupby("period", sort=False).agg(
        storms=("power_storms", "sum"),
        unsupported=("unsupported_storms", "sum"),
        median=("monthly_correlation", "median"),
        lowest=("monthly_correlation", "min"),
    )
    shown = pd.DataFrame(
        {
            "campagnes": totals.index.map(PERIODS),
            "fortes pluies": totals["storms"].to_numpy(),
            "non confirmées": totals["unsupported"].to_numpy(),
            "corrélation médiane": totals["median"].map(number, digits=2).to_numpy(),
            "corrélation minimale": totals["lowest"].map(number, digits=2).to_numpy(),
        }
    )
    print(shown.to_string(index=False))

    say("\nOrdres de grandeur (pluie en mm par campagne, température en °C)")
    climate = summarise_climate(monthly)
    labels = {
        "mean_rain": "pluie moyenne",
        "driest_year": "la plus sèche",
        "wettest_year": "la plus arrosée",
        "mean_temp": "température moyenne",
    }
    shown = pd.DataFrame(
        {label: climate[name].map(number, digits=1) for name, label in labels.items()}
    )
    shown.insert(0, "zone", climate["area"].map(area_name))
    print(shown.to_string(index=False))


def save_tables(
    daily: pd.DataFrame, tables: dict[str, pd.DataFrame], folder: Path
) -> None:
    """Écrire la table quotidienne compressée et les autres CSV."""
    folder.mkdir(parents=True, exist_ok=True)
    options: dict[str, Any] = {"index": False, "float_format": "%.3f"}
    # Une date fixe garde le fichier compressé identique d'une fois à l'autre.
    gzip = {"method": "gzip", "mtime": 0}
    daily.to_csv(folder / "daily.csv.gz", compression=gzip, **options)
    for name, table in tables.items():
        table.to_csv(folder / f"{name}.csv", **options)


def load_checked(
    source: Source, areas: Sequence[Area], raw_dir: Path, start: date, end: date
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Charger une source et s'arrêter si ses dates sont inutilisables."""
    daily = load_source(source, areas, raw_dir)
    dates = check_dates(daily, start, end)
    stop_on_structural_problems(dates, source)
    return daily, dates


def run_clean() -> None:
    """Charger, contrôler, nettoyer, regrouper et enregistrer les données."""
    areas, start, end = config.AREAS, config.STUDY_START, config.STUDY_END

    era5, era5_dates = load_checked(ERA5, areas, config.RAW_DIR, start, end)
    power, power_dates = load_checked(POWER, areas, config.RAW_DIR, start, end)

    complete = complete_calendar(era5, power, areas, start, end)
    daily = complete.pipe(clean_values).pipe(add_hydro_calendar)
    monthly = aggregate_monthly(daily)
    verify_monthly(monthly, len(areas), len(config.STUDY_YEARS))

    report = era5_dates.merge(
        power_dates, on="area", suffixes=("_era5", "_power"), validate="one_to_one"
    ).merge(check_values(complete), on="area", validate="one_to_one")
    report = add_cleaning_counts(report, complete, daily, monthly)
    comparison = compare_rain_sources(daily, monthly)

    tables = {
        "monthly": monthly,
        "quality_report": report,
        "rain_source_comparison": comparison,
    }
    save_tables(daily, tables, config.PROCESSED_DIR)
    print_summary(daily, monthly, report, comparison)
    say(f"\nTables enregistrées dans {config.PROCESSED_DIR}")
