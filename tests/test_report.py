"""Tests des figures, de la page web et du CSV, surtout sur des tables fictives."""

import json
import re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from raindebt import charts, config, page, report
from raindebt.french import NO_DATA, area_name, number, percent, quantity, typeset
from raindebt.stats import NO_TREND_EVIDENCE, REPORTED_YEARS

NAMES = [area.name for area in config.AREAS]
INTERNAL = {area_name(name): name for name in NAMES}
FIGURES = ["debt_ledger", "drought_heatmap", "repaid_share", "repayment_odds"]


def make_tables() -> dict[str, pd.DataFrame]:
    """Créer des tables avec données manquantes, sans dette ou trop remboursées."""
    years = list(config.STUDY_YEARS)
    before = np.linspace(100, 1200, 12)
    recovery = 0.3 * before
    recovery[0] = 2 * before[0]  # plus que remboursé
    recovery[1] = -40.0  # la dette a augmenté
    before[2], recovery[2] = 0.0, 50.0  # pas de dette
    before[3], recovery[3] = np.nan, np.nan  # données manquantes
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
    """Construire une fois le rapport avec les tables fictives."""
    folder = tmp_path_factory.mktemp("processed")
    for name, table in make_tables().items():
        table.to_csv(folder / f"{name}.csv", index=False)
    output = tmp_path_factory.mktemp("docs")
    report.run_report(folder, output)
    return output


def visible_text(html: str) -> str:
    """Donner le texte de la page, sans balises, styles ni scripts."""
    hidden = r"<style>.*?</style>|<script.*?</script>|<[^>]+>"
    return unescape(re.sub(hidden, " ", html, flags=re.DOTALL))


