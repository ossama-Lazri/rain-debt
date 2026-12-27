"""Tests des règles de langue et des textes affichés."""

import csv
import io
import json
import re
from html import unescape

import numpy as np
import pandas as pd
import pytest

from raindebt import charts, config, french, page, report
from raindebt.french import NBSP, typeset

PAGE = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
CSV_PATH = config.DOCS_DIR / report.CSV_NAME
SECTIONS = {
    "areas": "zones",
    "repayment": "remboursement",
    "history": "historique",
    "results": "resultats",
    "method": "methode",
}
# Mots anglais courants, sans ceux qui existent aussi en français.
ENGLISH = (
    r"\b(the|of|and|with|from|area|areas|year|years|rain|debt|owed|repaid|repay|"
    r"drought|season|within|select|history|method|download|index of|no data|more than|"
    r"increasing|decreasing|main|baseline|wetter|drier|normal rain|weather|results|"
    r"sorted|share of|key|limits|still|half|median)\b"
)
# Noms propres et licences qui restent en anglais.
KEPT = (
    "Prediction of Worldwide Energy Resource",
    "SIL Open Font License",
    "The Archivo Project Authors",
)


def shown_texts(html: str) -> str:
    """Réunir le texte visible, les attributs lus à voix haute et le JSON."""
    attributes = re.findall(r'(?:aria-label|alt|content|title)="([^"]*)"', html)
    data = re.search(r'type="application/json" id="data">(.*?)</script>', html)
    odds = json.loads(data.group(1))
    body = re.sub(
        r"<style>.*?</style>|<script.*?</script>|<[^>]+>", " ", html, flags=re.S
    )
    messages = [period["title"] for period in odds["odds"].values()]
    texts = [body, *attributes, *messages, *odds["words"].values()]
    text = unescape(" ".join(texts))
    text = re.sub(r"https?://\S+|width=device-width.*?=1", " ", text)
    for name in KEPT:
        text = text.replace(name, " ")
    return text


def test_page_is_declared_in_french() -> None:
    assert '<html lang="fr">' in PAGE
    assert "La sécheresse est finie." in PAGE


def test_page_and_script_show_no_english() -> None:
    assert re.findall(ENGLISH, shown_texts(PAGE), flags=re.I) == []
    script = page.asset("script.js")
    templates = " ".join(re.findall(r"`([^`]*)`", script))
    strings = re.findall(r'"([^"\n]*)"', script)
    sentences = " ".join(word for word in strings if not re.search(r"[#.\[]", word))
    messages = re.sub(r"\$\{[\w.\[\] +-]*\}?", " ", f"{templates} {sentences}")
    assert re.findall(ENGLISH, messages, flags=re.I) == []
    assert "Tableau trié par" in script
    assert "données manquantes" in script


def test_figures_titles_and_descriptions_show_no_english() -> None:
    tables = report.load_tables(config.PROCESSED_DIR)
    texts = [
        charts.ledger_title(tables["debt"]),
        charts.repaid_title(tables["debt"]),
        charts.heatmap_title(tables["annual"]),
        charts.odds_title(tables["repayment"]),
        charts.ledger_alt(tables),
        charts.repaid_alt(tables),
        charts.heatmap_alt(tables),
        charts.odds_alt(tables),
        charts.SOURCE,
    ]
    assert re.findall(ENGLISH, " ".join(texts), flags=re.I) == []


def test_page_typography() -> None:
    text = shown_texts(PAGE)
    assert "\N{NARROW NO-BREAK SPACE}" not in PAGE
    assert "'" not in text
    assert not re.search(r"\d%|\d (%|mm|ans)\b| [:;?!»]|« ", text)
    assert not re.search(r"\d\.\d(?! )", text.replace("4.0", "").replace("1.1", ""))


def test_accented_names_are_shown_and_internal_names_are_not() -> None:
    text = shown_texts(PAGE)
    assert "Zaër" in text and "Saïss" in text
    assert "Zaer" not in text and "Saiss" not in text
    known = {area.name for area in config.AREAS}
    assert set(french.DISPLAY_NAMES) <= known


@pytest.mark.parametrize(
    ("value", "digits", "expected"),
    [
        (1114.4, 0, "1 114"),
        (1234567, 0, "1 234 567"),
        (17.82, 1, "17,8"),
        (-46.2, 0, "\N{MINUS SIGN}46"),
        (-1121, 0, "\N{MINUS SIGN}1 121"),
        (-0.04, 1, "0,0"),
        (np.nan, 0, french.NO_DATA),
    ],
)
def test_number(value: float, digits: int, expected: str) -> None:
    if np.isfinite(value):
        expected = expected.replace(" ", NBSP)
    assert french.number(value, digits) == expected


def test_percent_and_quantity() -> None:
    assert french.percent(0.264) == f"26{NBSP}%"
    assert french.percent(-0.06) == f"\N{MINUS SIGN}6{NBSP}%"
    assert french.percent(0.001) == f"moins de 1{NBSP}%"
    assert french.percent(0.001, short=True) == f"<{NBSP}1{NBSP}%"
    assert french.quantity(1114) == f"1{NBSP}114{NBSP}mm"
    assert french.quantity(np.nan) == french.NO_DATA


def test_typeset() -> None:
    assert typeset("l'an : 5 mm ; « oui » ?") == (
        f"l’an{NBSP}: 5{NBSP}mm{NBSP}; «{NBSP}oui{NBSP}»{NBSP}?"
    )
    assert typeset("de 5 mmol") == "de 5 mmol"


