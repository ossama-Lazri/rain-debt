"""Téléchargement des données météo quotidiennes.

ERA5, par Open-Meteo, fournit la pluie. NASA POWER fournit la température et une
seconde série de pluie, gardée pour comparaison.
"""

import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from raindebt import config
from raindebt.config import Area
from raindebt.french import area_name, number, plural, say

POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
ERA5_URL = "https://archive-api.open-meteo.com/v1/archive"

ERA5_RAIN = "precipitation_sum"
ERA5_RAIN_UNIT = "mm"

# Unité attendue pour chaque paramètre de NASA POWER.
PARAMETERS = {
    "PRECTOTCORR": "mm/day",
    "T2M": "C",
    "T2M_MAX": "C",
    "T2M_MIN": "C",
}
DEFAULT_FILL_VALUE = -999.0

TIMEOUT_SECONDS = 120
RETRY_WAITS_SECONDS = (5, 15, 45, 90)
TEST_DAYS = 10


class FetchError(Exception):
    """Un téléchargement a échoué ou a renvoyé un contenu inattendu."""


@dataclass(frozen=True, slots=True)
class Source:
    """Service météo : son adresse, sa requête et la lecture de sa réponse."""

    name: str
    url: str
    folder: str
    pause_seconds: int
    build_query: Callable[[Area, date, date], dict[str, Any]]
    parse: Callable[[Any, date, date], pd.DataFrame]

    def path(self, area: Area, raw_dir: Path) -> Path:
        """Donner le fichier qui contient la réponse brute d'une zone."""
        return raw_dir / self.folder / f"{area.name.lower()}.json"


def server_message(response: requests.Response) -> str:
    """Extraire le message d'erreur d'une réponse en échec."""
    try:
        payload = response.json()
    except requests.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        messages = (
            payload.get("messages") or payload.get("detail") or payload.get("reason")
        )
        if isinstance(messages, list):
            return "; ".join(map(str, messages))
        if messages:
            return str(messages)
    return response.text.strip()[:500] or "(réponse vide)"


def request_area(
    session: requests.Session, source: Source, area: Area, start: date, end: date
) -> requests.Response:
    """Demander une zone, avec de nouveaux essais si l'échec est passager."""
    query = source.build_query(area, start, end)
    name = area_name(area.name)
    attempts = len(RETRY_WAITS_SECONDS) + 1
    for attempt, wait in enumerate((*RETRY_WAITS_SECONDS, None), start=1):
        try:
            response = session.get(source.url, params=query, timeout=TIMEOUT_SECONDS)
        except (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
        ) as error:
            problem = f"{type(error).__name__}: {error}"
        else:
            if response.status_code == 200:
                return response
            problem = f"HTTP {response.status_code}: {server_message(response)}"
            if response.status_code != 429 and response.status_code < 500:
                raise FetchError(f"{name} : demande refusée, {problem}")

        if wait is not None:
            say(f"{name} : échec de l'essai {attempt}/{attempts} ({problem})")
            say(f"{name} : nouvel essai dans {wait} s")
            time.sleep(wait)

    raise FetchError(f"{name} : abandon après {attempts} essais, {problem}")


def describe(value: Any) -> str:
    """Résumer une valeur JSON pour un message d'erreur."""
    if isinstance(value, dict):
        keys = list(value)
        more = ", ..." if len(keys) > 8 else ""
        return f"un objet avec les clés [{', '.join(keys[:8])}{more}]"
    return f"{type(value).__name__} {json.dumps(value)[:100]}"


def get_object(payload: Any, *keys: str) -> dict[str, Any]:
    """Suivre des clés dans des objets JSON imbriqués et donner l'objet trouvé."""
    current = payload
    for depth, key in enumerate(keys):
        if not isinstance(current, dict) or key not in current:
            where = ".".join(keys[:depth]) or "la racine"
            raise FetchError(
                f"« {key} » attendu dans {where}, reçu {describe(current)}"
            )
        current = current[key]
    if not isinstance(current, dict):
        raise FetchError(
            f"objet attendu dans {'.'.join(keys)}, reçu {describe(current)}"
        )
    return current


