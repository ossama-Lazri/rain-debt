"""Tests du téléchargement, avec de fausses réponses seulement."""

import io
import json
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import requests

from raindebt import config, fetch

AREA = config.AREAS[0]
START, END = date(2026, 8, 29), date(2026, 8, 31)


class FakeSession:
    """Donner des réponses préparées et noter chaque requête."""

    def __init__(self, *results: requests.Response | Exception) -> None:
        self.results = list(results)
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, params: dict[str, Any], timeout: int) -> requests.Response:
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def make_payload(start: date = START, end: date = END) -> dict[str, Any]:
    days = pd.date_range(start, end).strftime("%Y%m%d")
    return {
        "properties": {
            "parameter": {name: dict.fromkeys(days, 1.5) for name in fetch.PARAMETERS}
        },
        "header": {"fill_value": -999.0},
        "parameters": {name: {"units": u} for name, u in fetch.PARAMETERS.items()},
    }


def make_era5_payload(start: date = START, end: date = END) -> dict[str, Any]:
    days = pd.date_range(start, end).strftime("%Y-%m-%d").tolist()
    return {
        "daily_units": {"precipitation_sum": "mm"},
        "daily": {"time": days, "precipitation_sum": [1.5] * len(days)},
    }


def make_response(payload: Any, status: int = 200) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.raw = io.BytesIO(json.dumps(payload).encode())
    return response