@pytest.mark.parametrize(
    ("count", "total", "expected"),
    [
        (0, 12, "aucune zone n’a"),
        (1, 12, "1 des 12 zones a"),
        (11, 12, "11 des 12 zones ont"),
        (12, 12, "les 12 zones ont"),
        (1, None, "1 zone a"),
        (2, None, "2 zones ont"),
    ],
)
def test_agreement(count: int, total: int | None, expected: str) -> None:
    assert french.areas_verb(count, total, "a", "ont") == expected


def test_zero_and_one_in_whole_sentences() -> None:
    assert french.repay(0, 12) == "aucune zone ne rembourse sa dette"
    assert french.repay(1, 12) == "1 des 12 zones rembourse sa dette"
    assert french.repay(2, 12) == "2 des 12 zones remboursent leur dette"
    assert french.still_in_debt(0, 12) == "aucune zone n’a plus de dette de pluie"
    assert french.areas_verb(0, 12, "a", "ont", negative=True) == "aucune zone n’a"
    assert french.areas_verb(3, 12, "a", "ont", negative=True) == "3 des 12 zones n’ont"


@pytest.mark.parametrize(
    ("shares", "expected"),
    [
        ([0.1, 0.1, 0.1], "Aucune zone ne rembourse sa dette"),
        ([0.9, 0.1, 0.1], "Une seule des 3 zones rembourse sa dette"),
        ([0.9, 0.9, 0.1], "2 des 3 zones remboursent leur dette"),
        ([0.9, 0.9, 0.9], "Les 3 zones remboursent leur dette"),
    ],
)
def test_odds_title_agrees(shares: list[float], expected: str) -> None:
    table = pd.DataFrame({"repaid_within_30_years": shares})
    assert charts.odds_title(table).startswith(expected)


def test_names_in_sentences() -> None:
    assert french.listed(["Zaer"]) == "Zaër"
    assert french.listed(["Zaer", "Saiss", "Abda"]) == "Zaër, Saïss et Abda"
    assert french.in_areas(["Souss"]) == "dans la zone Souss"
    assert french.in_areas(["Souss", "Abda"]) == "dans les zones Souss et Abda"


@pytest.mark.parametrize(
    ("saved", "expected"),
    [("1", "1 an"), ("25", "25 ans"), ("more than 30", "plus de 30 ans")],
)
def test_median_is_translated(saved: str, expected: str) -> None:
    assert french.median_words(saved) == expected.replace(" an", f"{NBSP}an")
    assert french.median_words("0") == french.NO_DEBT


def test_every_internal_value_has_a_translation() -> None:
    tables = report.load_tables(config.PROCESSED_DIR)
    trends = tables["trends"]
    assert set(trends["conclusion"]) <= set(french.CONCLUSIONS)
    assert set(trends["variable"]) <= set(french.VARIABLES)
    assert set(tables["robustness"]["scenario"]) <= set(french.SCENARIOS)
    assert set(tables["rain_source_comparison"]["period"]) <= set(french.PERIODS)
    quality = pd.read_csv(config.PROCESSED_DIR / "quality_report.csv", nrows=0)
    assert set(quality.columns) - {"area"} <= set(french.CHECKS)


def test_new_and_old_links_have_a_target() -> None:
    for old, new in SECTIONS.items():
        section = PAGE.split(f'<section class="wrap" id="{new}"')[1]
        assert f'id="{old}"' in section.split("</section>")[0]
    for area in config.AREAS:
        key = page.slug(area.name)
        panel = PAGE.split(f'id="zone={key}"')[1].split("</article>")[0]
        assert f'id="area={key}"' in panel
    assert not re.search(r'href="#(area|repayment|history|results|method\b)', PAGE)
    assert "(?:zone|area)=" in page.asset("script.js")


def read_csv_cells() -> list[dict[str, str]]:
    """Lire le CSV français sans convertir les valeurs."""
    text = CSV_PATH.read_bytes().decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text), delimiter=";"))


def test_csv_opens_in_french_excel() -> None:
    raw = CSV_PATH.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = read_csv_cells()
    assert len(rows) == 12
    assert "Reste à rembourser (mm)" in rows[0]
    for row in rows:
        numbers = [v for k, v in row.items() if not k.startswith(("Zone", "Durée"))]
        assert all(re.fullmatch(r"-?\d+(,\d+)?", value) for value in numbers)
    assert f'href="{report.CSV_NAME}"' in PAGE


def test_csv_is_up_to_date_and_equals_the_tables() -> None:
    tables = report.load_tables(config.PROCESSED_DIR)
    content = report.build_csv(tables["debt"], tables["repayment"])
    assert CSV_PATH.read_bytes() == content.encode("utf-8-sig")
    merged = tables["debt"].merge(tables["repayment"], on="area")
    columns = {
        "Pluie normale (mm par campagne)": merged["normal_rain_mm"],
        "Dette avant 2025/26 (mm)": merged["debt_2025_mm"],
        "Dette (mois de pluie normale)": merged["debt_2025_months_of_normal_rain"],
        "Dette (m³ par hectare)": merged["debt_2025_m3_per_ha"],
        "Écart à la normale en 2025/26 (mm)": merged["anomaly_2026_mm"],
        "Part remboursée (%)": 100 * merged["repaid_share"],
        "Reste à rembourser (mm)": merged["remaining_debt_2026_mm"],
        **{
            f"Dette remboursée en {limit} ans (% des simulations)": 100
            * merged[f"repaid_within_{limit}_years"]
            for limit in (5, 10, 20, 30)
        },
    }
    rows = read_csv_cells()
    assert [row["Zone"] for row in rows] == [
        french.area_name(name) for name in merged["area"]
    ]
    for name, expected in columns.items():
        values = [float(row[name].replace(",", ".")) for row in rows]
        np.testing.assert_allclose(values, expected, rtol=0, atol=1e-9)
