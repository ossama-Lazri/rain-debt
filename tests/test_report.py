"""Tests for the figures and the web page, using small synthetic tables."""

import re
from html import unescape
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from raindebt import charts, config, report
from raindebt.stats import NO_TREND_EVIDENCE, REPORTED_YEARS

NAMES = [area.name for area in config.AREAS]
FIGURES = ["debt_ledger", "drought_heatmap", "repaid_share", "repayment_odds"]


def make_tables() -> dict[str, pd.DataFrame]:
    """Build tables that include missing data, no debt, and extreme repayments."""
    years = list(config.STUDY_YEARS)
    before = np.linspace(100, 1200, 12)
    recovery = 0.3 * before
    recovery[0] = 2 * before[0]  # more than repaid
    recovery[1] = -40.0  # the debt grew
    before[2], recovery[2] = 0.0, 50.0  # no debt
    before[3], recovery[3] = np.nan, np.nan  # missing data
    with np.errstate(divide="ignore", invalid="ignore"):
        share = np.where(before > 0, recovery / before, np.nan)
    remaining = np.maximum(before - recovery, 0)

    annual = pd.DataFrame(
        [(name, year) for name in NAMES for year in years],
        columns=["area", "hydro_year"],
    )
    annual["rain_index"] = np.tile(np.linspace(-2.2, 2.2, len(years)), 12)
    annual["balance_mm"] = np.where(
        annual["hydro_year"] >= 2019, -100.0 * (annual["hydro_year"] - 2018), np.nan
    )
    annual.loc[annual["area"].eq(NAMES[3]), ["rain_index", "balance_mm"]] = np.nan

    chance = np.linspace(0.001, 0.9, 12)
    chance[2], chance[3] = 1.0, np.nan
    median = ["more than 30"] * 6 + ["12"] * 6
    median[2], median[3] = "0", np.nan
    repayment = pd.DataFrame(
        {
            "area": NAMES,
            "scenario": "main",
            "balance_2026_mm": recovery - before,
            **{f"repaid_within_{limit}_years": chance for limit in REPORTED_YEARS},
            "median_years": median,
        }
    )
    return {
        "annual": annual,
        "debt": pd.DataFrame(
            {
                "area": NAMES,
                "normal_rain_mm": 300.0,
                "debt_2025_mm": before,
                "debt_2025_months_of_normal_rain": before / 25,
                "debt_2025_m3_per_ha": before * 10,
                "anomaly_2026_mm": recovery,
                "repaid_share": share,
                "remaining_debt_2026_mm": remaining,
            }
        ),
        "start_year": pd.DataFrame(
            [(name, year, -100.0) for name in NAMES for year in config.START_YEARS],
            columns=["area", "start_year", "balance_2026_mm"],
        ),
        "trends": pd.DataFrame(
            {
                "variable": np.repeat(["rain", "ET0"], 12),
                "area": NAMES * 2,
                "conclusion": [NO_TREND_EVIDENCE] * 12 + ["increasing"] * 12,
            }
        ),
        "repayment": repayment,
        "robustness": pd.concat(
            [repayment, repayment.assign(scenario="baseline 1982-2011")]
        ),
        "rain_source_comparison": pd.DataFrame(
            {
                "area": NAMES[:2],
                "period": ["1982-2019", "2020-2025"],
                "power_storms": [10, 8],
                "unsupported_storms": [1, 6],
            }
        ),
    }


