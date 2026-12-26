"""Download daily rainfall and temperature from the NASA POWER API."""

import json
import time
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from raindebt import config
from raindebt.config import Area

API_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"

# Expected unit of each requested parameter.
PARAMETERS = {
    "PRECTOTCORR": "mm/day",
    "T2M": "C",
    "T2M_MAX": "C",
    "T2M_MIN": "C",
}
DEFAULT_FILL_VALUE = -999.0

TIMEOUT_SECONDS = 120
PAUSE_SECONDS = 2
RETRY_WAITS_SECONDS = (5, 15, 45, 90)
TEST_DAYS = 10


class FetchError(Exception):
    """A download failed or returned something unexpected."""


def raw_path(area: Area, raw_dir: Path) -> Path:
    """Return the file that holds the raw response of an area."""
    return raw_dir / f"{area.name.lower()}.json"


def server_message(response: requests.Response) -> str:
    """Extract the error text from a failed response."""
    try:
        payload = response.json()
    except requests.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        messages = payload.get("messages") or payload.get("detail")
        if isinstance(messages, list):
            return "; ".join(map(str, messages))
        if messages:
            return str(messages)
    return response.text.strip()[:500] or "(empty response)"


def request_area(
    session: requests.Session, area: Area, start: date, end: date
) -> requests.Response:
    """Request one area, retrying on temporary failures."""
    query = {
        "parameters": ",".join(PARAMETERS),
        "community": "AG",
        "latitude": area.latitude,
        "longitude": area.longitude,
        "start": f"{start:%Y%m%d}",
        "end": f"{end:%Y%m%d}",
        "format": "JSON",
    }
    attempts = len(RETRY_WAITS_SECONDS) + 1
    for attempt, wait in enumerate((*RETRY_WAITS_SECONDS, None), start=1):
        try:
            response = session.get(API_URL, params=query, timeout=TIMEOUT_SECONDS)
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


def parse_payload(payload: Any, start: date, end: date) -> pd.DataFrame:
    """Validate a response and return one row per day, one column per parameter.

    Missing-value markers are left in place.
    """
    expected_days = pd.date_range(start, end).strftime("%Y%m%d")
    columns = {}
    for name, expected_unit in PARAMETERS.items():
        unit = get_object(payload, "parameters", name).get("units")
        if unit != expected_unit:
            raise FetchError(f"{name}: expected unit {expected_unit}, got {unit!r}")

        series = pd.Series(get_object(payload, "properties", "parameter", name))
        absent = expected_days.difference(series.index)
        extra = series.index.difference(expected_days)
        if len(absent) or len(extra):
            raise FetchError(
                f"{name}: expected {len(expected_days)} days from {start} to {end}, "
                f"got {len(series)} ({len(absent)} absent {list(absent[:3])}, "
                f"{len(extra)} unexpected {list(extra[:3])})"
            )
        if not pd.api.types.is_numeric_dtype(series) or series.isna().any():
            invalid = series[pd.to_numeric(series, errors="coerce").isna()]
            raise FetchError(
                f"{name}: expected only numbers, got {invalid.head(3).to_dict()}"
            )
        columns[name] = series.reindex(expected_days)
    return pd.DataFrame(columns)


def download(
    session: requests.Session, area: Area, start: date, end: date
) -> tuple[requests.Response, dict[str, Any], pd.DataFrame]:
    """Download and validate one area."""
    response = request_area(session, area, start, end)
    try:
        payload = response.json()
    except requests.JSONDecodeError as error:
        raise FetchError(
            f"{area.name}: expected JSON, got: {response.text[:200]!r}"
        ) from error
    try:
        frame = parse_payload(payload, start, end)
        read_fill_value(payload)
    except FetchError as error:
        raise FetchError(f"{area.name}: unexpected response, {error}") from error
    return response, payload, frame


def save_atomically(content: bytes, path: Path) -> None:
    """Write to a temporary file, then rename it, so no partial file remains."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    try:
        temporary.write_bytes(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def fetch_all(
    session: requests.Session,
    areas: Sequence[Area] = config.AREAS,
    raw_dir: Path = config.RAW_DIR,
    force: bool = False,
) -> None:
    """Download the study period for each area, one request at a time."""
    requested = False
    for area in areas:
        path = raw_path(area, raw_dir)
        if path.exists() and not force:
            print(f"{area.name}: already downloaded, skipped")
            continue
        if requested:
            time.sleep(PAUSE_SECONDS)
        requested = True
        response, payload, frame = download(
            session, area, config.STUDY_START, config.STUDY_END
        )
        save_atomically(response.content, path)
        missing = int(frame.eq(read_fill_value(payload)).to_numpy().sum())
        print(f"{area.name}: saved {len(frame)} days, {missing} missing values")


def fetch_test(session: requests.Session, area: Area = config.AREAS[0]) -> None:
    """Download a few days for one area and print them without saving."""
    end = config.STUDY_END
    start = end - timedelta(days=TEST_DAYS - 1)
    _, payload, frame = download(session, area, start, end)
    print(f"{area.name}: {len(frame)} days from {start} to {end}")
    print(f"Missing-value marker: {read_fill_value(payload)}")
    print("Units:")
    for name in PARAMETERS:
        print(f"  {name:<12} {payload['parameters'][name]['units']}")
    print(frame.head().to_string())
    print("Test only: nothing was saved.")