@pytest.fixture(autouse=True)
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Noter les attentes sans attendre, et raccourcir la période étudiée."""
    recorded: list[float] = []
    monkeypatch.setattr(fetch.time, "sleep", recorded.append)
    monkeypatch.setattr(config, "STUDY_START", START)
    monkeypatch.setattr(config, "STUDY_END", END)
    return recorded


def test_success_saves_each_area(tmp_path: Path, waits: list[float]) -> None:
    session = FakeSession(make_response(make_payload()), make_response(make_payload()))
    fetch.fetch_source(session, fetch.POWER, config.AREAS[:2], tmp_path)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["gharb.json", "loukkos.json"]
    assert json.loads((tmp_path / "loukkos.json").read_text()) == make_payload()
    assert waits == [fetch.POWER.pause_seconds]
    assert session.calls[0] == {
        "url": fetch.POWER_URL,
        "timeout": 120,
        "params": {
            "parameters": "PRECTOTCORR,T2M,T2M_MAX,T2M_MIN",
            "community": "AG",
            "latitude": 35.19,
            "longitude": -6.15,
            "start": "20260829",
            "end": "20260831",
            "format": "JSON",
        },
    }


@pytest.mark.parametrize(
    "failure",
    [
        make_response({"messages": ["Too many requests"]}, 429),
        make_response({"messages": ["Unavailable"]}, 503),
        requests.ConnectionError("connection reset"),
        requests.ReadTimeout("timed out"),
    ],
    ids=["429", "503", "connection", "timeout"],
)
def test_retry_after_temporary_failure(
    failure: requests.Response | Exception, tmp_path: Path, waits: list[float]
) -> None:
    session = FakeSession(failure, make_response(make_payload()))
    fetch.fetch_source(session, fetch.POWER, [AREA], tmp_path)

    assert len(session.calls) == 2
    assert waits == [fetch.RETRY_WAITS_SECONDS[0]]
    assert fetch.POWER.path(AREA, tmp_path).exists()


def test_gives_up_after_increasing_waits(tmp_path: Path, waits: list[float]) -> None:
    failures = [make_response({}, 429) for _ in range(5)]
    with pytest.raises(fetch.FetchError, match="abandon après 5 essais"):
        fetch.fetch_source(FakeSession(*failures), fetch.POWER, [AREA], tmp_path)

    assert waits == list(fetch.RETRY_WAITS_SECONDS)
    assert waits == sorted(set(waits))


def test_422_shows_message_and_stops(tmp_path: Path, waits: list[float]) -> None:
    session = FakeSession(make_response({"messages": ["Bad latitude"]}, 422))
    with pytest.raises(fetch.FetchError, match="HTTP 422: Bad latitude"):
        fetch.fetch_source(session, fetch.POWER, config.AREAS, tmp_path)

    assert len(session.calls) == 1
    assert waits == []
    assert list(tmp_path.iterdir()) == []


def test_existing_file_is_skipped_unless_forced(tmp_path: Path) -> None:
    path = fetch.POWER.path(AREA, tmp_path)
    path.write_text("existing")

    session = FakeSession(make_response(make_payload()))
    fetch.fetch_source(session, fetch.POWER, [AREA], tmp_path)
    assert session.calls == []
    assert path.read_text() == "existing"

    fetch.fetch_source(session, fetch.POWER, [AREA], tmp_path, force=True)
    assert len(session.calls) == 1
    assert json.loads(path.read_text()) == make_payload()


def missing_parameter(payload: dict[str, Any]) -> None:
    del payload["properties"]["parameter"]["T2M"]


def missing_day(payload: dict[str, Any]) -> None:
    del payload["properties"]["parameter"]["T2M"]["20260830"]


def text_value(payload: dict[str, Any]) -> None:
    payload["properties"]["parameter"]["T2M"]["20260830"] = "warm"


def null_value(payload: dict[str, Any]) -> None:
    payload["properties"]["parameter"]["T2M"]["20260830"] = None


def other_unit(payload: dict[str, Any]) -> None:
    payload["parameters"]["PRECTOTCORR"]["units"] = "inches"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (missing_parameter, "« T2M » attendu dans properties.parameter"),
        (missing_day, "absents : 1 .'2026-08-30'"),
        (text_value, "nombres attendus, reçu .*warm"),
        (null_value, "nombres attendus"),
        (other_unit, "unité mm/day attendue, reçu 'inches'"),
    ],
)
def test_unexpected_structure_is_not_saved(
    change: Any, message: str, tmp_path: Path
) -> None:
    payload = make_payload()
    change(payload)
    with pytest.raises(fetch.FetchError, match=message):
        fetch.fetch_source(
            FakeSession(make_response(payload)), fetch.POWER, [AREA], tmp_path
        )
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("payload", "expected"),
    [({"header": {"fill_value": -99}}, -99.0), ({"header": {}}, -999.0), ({}, -999.0)],
)
def test_fill_value(payload: dict[str, Any], expected: float) -> None:
    assert fetch.read_fill_value(payload) == expected


def test_era5_is_saved_in_its_own_folder(tmp_path: Path) -> None:
    session = FakeSession(make_response(make_era5_payload()))
    fetch.fetch_source(session, fetch.ERA5, [AREA], tmp_path)

    saved = json.loads((tmp_path / "era5" / "loukkos.json").read_text())
    assert saved == make_era5_payload()
    assert session.calls[0]["url"] == fetch.ERA5_URL
    assert session.calls[0]["params"]["models"] == "era5"
    assert session.calls[0]["params"]["start_date"] == "2026-08-29"


def test_era5_null_is_a_missing_value() -> None:
    payload = make_era5_payload()
    payload["daily"]["precipitation_sum"][1] = None
    frame = fetch.parse_era5(payload, START, END)
    assert frame["precipitation_sum"].isna().tolist() == [False, True, False]


@pytest.mark.parametrize(
    ("section", "key", "value", "message"),
    [
        ("daily_units", "precipitation_sum", "inch", "unité mm attendue, reçu 'inch'"),
        ("daily", "precipitation_sum", [1.0], "3 jours reçus pour 1 valeur de pluie"),
        ("daily", "precipitation_sum", [1.0, "wet", 2.0], "nombres attendus"),
        ("daily", "time", None, "listes .* attendues"),
        ("daily", "time", ["2026-08-29", "2026-08-29", "2026-08-31"], "en double : 1"),
    ],
)
def test_unexpected_era5_structure_is_rejected(
    section: str, key: str, value: Any, message: str
) -> None:
    payload = make_era5_payload()
    payload[section][key] = value
    with pytest.raises(fetch.FetchError, match=message):
        fetch.parse_era5(payload, START, END)


def test_era5_error_reason_is_shown(tmp_path: Path) -> None:
    session = FakeSession(make_response({"error": True, "reason": "Bad date"}, 400))
    with pytest.raises(fetch.FetchError, match="HTTP 400: Bad date"):
        fetch.fetch_source(session, fetch.ERA5, [AREA], tmp_path)


def test_test_mode_saves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    start = date(2026, 8, 22)
    session = FakeSession(
        make_response(make_era5_payload(start, END)),
        make_response(make_payload(start, END)),
    )
    fetch.fetch_test(session)

    output = capsys.readouterr().out
    assert output.count("10\N{NO-BREAK SPACE}jours") == 2
    assert "precipitation_sum mm" in output
    assert "PRECTOTCORR mm/day" in output
    assert list(tmp_path.iterdir()) == []
