"""Checks that the documentation matches the committed result tables."""

import re
from pathlib import Path

import pandas as pd
import pytest

from raindebt import config, report
from raindebt.charts import number, percent

README = (config.PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
DICTIONARY = (config.DOCS_DIR / "DATA_DICTIONARY.md").read_text(encoding="utf-8")
FILES = sorted(config.PROCESSED_DIR.glob("*.csv*"))


def documented_columns(file_name: str) -> list[str]:
    """Return the columns listed in the dictionary for one file."""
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
            row["area"],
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
    assert answer in " ".join(README.split())


def test_start_year_range_in_the_documents_matches_the_results() -> None:
    table = pd.read_csv(config.PROCESSED_DIR / "start_year.csv")
    assert table["balance_2026_mm"].lt(0).all()
    spread = table.groupby("area")["balance_2026_mm"].agg(["min", "max"])
    area = (spread["max"] - spread["min"]).idxmax()
    low, high = (number(spread.loc[area, column]) for column in ("min", "max"))
    method = (config.DOCS_DIR / "METHOD.md").read_text(encoding="utf-8")
    for document in (README, method):
        assert f"balance of {area} varies most, from {low}" in " ".join(
            document.split()
        )
        assert f"{high} mm" in document


@pytest.mark.parametrize("name", ["README.md", "docs/METHOD.md"])
def test_local_links_exist(name: str) -> None:
    document = config.PROJECT_ROOT / name
    links = re.findall(r"\]\((?!https?:|#)([^)#]+)", document.read_text("utf-8"))
    assert links
    assert all((document.parent / link).exists() for link in links)