@pytest.fixture(scope="module")
def docs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the report once from synthetic tables."""
    folder = tmp_path_factory.mktemp("processed")
    for name, table in make_tables().items():
        table.to_csv(folder / f"{name}.csv", index=False)
    output = tmp_path_factory.mktemp("docs")
    report.run_report(folder, output)
    return output


def visible_text(page: str) -> str:
    """Return the page text, including alternative texts, without tags or CSS."""
    alternatives = " ".join(re.findall(r'alt="([^"]*)"', page))
    body = re.sub(r"<style>.*?</style>|<[^>]+>", " ", page, flags=re.DOTALL)
    return unescape(f"{body} {alternatives}")


def test_all_files_are_created(docs: Path) -> None:
    assert (docs / "index.html").stat().st_size > 0
    images = sorted((docs / "figures").iterdir())
    assert [image.name for image in images] == [f"{name}.png" for name in FIGURES]
    assert all(image.read_bytes().startswith(b"\x89PNG") for image in images)


def test_every_image_exists_and_has_alternative_text(docs: Path) -> None:
    page = (docs / "index.html").read_text()
    images = re.findall(r'<img src="([^"]+)" alt="([^"]+)"', page)
    assert len(images) == page.count("<img") == 4
    assert all((docs / source).is_file() for source, _ in images)


def test_page_has_no_raw_missing_values(docs: Path) -> None:
    text = visible_text((docs / "index.html").read_text())
    assert not re.search(r"\b(nan|inf|none)\b", text.replace("None of", ""), re.I)
    assert "no data" in text
    assert "no debt" in text
    assert "more than 30 years" in text
    assert "200%" in text


def test_page_is_self_contained(docs: Path) -> None:
    page = (docs / "index.html").read_text()
    assert "<script" not in page
    assert "<link" not in page
    assert "@import" not in page


def test_page_numbers_follow_the_tables(docs: Path) -> None:
    text = visible_text((docs / "index.html").read_text())
    for value in make_tables()["debt"]["debt_2025_mm"].dropna():
        assert f"{value:,.0f}" in text


def test_missing_tables_are_explained(tmp_path: Path) -> None:
    with pytest.raises(report.ReportError, match="raindebt analyse"):
        report.load_tables(tmp_path)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(-1234.4, "\N{MINUS SIGN}1,234"), (-0.2, "0"), (np.nan, "no data")],
)
def test_number(value: float, expected: str) -> None:
    assert charts.number(value) == expected


@pytest.mark.parametrize(
    ("share", "expected"), [(0.0, "0%"), (0.001, "<1%"), (1.5, "150%")]
)
def test_percent(share: float, expected: str) -> None:
    assert charts.percent(share) == expected


@pytest.mark.parametrize(
    ("remaining", "expected"),
    [([5, 5], "All 2"), ([5, 0], "1 of 2"), ([0, 0], "None of the")],
)
def test_ledger_title_follows_the_values(remaining: list[int], expected: str) -> None:
    debt = pd.DataFrame({"remaining_debt_2026_mm": remaining})
    assert charts.ledger_title(debt).startswith(expected)


def test_repaid_title_follows_the_values() -> None:
    debt = pd.DataFrame(
        {
            "area": ["A", "B"],
            "debt_2025_mm": [100.0, 100.0],
            "repaid_share": [0.4, -0.1],
        }
    )
    assert "at most 40%" in charts.repaid_title(debt)
    assert "grew in B" in charts.repaid_title(debt)
    assert "cleared the rain debt in 1 of 2" in charts.repaid_title(
        debt.assign(repaid_share=[1.2, 0.5])
    )
    assert "No area" in charts.repaid_title(debt.assign(debt_2025_mm=0.0))


def make_trends(demand: dict[str, str]) -> pd.DataFrame:
    """Build trends with unclear rain and the given ET0 conclusions."""
    return pd.DataFrame(
        {
            "variable": ["rain"] * len(demand) + ["ET0"] * len(demand),
            "area": list(demand) * 2,
            "conclusion": [NO_TREND_EVIDENCE] * len(demand) + list(demand.values()),
        }
    )


def test_trend_sentence_reports_increases_and_decreases() -> None:
    demand = {
        "Saiss": "increasing",
        "Abda": "decreasing",
        "Souss": "decreasing",
        "Gharb": NO_TREND_EVIDENCE,
    }
    sentence = report.trend_sentence(make_trends(demand))
    assert "increasing in 1 of 4 areas and decreasing in Abda and Souss" in sentence
    assert "Gharb" not in sentence
    assert "Abda probably includes sea, so its result is uncertain" in sentence


def test_trend_sentence_warns_about_sea_only_when_abda_decreases() -> None:
    other = report.trend_sentence(
        make_trends({"Abda": "increasing", "Souss": "decreasing"})
    )
    assert "decreasing in Souss" in other
    assert "sea" not in other
    none = report.trend_sentence(make_trends({"Abda": NO_TREND_EVIDENCE}))
    assert "decreasing" not in none


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        ([-5.0, -10.0], "all 2 areas are in debt"),
        ([5.0, 10.0], "1 of 2 areas are in debt"),
        ([5.0, -10.0], "between 1 and 2 of 2 areas are in debt"),
    ],
)
def test_start_year_sentence_follows_the_values(
    second: list[float], expected: str
) -> None:
    table = pd.DataFrame(
        {
            "area": ["A", "A", "B", "B"],
            "start_year": [2015, 2020] * 2,
            "balance_2026_mm": [-300.0, -100.0, *second],
        }
    )
    sentence = report.start_year_sentence(table)
    assert expected in sentence
    assert "balance of A varies most, from \N{MINUS SIGN}300 to" in sentence


def test_title_wrapping_leaves_no_single_word() -> None:
    lines = charts.wrap_title("one two three four five six seven", 28)
    assert len(lines) == 2
    assert len(lines[-1].split()) > 1