class Tags(HTMLParser):
    """Relever chaque balise avec ses attributs."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.found: list[tuple[str, dict[str, str | None]]] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.found.append((tag, dict(attrs)))

    def named(self, name: str) -> list[dict[str, str | None]]:
        return [attributes for tag, attributes in self.found if tag == name]


def embedded_data(html: str) -> dict:
    """Lire le JSON de la page."""
    found = re.findall(
        r'<script type="application/json" id="data">(.*?)</script>', html
    )
    assert len(found) == 1
    return json.loads(found[0])


@pytest.fixture(scope="module")
def html(docs: Path) -> str:
    """Donner la page produite."""
    return (docs / "index.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def published() -> dict[str, pd.DataFrame]:
    """Charger les tables de résultats du dépôt."""
    return report.load_tables(config.PROCESSED_DIR)


@pytest.fixture(scope="module")
def real_page(published: dict[str, pd.DataFrame]) -> str:
    """Construire la page avec les tables du dépôt, sans dessiner les figures."""
    chart = charts.Chart("debt_ledger.png", charts.ledger_title(published["debt"]), "x")
    return report.build_page(published, [chart])


def test_all_files_are_created(docs: Path) -> None:
    assert (docs / "index.html").stat().st_size > 0
    images = sorted((docs / "figures").iterdir())
    assert [image.name for image in images] == [f"{name}.png" for name in FIGURES]
    assert all(image.read_bytes().startswith(b"\x89PNG") for image in images)


def test_page_does_not_load_the_figures(html: str) -> None:
    assert not Tags(html).named("img")


def test_page_has_no_raw_missing_values(html: str) -> None:
    text = visible_text(html)
    assert not re.search(r"\b(nan|inf|none|undefined)\b", text, re.I)
    for words in (
        "données manquantes",
        "pas de dette",
        "plus de 30\N{NO-BREAK SPACE}ans",
        "200\N{NO-BREAK SPACE}%",
        "Dette remboursée",
    ):
        assert words in text
    assert "La dette a augmenté de 40\N{NO-BREAK SPACE}mm" in text
    assert "nan" not in " ".join(re.findall(r'style="([^"]*)"', html))


def test_page_loads_nothing_from_outside(html: str) -> None:
    tags = Tags(html)
    assert not [script for script in tags.named("script") if "src" in script]
    for name in ("img", "iframe", "object", "embed", "video", "audio", "source"):
        assert not tags.named(name)
    links = {link["rel"]: link["href"] for link in tags.named("link")}
    assert links.pop("icon").startswith("data:image/svg+xml,")
    assert links == {"preload": "fonts/archivo.woff2"}
    style = page.asset("style.css")
    assert re.findall(r"url\(([^)]*)\)", style) == ['"fonts/archivo.woff2"']
    assert "@import" not in style
    assert not re.search(
        r"fetch\(|XMLHttpRequest|import\(|https?:|cookie", page.asset("script.js")
    )


def test_ids_are_unique_and_every_local_link_has_a_target(html: str) -> None:
    tags = Tags(html)
    ids = [attributes["id"] for _, attributes in tags.found if "id" in attributes]
    assert len(ids) == len(set(ids))
    targets = [a["href"][1:] for a in tags.named("a") if a["href"].startswith("#")]
    assert len(targets) > 24
    assert set(targets) <= set(ids)


def test_headings_do_not_skip_a_level(html: str) -> None:
    levels = [int(tag[1]) for tag, _ in Tags(html).found if re.fullmatch("h[1-6]", tag)]
    assert levels[0] == 1
    assert levels.count(1) == 1
    assert all(
        after - before <= 1 for before, after in zip(levels, levels[1:], strict=False)
    )


def test_everything_is_in_the_page_without_javascript(real_page: str) -> None:
    assert real_page.count('<li><a href="#zone=') == 24
    assert real_page.count("<article") == real_page.count("data-odds=") == 12
    assert len(re.findall(r'<td[^>]*style="--i:', real_page)) == 12 * 45


def test_results_table_matches_the_files(
    real_page: str, published: dict[str, pd.DataFrame]
) -> None:
    results = re.search(r'<table class="results">.*?</table>', real_page, re.DOTALL)
    rows = re.findall(r"<tr><th scope=\"row\".*?</tr>", results.group())
    debt = published["debt"].set_index("area")
    repayment = published["repayment"].set_index("area")
    columns = [name for name in debt.columns if name != "remaining_debt_2026_mm"]
    order = []
    for row in rows:
        shown = re.search(r'data-v="([^"]*)">', row).group(1)
        area = INTERNAL[shown]
        values = [float(v) for v in re.findall(r'<td data-v="([^"]*)"', row)]
        expected = [
            *debt.loc[area, columns],
            debt.loc[area, "remaining_debt_2026_mm"],
            repayment.loc[area, "repaid_within_30_years"],
        ]
        np.testing.assert_allclose(values[:-1], expected, rtol=1e-5)
        order.append(area_name(area))
    owed = debt["remaining_debt_2026_mm"]
    assert order == [
        area_name(area) for area in owed.sort_values(ascending=False).index
    ]


def test_hero_bars_match_the_files(
    real_page: str, published: dict[str, pd.DataFrame]
) -> None:
    debt = published["debt"].set_index("area")
    scale = debt[["debt_2025_mm", "remaining_debt_2026_mm"]].max().max()
    hero = real_page.split('<ol class="wells"')[1].split("</ol>")[0]
    items = hero.split("</li>")[:-1]
    assert len(items) == 12
    for item in items:
        area = INTERNAL[re.search(r'class="name">([^<]*)', item).group(1)]
        size = {
            name: float(value) * scale
            for name, value in re.findall(r'<i class="(\w+)" style="--s:([\d.]+)', item)
        }
        before, after = debt.loc[area, ["debt_2025_mm", "remaining_debt_2026_mm"]]
        assert size["owed"] + size.get("back", 0) == pytest.approx(before, abs=0.2)
        assert size["owed"] + size.get("grew", 0) == pytest.approx(after, abs=0.2)
        assert quantity(after) in item


def test_hero_explains_that_areas_can_be_selected(real_page: str) -> None:
    hero = real_page.split('<div class="depth">')[1].split("</header>")[0]
    assert hero.count("Choisir une zone pour voir son historique.") == 1
    assert ".wells a:focus-visible .name" in page.asset("style.css")


def test_balance_and_history_match_the_annual_table(
    real_page: str, published: dict[str, pd.DataFrame]
) -> None:
    annual = published["annual"]
    for area, table in annual.groupby("area"):
        key = page.slug(area)
        panel = real_page.split(f'data-panel="{key}"')[1].split("</article>")[0]
        balance = table["balance_mm"].dropna()
        assert re.findall(r"<b>([^<]*)</b>", panel) == [*map(number, balance)]
        row = real_page.split(f'data-row="{key}"')[1].split("</tr>")[0]
        shown = re.findall(r"<td[^>]*>([^<]*)</td>", row)
        assert shown == [number(value, 1) for value in table["rain_index"]]


def test_embedded_odds_match_the_file(
    real_page: str, published: dict[str, pd.DataFrame]
) -> None:
    data = embedded_data(real_page)
    repayment = published["repayment"].copy()
    repayment.index = repayment["area"].map(page.slug)
    assert [int(years) for years in data["odds"]] == list(REPORTED_YEARS)
    for years, period in data["odds"].items():
        shares = [share for _, share, _ in period["rows"]]
        assert shares == sorted(shares, reverse=True)
        column = repayment[f"repaid_within_{years}_years"]
        assert {area: share for area, share, _ in period["rows"]} == column.to_dict()
        assert f"en {years}\N{NO-BREAK SPACE}ans" in period["title"]
    assert data["start"] == page.slug(
        published["debt"].set_index("area")["remaining_debt_2026_mm"].idxmax()
    )


def test_embedded_json_is_valid_with_missing_values(html: str) -> None:
    data = embedded_data(html)
    assert len(data["areas"]) == 12
    assert [page.slug(NAMES[3]), 0.0, NO_DATA] in data["odds"]["30"]["rows"]


def test_inserted_text_is_escaped() -> None:
    hostile = "</script><img src=x>&"
    encoded = page.safe_json({"name": hostile})
    assert not re.search("[<>&]", encoded)
    assert json.loads(encoded) == {"name": hostile}
    tables = make_tables()
    for table in tables.values():
        if "area" in table:
            table["area"] = table["area"].replace(NAMES[5], hostile)
    built = report.build_page(tables, [charts.Chart("a.png", hostile, hostile)])
    assert "<img" not in built
    assert "&lt;/script&gt;&lt;img src=x&gt;&amp;" in built


@pytest.mark.parametrize(
    ("before", "after", "share", "note", "parts"),
    [
        (100.0, 70.0, 0.3, "Remboursé : 30 %", ["owed", "back"]),
        (100.0, 0.0, 1.4, "Dette remboursée", ["back"]),
        (100.0, 120.0, -0.2, "La dette a augmenté de 20 mm", ["owed", "grew"]),
        (0.0, 0.0, np.nan, "pas de dette", []),
        (0.0, 15.0, np.nan, "Nouvelle dette de 15 mm", ["grew"]),
        (np.nan, np.nan, np.nan, NO_DATA, []),
    ],
)
def test_special_cases(
    before: float, after: float, share: float, note: str, parts: list[str]
) -> None:
    assert page.change_note(before, after, share) == typeset(note)
    drawn = page.bars(before, after, 200.0)
    assert re.findall(r'class="(\w+)"', drawn) == parts
    row = pd.Series(
        {
            "area": "A",
            "debt_2025_mm": before,
            "remaining_debt_2026_mm": after,
            "repaid_share": share,
            "debt_2025_months_of_normal_rain": before / 10,
        }
    )
    sentence = page.area_sentence(row)
    assert "nan" not in sentence
    assert ("Il reste" in sentence) == note.startswith("Remboursé")
    assert ("la dette a augmenté" in sentence) == note.startswith("La dette")


@pytest.mark.parametrize(
    ("remaining", "expected"),
    [
        ([5.0, 5.0], "La dette de pluie, non."),
        ([5.0, 0.0], "1 des 2 zones a encore une dette."),
        ([0.0, 0.0], "La dette de pluie est remboursée."),
        ([5.0, np.nan], "La dette de pluie, non."),
    ],
)
def test_headline_follows_the_values(remaining: list[float], expected: str) -> None:
    debt = pd.DataFrame({"remaining_debt_2026_mm": remaining})
    assert page.build_headline(debt)[1] == expected


@pytest.mark.parametrize(
    ("share", "expected"),
    [
        (0.264, "n'a remboursé que 26 % de la dette"),
        (0.5, "2025/26 a remboursé 50 % de la dette"),
        (1.2, "2025/26 a remboursé 120 % de la dette"),
        (np.nan, "ont encore une dette de pluie après la campagne agricole 2025/26."),
    ],
)
def test_lead_follows_the_values(share: float, expected: str) -> None:
    debt = pd.DataFrame({"remaining_debt_2026_mm": [5.0, 5.0], "repaid_share": share})
    lead = page.build_lead(debt)
    assert typeset(expected) in lead
    assert ("(médiane)" in lead) == np.isfinite(share)


def test_terms_are_explained_in_their_place(real_page: str) -> None:
    hero = real_page.split('<div class="depth">')[0]
    assert "Une campagne agricole va du 1er septembre au 31 août." in hero
    assert report.MEDIAN not in hero
    details = real_page.split("La question et la réponse complète</summary>")[1]
    assert report.MEDIAN in details.split("</details>")[0]


def test_balance_above_normal_is_drawn_above_the_line() -> None:
    values = [50.0, -100.0, -50.0, -150.0, -100.0, -120.0, -100.0, -40.0]
    chart = page.balance_chart(pd.Series(values, index=range(2019, 2027)))
    assert typeset("Dette la plus forte : 150 mm, à la fin de 2021/22") in chart
    assert chart.count('class="plus"') == 1
    assert '<i class="plus" style="--s:0.2500">' in chart
    assert "jamais passé sous la normale" in page.balance_chart(
        pd.Series([10.0] * 8, index=range(2019, 2027))
    )


def test_panel_says_in_words_that_the_debt_grew(real_page: str) -> None:
    panel = real_page.split('data-panel="moulouya"')[1].split("</article>")[0]
    assert "<dd>Rien, la dette a augmenté</dd>" in panel
    assert "la dette a augmenté et atteint" in panel


def test_every_limit_and_credit_is_kept(
    real_page: str, published: dict[str, pd.DataFrame]
) -> None:
    text = " ".join(visible_text(real_page).split())
    sentences = [
        *[limit for _, limit in report.KEY_LIMITS],
        *report.build_limits(published),
        *report.build_method(),
        *report.build_answer(published["debt"], published["repayment"]),
        report.trend_sentence(published["trends"]),
        report.QUESTION,
        report.MEDIAN,
        report.POWER_ACKNOWLEDGEMENT,
        "Données météo par Open-Meteo.com",
        "CC BY 4.0",
        "Archivo",
        "SIL Open Font License",
    ]
    for sentence in sentences:
        assert " ".join(typeset(sentence).split()) in text


def test_font_and_licence_exist_and_sizes_stay_small(real_page: str) -> None:
    font = config.DOCS_DIR / "fonts" / "archivo.woff2"
    assert font.read_bytes().startswith(b"wOF2")
    licence = (config.DOCS_DIR / "fonts" / "OFL.txt").read_text(encoding="utf-8")
    assert "SIL Open Font License, Version 1.1" in licence
    size = len(real_page.encode())
    assert size < 150_000
    assert size + font.stat().st_size < 250_000
    assert len(page.asset("script.js").encode()) < 15_000


def test_published_page_is_up_to_date(real_page: str) -> None:
    saved = (config.DOCS_DIR / "index.html").read_text(encoding="utf-8")
    without_alt = re.compile(r'<meta property="og:image:alt"[^>]*>')
    assert without_alt.sub("", saved) == without_alt.sub("", real_page)


def test_page_numbers_follow_the_tables(docs: Path) -> None:
    text = visible_text((docs / "index.html").read_text())
    for value in make_tables()["debt"]["debt_2025_mm"].dropna():
        assert number(value) in text


def test_missing_tables_are_explained(tmp_path: Path) -> None:
    with pytest.raises(report.ReportError, match="raindebt analyse"):
        report.load_tables(tmp_path)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(-1234.4, "\N{MINUS SIGN}1\N{NO-BREAK SPACE}234"), (-0.2, "0"), (np.nan, NO_DATA)],
)
def test_number(value: float, expected: str) -> None:
    assert number(value) == expected


@pytest.mark.parametrize(
    ("share", "expected"), [(0.0, "0 %"), (0.001, "moins de 1 %"), (1.5, "150 %")]
)
def test_percent(share: float, expected: str) -> None:
    assert percent(share) == expected.replace(" %", "\N{NO-BREAK SPACE}%")


@pytest.mark.parametrize(
    ("remaining", "expected"),
    [
        ([5, 5], "Les 2 zones ont encore"),
        ([5, 0], "1 des 2 zones a encore"),
        ([0, 0], "Aucune zone n’a plus"),
    ],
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
    assert typeset("plus de 40 % de sa dette") in charts.repaid_title(debt)
    assert "augmenté dans la zone B" in charts.repaid_title(debt)
    assert "1 des 2 zones a remboursé toute sa dette" in charts.repaid_title(
        debt.assign(repaid_share=[1.2, 0.5])
    )
    assert "Aucune zone" in charts.repaid_title(debt.assign(debt_2025_mm=0.0))


def make_trends(demand: dict[str, str]) -> pd.DataFrame:
    """Créer des tendances : pluie sans conclusion, ET0 au choix."""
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
    expected = "augmente dans 1 des 4 zones et diminue dans les zones Abda et Souss"
    assert expected in sentence
    assert "Gharb" not in sentence
    assert "résultat de la zone Abda est incertain" in sentence


def test_trend_sentence_when_no_area_has_a_rain_trend() -> None:
    trends = make_trends({"Souss": "increasing", "Gharb": "increasing"})
    expected = typeset(
        "Depuis 1981/82, aucune tendance clairement établie n'apparaît pour la pluie "
        "annuelle dans les 2 zones."
    )
    assert report.trend_sentence(trends).startswith(expected)
    trends.loc[0, "conclusion"] = "increasing"
    assert "1 des 2 zones n’a pas de tendance" in report.trend_sentence(trends)


def test_trend_sentence_warns_about_sea_only_when_abda_decreases() -> None:
    other = report.trend_sentence(
        make_trends({"Abda": "increasing", "Souss": "decreasing"})
    )
    assert "diminue dans la zone Souss" in other
    assert " mer" not in other
    none = report.trend_sentence(make_trends({"Abda": NO_TREND_EVIDENCE}))
    assert "diminue" not in none


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        ([-5.0, -10.0], "les 2 zones ont encore une dette"),
        ([5.0, 10.0], "1 des 2 zones a encore une dette"),
        ([5.0, -10.0], "entre 1 et 2 des 2 zones ont encore une dette"),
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
    assert "dans la zone A que le solde varie le plus" in sentence
    assert typeset("de \N{MINUS SIGN}300 à") in sentence


def test_title_wrapping_leaves_no_single_word() -> None:
    lines = charts.wrap_title("one two three four five six seven", 28)
    assert len(lines) == 2
    assert len(lines[-1].split()) > 1
