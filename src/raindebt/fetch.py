"""Download daily weather data.

ERA5 (through Open-Meteo) provides rainfall. NASA POWER provides temperature, and a
second rainfall series kept for comparison.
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

POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
ERA5_URL = "https://archive-api.open-meteo.com/v1/archive"

ERA5_RAIN = "precipitation_sum"
ERA5_RAIN_UNIT = "mm"

# Expected unit of each NASA POWER parameter.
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
    """A download failed or returned something unexpected."""


@dataclass(frozen=True, slots=True)
class Source:
    """A weather API: where it is, how to query it and how to read its answer."""

    name: str
    url: str
    folder: str
    pause_seconds: int
    build_query: Callable[[Area, date, date], dict[str, Any]]
    parse: Callable[[Any, date, date], pd.DataFrame]

    def path(self, area: Area, raw_dir: Path) -> Path:
        """Return the file that holds the raw response of an area."""
        return raw_dir / self.folder / f"{area.name.lower()}.json"


def server_message(response: requests.Response) -> str:
    """Extract the error text from a failed response."""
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
    return response.text.strip()[:500] or "(empty response)"


def request_area(
    session: requests.Session, source: Source, area: Area, start: date, end: date
) -> requests.Response:
    """Request one area, retrying on temporary failures."""
    query = source.build_query(area, start, end)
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
                raise FetchError(f"{area.name}: request rejected, {problem}")

        if wait is not None:
            print(f"{area.name}: attempt {attempt}/{attempts} failed ({problem})")
            print(f"{area.name}: retrying in {wait} s")
            time.sleep(wait)

    raise FetchError(f"{area.name}: gave up after {attempts} attempts, {problem}")


def describe(value: Any) -> str:
    """Summarise a JSON value for an error message."""
    if isinstance(value, dict):
        keys = list(value)
        more = ", ..." if len(keys) > 8 else ""
        return f"an object with keys [{', '.join(keys[:8])}{more}]"
    return f"{type(value).__name__} {json.dumps(value)[:100]}"


def get_object(payload: Any, *keys: str) -> dict[str, Any]:
    """Follow keys through nested JSON objects and return the object found."""
    current = payload
    for depth, key in enumerate(keys):
        if not isinstance(current, dict) or key not in current:
            where = ".".join(keys[:depth]) or "the top level"
            raise FetchError(f"expected '{key}' in {where}, got {describe(current)}")
        current = current[key]
    if not isinstance(current, dict):
        raise FetchError(
            f"expected an object at {'.'.join(keys)}, got {describe(current)}"
        )
    return current


def read_fill_value(payload: dict[str, Any]) -> float:
    """Return the missing-value marker given in the header, or the default."""
    header = payload.get("header")
    if not isinstance(header, dict) or "fill_value" not in header:
        return DEFAULT_FILL_VALUE
    try:
        return float(header["fill_value"])
    except (TypeError, ValueError) as error:
        raise FetchError(
            f"header.fill_value is not a number: {describe(header['fill_value'])}"
        ) from error


def require_days(name: str, days: pd.Index, start: date, end: date) -> None:
    """Check that each day of the period is present exactly once."""
    expected = pd.date_range(start, end)
    try:
        dates = pd.DatetimeIndex(pd.to_datetime(days))
    except (TypeError, ValueError) as error:
        raise FetchError(f"{name}: unreadable date, {error}") from error
    absent = expected.difference(dates).strftime("%Y-%m-%d")
    extra = dates.difference(expected).strftime("%Y-%m-%d")
    repeated = int(dates.duplicated().sum())
    if len(absent) or len(extra) or repeated:
        raise FetchError(
            f"{name}: expected {len(expected)} days from {start} to {end}, "
            f"got {len(dates)} ({len(absent)} absent {list(absent[:3])}, "
            f"{len(extra)} unexpected {list(extra[:3])}, {repeated} repeated)"
        )


def require_numbers(name: str, series: pd.Series) -> None:
    """Check that a series holds only numbers."""
    if not pd.api.types.is_numeric_dtype(series) or series.isna().any():
        invalid = series[pd.to_numeric(series, errors="coerce").isna()]
        raise FetchError(
            f"{name}: expected only numbers, got {invalid.head(3).to_dict()}"
        )


def require_unit(name: str, unit: Any, expected: str) -> None:
    """Check the unit announced by the server."""
    if unit != expected:
        raise FetchError(f"{name}: expected unit {expected}, got {unit!r}")


def power_query(area: Area, start: date, end: date) -> dict[str, Any]:
    """Build the NASA POWER query."""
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
    """Validate a NASA POWER response; missing values become NaN."""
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
    """Build the Open-Meteo query, restricted to the ERA5 model."""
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
    """Return ERA5 rain indexed by day text; missing values arrive as null."""
    daily = get_object(payload, "daily")
    days, rain = daily.get("time"), daily.get(ERA5_RAIN)
    if not isinstance(days, list) or not isinstance(rain, list):
        raise FetchError(
            f"expected lists 'time' and '{ERA5_RAIN}' in daily, got {describe(daily)}"
        )
    if len(days) != len(rain):
        raise FetchError(f"got {len(days)} days but {len(rain)} rain values")
    return pd.Series(rain, index=days, name=ERA5_RAIN)


def parse_era5(payload: Any, start: date, end: date) -> pd.DataFrame:
    """Validate an ERA5 response; missing values become NaN."""
    unit = get_object(payload, "daily_units").get(ERA5_RAIN)
    require_unit(ERA5_RAIN, unit, ERA5_RAIN_UNIT)
    series = era5_series(payload)
    require_days(ERA5_RAIN, series.index, start, end)
    require_numbers(ERA5_RAIN, series.dropna())
    return series.astype(float).to_frame()


POWER = Source("NASA POWER", POWER_URL, "", 2, power_query, parse_power)
# Long requests count heavily towards Open-Meteo's limit per minute.
ERA5 = Source("ERA5", ERA5_URL, "era5", 12, era5_query, parse_era5)
SOURCES = (ERA5, POWER)


def download(
    session: requests.Session, source: Source, area: Area, start: date, end: date
) -> tuple[requests.Response, pd.DataFrame]:
    """Download and validate one area."""
    response = request_area(session, source, area, start, end)
    try:
        payload = response.json()
    except requests.JSONDecodeError as error:
        raise FetchError(
            f"{area.name}: expected JSON, got: {response.text[:200]!r}"
        ) from error
    try:
        return response, source.parse(payload, start, end)
    except FetchError as error:
        raise FetchError(f"{area.name}: unexpected response, {error}") from error


def save_atomically(content: bytes, path: Path) -> None:
    """Write to a temporary file, then rename it, so no partial file remains."""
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
    """Download the study period for each area, one request at a time."""
    requested = False
    for area in areas:
        path = source.path(area, raw_dir)
        if path.exists() and not force:
            print(f"{area.name}: already downloaded, skipped")
            continue
        if requested:
            time.sleep(source.pause_seconds)
        requested = True
        response, frame = download(
            session, source, area, config.STUDY_START, config.STUDY_END
        )
        save_atomically(response.content, path)
        missing = int(frame.isna().to_numpy().sum())
        print(f"{area.name}: saved {len(frame)} days, {missing} missing values")


def fetch_all(session: requests.Session, force: bool = False) -> None:
    """Download every source."""
    for source in SOURCES:
        print(f"{source.name}:")
        fetch_source(session, source, force=force)


def fetch_test(session: requests.Session, area: Area = config.AREAS[0]) -> None:
    """Download a few days for one area from each source and save nothing."""
    end = config.STUDY_END
    start = end - timedelta(days=TEST_DAYS - 1)
    units = {ERA5.name: {ERA5_RAIN: ERA5_RAIN_UNIT}, POWER.name: PARAMETERS}
    for source in SOURCES:
        _, frame = download(session, source, area, start, end)
        print(f"{source.name}, {area.name}: {len(frame)} days from {start} to {end}")
        print("Units:", ", ".join(f"{k} {v}" for k, v in units[source.name].items()))
        print(frame.head().to_string(), end="\n\n")
    print("Test only: nothing was saved.")
