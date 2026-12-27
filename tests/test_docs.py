"""Vérifier que la documentation correspond aux tables du dépôt."""

import re
from pathlib import Path

import pandas as pd
import pytest

from raindebt import config, report
from raindebt.french import area_name, number, percent, quantity

README = (config.PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
DICTIONARY = (config.DOCS_DIR / "DICTIONNAIRE_DES_DONNEES.md").read_text(
    encoding="utf-8"
)
METHOD = (config.DOCS_DIR / "METHODE.md").read_text(encoding="utf-8")
FILES = sorted(config.PROCESSED_DIR.glob("*.csv*"))


def documented_columns(file_name: str) -> list[str]:
    """Donner les colonnes décrites dans le dictionnaire pour un fichier."""
    section = DICTIONARY.split(f"\n## {file_name}\n")[1].split("\n## ")[0]
    return re.findall(r"^\| `(\w+)` \|", section, flags=re.MULTILINE)


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_dictionary_lists_every_column_in_order(path: Path) -> None:
    assert documented_columns(path.name) == list(pd.read_csv(path, nrows=0))


def test_readme_table_matches_the_results() -> None:
    tables = report.load_tables(config.PROCESSED_DIR)
    merged = tables["debt"].merge(tables["repayment"], on="area")
    for _, row in merged.iterrows():
        cells = [
            area_name(row["area"]),
            number(row["normal_rain_mm"]),
            number(row["debt_2025_mm"]),
            number(row["debt_2025_months_of_normal_rain"], 1),
            number(row["anomaly_2026_mm"]),
            percent(row["repaid_share"]),
            number(row["remaining_debt_2026_mm"]),
            percent(row["repaid_within_30_years"]),
        ]
        assert f"| {' | '.join(cells)} |" in README


def test_readme_answer_matches_the_results() -> None:
    tables = report.load_tables(config.PROCESSED_DIR)
    answer = " ".join(report.build_answer(tables["debt"], tables["repayment"]))
    assert " ".join(answer.split()) in " ".join(README.split())
    assert " ".join(report.MEDIAN.split()) in " ".join(README.split())


def test_start_year_range_in_the_documents_matches_the_results() -> None:
    table = pd.read_csv(config.PROCESSED_DIR / "start_year.csv")
    assert table["balance_2026_mm"].lt(0).all()
    spread = table.groupby("area")["balance_2026_mm"].agg(["min", "max"])
    area = (spread["max"] - spread["min"]).idxmax()
    low, high = (number(spread.loc[area, column]) for column in ("min", "max"))
    where = f"dans la zone {area_name(area)} que le solde varie le plus : de {low}"
    for document in (README, METHOD):
        text = " ".join(document.split())
        assert " ".join(where.split()) in text
        assert " ".join(quantity(spread.loc[area, "max"]).split()) in text
        assert high in document


@pytest.mark.parametrize("name", ["README.md", "docs/METHODE.md"])
def test_local_links_exist(name: str) -> None:
    document = config.PROJECT_ROOT / name
    links = re.findall(r"\]\((?!https?:|#)([^)#]+)", document.read_text("utf-8"))
    assert links
    assert all((document.parent / link).exists() for link in links)


def test_nasa_statement_is_translated_and_kept_once_in_english() -> None:
    official = "The data was obtained from the National Aeronautics"
    assert METHOD.count(official) == 1
    assert official not in README
    readme = " ".join(README.split())
    assert " ".join(report.POWER_ACKNOWLEDGEMENT.split()) in readme


@pytest.mark.parametrize("text", [README, METHOD, DICTIONARY])
def test_documents_use_french_typography(text: str) -> None:
    prose = re.sub(r"```.*?```|`[^`]*`|\$\$.*?\$\$|\$[^$]*\$", "", text, flags=re.S)
    prose = re.sub(r"## Références.*", "", prose, flags=re.S)
    assert "\N{NARROW NO-BREAK SPACE}" not in prose
    assert "'" not in prose
    assert not re.search(r"\d%| [;?!»]|\w[:;?!](\s|$)", prose, flags=re.M)