def read_fill_value(payload: dict[str, Any]) -> float:
    """Donner le code des valeurs manquantes de l'en-tête, ou celui par défaut."""
    header = payload.get("header")
    if not isinstance(header, dict) or "fill_value" not in header:
        return DEFAULT_FILL_VALUE
    try:
        return float(header["fill_value"])
    except (TypeError, ValueError) as error:
        raise FetchError(
            f"header.fill_value n'est pas un nombre : {describe(header['fill_value'])}"
        ) from error


def require_days(name: str, days: pd.Index, start: date, end: date) -> None:
    """Vérifier que chaque jour de la période est présent une seule fois."""
    expected = pd.date_range(start, end)
    try:
        dates = pd.DatetimeIndex(pd.to_datetime(days))
    except (TypeError, ValueError) as error:
        raise FetchError(f"{name} : date illisible, {error}") from error
    absent = expected.difference(dates).strftime("%Y-%m-%d")
    extra = dates.difference(expected).strftime("%Y-%m-%d")
    repeated = int(dates.duplicated().sum())
    if len(absent) or len(extra) or repeated:
        raise FetchError(
            f"{name} : {len(expected)} jours attendus du {start} au {end}, "
            f"{len(dates)} reçus (absents : {len(absent)} {list(absent[:3])}, "
            f"inattendus : {len(extra)} {list(extra[:3])}, en double : {repeated})"
        )


def require_numbers(name: str, series: pd.Series) -> None:
    """Vérifier qu'une série ne contient que des nombres."""
    if not pd.api.types.is_numeric_dtype(series) or series.isna().any():
        invalid = series[pd.to_numeric(series, errors="coerce").isna()]
        raise FetchError(f"{name} : nombres attendus, reçu {invalid.head(3).to_dict()}")


def require_unit(name: str, unit: Any, expected: str) -> None:
    """Vérifier l'unité annoncée par le serveur."""
    if unit != expected:
        raise FetchError(f"{name} : unité {expected} attendue, reçu {unit!r}")


def power_query(area: Area, start: date, end: date) -> dict[str, Any]:
    """Préparer la requête NASA POWER."""
    return {
        "parameters": ",".join(PARAMETERS),
        "community": "AG",
        "latitude": area.latitude,
        "longitude": area.longitude,
        "start": f"{start:%Y%m%d}",
        "end": f"{end:%Y%m%d}",
        "format": "JSON",
    }


def parse_power(payload: Any, start: date, end: date) -> pd.DataFrame:
    """Contrôler une réponse NASA POWER ; les valeurs manquantes sont NaN."""
    columns = {}
    for name, unit in PARAMETERS.items():
        require_unit(name, get_object(payload, "parameters", name).get("units"), unit)
        series = pd.Series(get_object(payload, "properties", "parameter", name))
        require_days(name, series.index, start, end)
        require_numbers(name, series)
        columns[name] = series
    frame = pd.DataFrame(columns)
    return frame.mask(frame.eq(read_fill_value(payload)))


def era5_query(area: Area, start: date, end: date) -> dict[str, Any]:
    """Préparer la requête Open-Meteo, limitée au modèle ERA5."""
    return {
        "latitude": area.latitude,
        "longitude": area.longitude,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": ERA5_RAIN,
        "models": "era5",
        "timezone": "GMT",
    }


def era5_series(payload: Any) -> pd.Series:
    """Donner la pluie ERA5 par jour ; une valeur manquante arrive comme null."""
    daily = get_object(payload, "daily")
    days, rain = daily.get("time"), daily.get(ERA5_RAIN)
    if not isinstance(days, list) or not isinstance(rain, list):
        raise FetchError(
            f"listes « time » et « {ERA5_RAIN} » attendues dans daily, "
            f"reçu {describe(daily)}"
        )
    if len(days) != len(rain):
        raise FetchError(
            f"{len(days)} jours reçus pour {len(rain)} "
            f"{plural(len(rain), 'valeur')} de pluie"
        )
    return pd.Series(rain, index=days, name=ERA5_RAIN)


