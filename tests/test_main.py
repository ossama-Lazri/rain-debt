"""Tests for the command line."""

import pytest

from raindebt import __main__ as cli
from raindebt.clean import CleanError


def replace_steps(monkeypatch: pytest.MonkeyPatch, failing: str = "") -> list[str]:
    """Replace the three steps with recorders, one of which may fail."""
    calls: list[str] = []

    def record(name: str):
        def step(args: object) -> int:
            calls.append(name)
            if name == failing:
                raise CleanError("broken file")
            return 0

        return step

    for name in ("clean", "analyse", "report"):
        monkeypatch.setattr(cli, f"run_{name}", record(name))
    return calls


def test_all_runs_the_three_steps_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = replace_steps(monkeypatch)
    assert cli.main(["all"]) == 0
    assert calls == ["clean", "analyse", "report"]


def test_all_stops_at_the_first_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = replace_steps(monkeypatch, failing="clean")
    assert cli.main(["all"]) == 1
    assert calls == ["clean"]
    assert capsys.readouterr().err == "error: broken file\n"


def test_info_lists_the_areas(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["info"]) == 0
    assert "Tafilalet" in capsys.readouterr().out
