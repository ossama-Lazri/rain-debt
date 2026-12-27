"""Tests de la ligne de commande."""

import re

import pytest

from raindebt import __main__ as cli
from raindebt.clean import CleanError


def replace_steps(monkeypatch: pytest.MonkeyPatch, failing: str = "") -> list[str]:
    """Remplacer les trois étapes par des témoins, dont un peut échouer."""
    calls: list[str] = []

    def record(name: str):
        def step(args: object) -> int:
            calls.append(name)
            if name == failing:
                raise CleanError("fichier abîmé")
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
    assert capsys.readouterr().err == "erreur\N{NO-BREAK SPACE}: fichier abîmé\n"


def test_info_lists_the_areas(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["info"]) == 0
    output = capsys.readouterr().out
    assert "Tafilalet" in output
    assert "Zaër" in output
    assert "Période étudiée" in output


def test_help_and_errors_are_in_french(capsys: pytest.CaptureFixture[str]) -> None:
    for arguments in (["--help"], ["fetch", "--help"], ["inconnue"], []):
        with pytest.raises(SystemExit):
            cli.main(arguments)
        captured = capsys.readouterr()
        shown = captured.out + captured.err
        assert shown.count("utilisation") == 1
        assert not re.search(r"\b(usage|show|error|invalid|required)\b", shown)