def parse_era5(payload: Any, start: date, end: date) -> pd.DataFrame:
    """Contrôler une réponse ERA5 ; les valeurs manquantes sont NaN."""
    unit = get_object(payload, "daily_units").get(ERA5_RAIN)
    require_unit(ERA5_RAIN, unit, ERA5_RAIN_UNIT)
    series = era5_series(payload)
    require_days(ERA5_RAIN, series.index, start, end)
    require_numbers(ERA5_RAIN, series.dropna())
    return series.astype(float).to_frame()


POWER = Source("NASA POWER", POWER_URL, "", 2, power_query, parse_power)
# Les longues requêtes pèsent lourd dans la limite par minute d'Open-Meteo.
ERA5 = Source("ERA5", ERA5_URL, "era5", 12, era5_query, parse_era5)
SOURCES = (ERA5, POWER)


def download(
    session: requests.Session, source: Source, area: Area, start: date, end: date
) -> tuple[requests.Response, pd.DataFrame]:
    """Télécharger et contrôler une zone."""
    name = area_name(area.name)
    response = request_area(session, source, area, start, end)
    try:
        payload = response.json()
    except requests.JSONDecodeError as error:
        raise FetchError(
            f"{name} : JSON attendu, reçu {response.text[:200]!r}"
        ) from error
    try:
        return response, source.parse(payload, start, end)
    except FetchError as error:
        raise FetchError(f"{name} : réponse inattendue, {error}") from error


def save_atomically(content: bytes, path: Path) -> None:
    """Écrire un fichier temporaire puis le renommer, pour éviter un fichier partiel."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        temporary.write_bytes(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def fetch_source(
    session: requests.Session,
    source: Source,
    areas: Sequence[Area] = config.AREAS,
    raw_dir: Path = config.RAW_DIR,
    force: bool = False,
) -> None:
    """Télécharger la période étudiée, une zone après l'autre."""
    requested = False
    for area in areas:
        name = area_name(area.name)
        path = source.path(area, raw_dir)
        if path.exists() and not force:
            say(f"{name} : déjà téléchargé")
            continue
        if requested:
            time.sleep(source.pause_seconds)
        requested = True
        response, frame = download(
            session, source, area, config.STUDY_START, config.STUDY_END
        )
        save_atomically(response.content, path)
        missing = int(frame.isna().to_numpy().sum())
        say(
            f"{name} : {number(len(frame))} jours enregistrés, "
            f"valeurs manquantes : {missing}"
        )


def fetch_all(session: requests.Session, force: bool = False) -> None:
    """Télécharger toutes les sources."""
    for source in SOURCES:
        say(f"{source.name} :")
        fetch_source(session, source, force=force)


def fetch_test(session: requests.Session, area: Area = config.AREAS[0]) -> None:
    """Télécharger quelques jours d'une zone, sans rien enregistrer."""
    end = config.STUDY_END
    start = end - timedelta(days=TEST_DAYS - 1)
    units = {ERA5.name: {ERA5_RAIN: ERA5_RAIN_UNIT}, POWER.name: PARAMETERS}
    for source in SOURCES:
        _, frame = download(session, source, area, start, end)
        say(
            f"{source.name}, {area_name(area.name)} : {len(frame)} jours, "
            f"du {start:%d/%m/%Y} au {end:%d/%m/%Y}"
        )
        names = ", ".join(f"{k} {v}" for k, v in units[source.name].items())
        say(f"Unités : {names}")
        print(frame.head().map(number, digits=2).to_string(), end="\n\n")
    say("Simple test : rien n'a été enregistré.")
