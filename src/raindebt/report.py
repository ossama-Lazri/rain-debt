"""Construire les figures, la page web et le CSV à partir des tables traitées."""

from pathlib import Path
from string import Template

import pandas as pd

from raindebt import config, page
from raindebt.charts import Chart, save_charts
from raindebt.clean import MIN_SUPPORT_SHARE, STORM_MM
from raindebt.french import (
    PERIODS,
    area_name,
    areas,
    areas_verb,
    capital,
    in_areas,
    median_words,
    number,
    percent,
    plural,
    quantity,
    repay,
    say,
    season,
    still_in_debt,
    typeset,
    year_count,
)
from raindebt.page import text
from raindebt.stats import (
    EARLY,
    HORIZON_YEARS,
    MAIN,
    NO_TREND_EVIDENCE,
    RECENT,
    REPORTED_YEARS,
    SIGNIFICANCE,
    SIMULATIONS,
)

TABLES = (
    "annual",
    "debt",
    "start_year",
    "trends",
    "repayment",
    "robustness",
    "rain_source_comparison",
)
LAST = f"repaid_within_{HORIZON_YEARS}_years"
# Zone où la température varie si peu dans la journée que la maille semble en mer.
SEA_CELL_AREA = "Abda"
PAGE_URL = "https://ossama-lazri.github.io/rain-debt/"
OPEN_METEO = "https://open-meteo.com/"
NASA_POWER = "https://power.larc.nasa.gov/"
REPOSITORY = "https://github.com/ossama-Lazri/rain-debt"
CSV_NAME = "resultats-dette-de-pluie.csv"
POWER_ACKNOWLEDGEMENT = typeset(
    "Les données de température proviennent du projet POWER (Prediction of Worldwide "
    "Energy Resource) du centre de recherche Langley (LaRC) de la NASA, l'agence "
    "spatiale des États-Unis. Ce projet est financé par le programme de sciences de la "
    "Terre et de sciences appliquées de la NASA."
)
QUESTION = typeset(
    "En janvier 2026, le Maroc a annoncé la fin de sept ans de sécheresse. Quel "
    "déficit de pluie s'est accumulé dans 12 zones agricoles depuis septembre 2018 ? "
    "Quelle part la campagne 2025/26 a-t-elle remboursée ? Combien de temps "
    "faudrait-il pour tout rembourser ?"
)
MEDIAN = typeset(
    "La médiane partage les zones en deux : la moitié est au-dessus, l'autre moitié en "
    "dessous."
)
TITLE = typeset("Dette de pluie : le Maroc après la sécheresse")
# Limites affichées directement, chacune avec un nom court.
KEY_LIMITS = (
    (
        "La pluie seulement",
        "La dette de pluie ne mesure que la pluie. Elle ne dit rien du niveau des "
        "barrages, des rivières ou des nappes souterraines.",
    ),
    (
        "Des estimations, pas des pluviomètres",
        "ERA5 et NASA POWER donnent des estimations sur une grille, pas des mesures de "
        "pluviomètres. Les résultats n'ont pas été comparés aux relevés des stations "
        "du Maroc.",
    ),
    (
        "Des scénarios, pas des prévisions",
        "Les simulations ne sont pas des prévisions. Elles supposent que les campagnes "
        "sont indépendantes et que le passé représente l'avenir, sans changement "
        "climatique supplémentaire.",
    ),
)


class ReportError(Exception):
    """Les tables disponibles ne permettent pas de construire le rapport."""


def load_tables(folder: Path) -> dict[str, pd.DataFrame]:
    """Charger toutes les tables du rapport."""
    missing = [name for name in TABLES if not (folder / f"{name}.csv").exists()]
    if missing:
        raise ReportError(
            f"tables absentes de {folder} : {', '.join(missing)} ; lancer "
            "« python -m raindebt clean », puis « python -m raindebt analyse »"
        )
    return {
        name: pd.read_csv(folder / f"{name}.csv", dtype={"median_years": str})
        for name in TABLES
    }


def count(flags: pd.Series) -> tuple[int, int]:
    """Compter les zones concernées et le total."""
    return int(flags.sum()), len(flags)


def build_answer(debt: pd.DataFrame, repayment: pd.DataFrame) -> list[str]:
    """Répondre aux trois parties de la question."""
    known = debt.dropna(subset=["debt_2025_mm", "remaining_debt_2026_mm"])
    if known.empty:
        raise ReportError("debt.csv ne contient aucune zone complète")
    owed = known["debt_2025_mm"]
    low, high = known.loc[owed.idxmin()], known.loc[owed.idxmax()]
    start, end = config.DROUGHT_YEARS[0] - 1, config.DROUGHT_YEARS[-1]
    recovery = season(config.RECOVERY_YEAR)
    share = known["repaid_share"].median()
    owing, total = count(known["remaining_debt_2026_mm"].gt(0))
    repaid = (
        f"Cette campagne a remboursé {percent(share)} de la dette en médiane"
        if pd.notna(share)
        else "Il n'y avait pas de dette à rembourser"
    )
    link = "mais" if owing else "et"
    unpaid, simulated = count(repayment[LAST].dropna().lt(0.5))
    horizon = year_count(HORIZON_YEARS)
    if unpaid:
        whose = "leur" if unpaid > 1 else "sa"
        subject = areas_verb(unpaid, simulated, "a", "ont", negative=True)
        future = (
            f"{subject} toujours pas remboursé {whose} dette après {horizon} dans plus "
            "de la moitié des simulations"
        )
    else:
        future = (
            f"{repay(simulated, simulated)} en {horizon} dans au moins la moitié des "
            "simulations"
        )
    sentences = [
        f"De septembre {start} à août {end}, un déficit de pluie s'est accumulé dans "
        f"{areas(*count(owed.gt(0)))} : de "
        f"{quantity(low['debt_2025_mm'])} {in_areas([low['area']])} à "
        f"{quantity(high['debt_2025_mm'])} {in_areas([high['area']])}.",
        f"En {recovery}, la pluie a dépassé la normale dans "
        f"{areas(*count(known['anomaly_2026_mm'].gt(0)))}. {repaid}, {link} "
        f"{still_in_debt(owing, total)}.",
        f"Si l'avenir ressemble au passé, {future}. Ce sont des scénarios, pas des "
        "prévisions.",
    ]
    return [typeset(sentence) for sentence in sentences]


def build_key_numbers(debt: pd.DataFrame, repayment: pd.DataFrame) -> list[str]:
    """Donner quatre résultats, un par phrase."""
    recovery = season(config.RECOVERY_YEAR)
    months = number(debt["debt_2025_months_of_normal_rain"].median())
    owing = count(debt["remaining_debt_2026_mm"].dropna().gt(0))
    likely = count(repayment[LAST].dropna().ge(0.5))
    return [
        f"Avant {recovery}, la dette médiane représentait {months} mois de pluie "
        "normale.",
        f"En {recovery}, la part remboursée médiane est de "
        f"{percent(debt['repaid_share'].median())}.",
        f"Après {recovery}, {still_in_debt(*owing)}.",
        f"{capital(repay(*likely))} en {year_count(HORIZON_YEARS)} dans au moins la "
        "moitié des simulations.",
    ]


def build_method() -> list[str]:
    """Décrire la méthode."""
    baseline, study = config.BASELINE_YEARS, config.STUDY_YEARS
    recovery = season(config.RECOVERY_YEAR)
    sentences = [
        "La pluie normale est la pluie moyenne d'une campagne pendant la période de "
        f"référence, de {season(baseline[0])} à {season(baseline[-1])}.",
        "Pour chaque campagne, on calcule l'écart entre la pluie et la normale. Ces "
        "écarts s'ajoutent dans un solde cumulé, qui part de 0 en septembre "
        f"{config.DROUGHT_YEARS[0] - 1}. Un solde négatif est une dette de pluie.",
        f"La part remboursée est la pluie de {recovery} au-dessus de la normale, "
        "divisée par la dette avant cette campagne.",
        f"L'indice de sécheresse classe les {len(study)} campagnes de chaque zone, de "
        "la plus sèche à la plus arrosée. Ce rang est ensuite converti sur une échelle "
        "centrée sur 0.",
        f"Chaque simulation part du solde à la fin de {recovery}, puis ajoute "
        f"{HORIZON_YEARS} campagnes passées tirées au hasard. Le calcul est répété "
        f"{number(SIMULATIONS)} fois. Toutes les zones reçoivent les mêmes campagnes. "
        "Une dette est remboursée dès que le solde atteint 0, même si une campagne "
        "sèche en crée ensuite une nouvelle.",
        "La pluie vient d'ERA5, par Open-Meteo. ERA5 est une réanalyse : elle combine "
        "un modèle météo et des observations. La température, utilisée pour le besoin "
        "en eau, vient de NASA POWER.",
    ]
    return [typeset(sentence) for sentence in sentences]


def trend_sentence(trends: pd.DataFrame) -> str:
    """Résumer les tests de tendance."""
    rain = trends[trends["variable"] == "rain"]
    demand = trends[trends["variable"] == "ET0"]
    unclear = count(rain["conclusion"].eq(NO_TREND_EVIDENCE))
    rising = count(demand["conclusion"].eq("increasing"))
    falling = demand.loc[demand["conclusion"].eq("decreasing"), "area"].tolist()
    since = f"Depuis {season(config.STUDY_YEARS[0])}"
    if unclear[0] == unclear[1]:
        first = (
            f"{since}, aucune tendance clairement établie n'apparaît pour la pluie "
            f"annuelle dans {areas(*unclear)}."
        )
    elif unclear[0]:
        subject = areas_verb(*unclear, "a", "ont", negative=True)
        first = (
            f"{since}, {subject} pas de tendance clairement établie pour la pluie "
            "annuelle."
        )
    else:
        first = f"{since}, la pluie annuelle suit une tendance dans toutes les zones."
    second = "Le besoin en eau (évapotranspiration de référence, ET0) "
    second += (
        f"augmente dans {areas(*rising)}" if rising[0] else "n'augmente nulle part"
    )
    if falling:
        second += f" et diminue {in_areas(falling)}"
    caution = (
        f" Le résultat de la zone {SEA_CELL_AREA} est incertain : la maille de "
        "température contient probablement une part de mer."
        if SEA_CELL_AREA in falling
        else ""
    )
    return typeset(
        f"{first} {second}.{caution} Une tendance est retenue si sa valeur p corrigée "
        f"est inférieure à {number(SIGNIFICANCE, 2)}, c'est-à-dire si le hasard seul "
        "donnerait rarement un tel résultat."
    )


def robustness_sentences(robustness: pd.DataFrame) -> list[str]:
    """Dire si les conclusions tiennent dans les autres scénarios."""
    early = EARLY.baseline
    labels = {
        RECENT.name: "Avec un tirage limité aux "
        f"{len(RECENT.sampled)} dernières campagnes",
        EARLY.name: f"Avec {season(early[0])} à {season(early[-1])} comme période de "
        "référence",
    }
    main = robustness[robustness["scenario"] == MAIN.name]
    before = areas(*count(main[LAST].ge(0.5)))
    sentences = []
    for name, table in robustness.groupby("scenario", sort=False):
        if name == MAIN.name:
            continue
        owing = still_in_debt(*count(table["balance_2026_mm"].lt(0)))
        likely = repay(*count(table[LAST].ge(0.5)))
        sentences.append(
            typeset(
                f"{labels[name]}, {owing}. Dans ce cas, {likely} en "
                f"{year_count(HORIZON_YEARS)} dans au moins la moitié des simulations, "
                f"contre {before} dans le scénario principal."
            )
        )
    return sentences


def start_year_sentence(start_year: pd.DataFrame) -> str:
    """Dire comment la dette restante dépend de la première campagne comptée."""
    balance = start_year.pivot(
        index="area", columns="start_year", values="balance_2026_mm"
    ).dropna()
    in_debt = balance.lt(0).sum()
    low, high, total = int(in_debt.min()), int(in_debt.max()), len(balance)
    if low == high:
        result = still_in_debt(low, total)
    else:
        result = (
            f"entre {low} et {high} des {total} zones ont encore une dette de pluie"
        )
    smallest, largest = balance.min(axis=1), balance.max(axis=1)
    area = (largest - smallest).idxmax()
    return typeset(
        f"Si le calcul commence à une autre campagne, de {season(balance.columns[0])} "
        f"à {season(balance.columns[-1])}, {result} à la fin de "
        f"{season(config.RECOVERY_YEAR)}. Le montant dépend toutefois du début choisi. "
        f"C'est dans la zone {area_name(area)} que le solde varie le plus : de "
        f"{number(smallest[area])} à {quantity(largest[area])}."
    )


def source_sentence(comparison: pd.DataFrame) -> str:
    """Expliquer pourquoi la pluie NASA POWER n'est pas utilisée."""
    totals = comparison.groupby("period")[["power_storms", "unsupported_storms"]].sum()
    worst = totals.assign(
        share=totals["unsupported_storms"]
        / totals["power_storms"].where(lambda n: n > 0)
    )["share"].idxmax()
    storms, unsupported = (int(totals.loc[worst, name]) for name in totals.columns)
    return typeset(
        "La pluie de NASA POWER a été écartée, car elle contient de fortes pluies "
        f"qu'ERA5 ne confirme pas. Pour les campagnes {PERIODS[worst]}, elle compte "
        f"{storms} {plural(storms, 'journée')} à {STORM_MM} mm ou plus. Pour "
        f"{unsupported} d'entre elles, ERA5 donne moins de "
        f"{percent(MIN_SUPPORT_SHARE)} de cette pluie autour de la même date."
    )


def build_limits(tables: dict[str, pd.DataFrame]) -> list[str]:
    """Donner les limites qui ne sont pas dans KEY_LIMITS."""
    grew = tables["debt"].loc[tables["debt"]["repaid_share"].lt(0), "area"].tolist()
    limits = [
        "La neige de montagne est mal représentée.",
        source_sentence(tables["rain_source_comparison"]),
        "Le besoin en eau est peut-être sous-estimé près de la côte, où une maille de "
        "température peut contenir une part de mer. La dette de pluie n'en "
        "dépend pas.",
        "Un seul point représente chaque zone. La pluie peut donc varier à l'intérieur "
        "d'une zone.",
        *robustness_sentences(tables["robustness"]),
        start_year_sentence(tables["start_year"]),
    ]
    if grew:
        limits.append(
            f"La campagne {season(config.RECOVERY_YEAR)} a été plus sèche que la "
            f"normale {in_areas(grew)}. La fin annoncée de la sécheresse ne décrit "
            "donc pas toutes les zones."
        )
    return [typeset(limit) for limit in limits]


def results_table(debt: pd.DataFrame, repayment: pd.DataFrame) -> pd.DataFrame:
    """Réunir les résultats de chaque zone, avec des en-têtes français."""
    merged = debt.merge(repayment, on="area", validate="one_to_one")
    recovery = season(config.RECOVERY_YEAR)
    shares = {
        f"Dette remboursée en {limit} ans (% des simulations)": (
            100 * merged[f"repaid_within_{limit}_years"]
        ).round(2)
        for limit in REPORTED_YEARS
    }
    return pd.DataFrame(
        {
            "Zone": merged["area"].map(area_name),
            "Pluie normale (mm par campagne)": merged["normal_rain_mm"],
            f"Dette avant {recovery} (mm)": merged["debt_2025_mm"],
            "Dette (mois de pluie normale)": merged["debt_2025_months_of_normal_rain"],
            "Dette (m³ par hectare)": merged["debt_2025_m3_per_ha"],
            f"Écart à la normale en {recovery} (mm)": merged["anomaly_2026_mm"],
            "Part remboursée (%)": (100 * merged["repaid_share"]).round(1),
            "Reste à rembourser (mm)": merged["remaining_debt_2026_mm"],
            **shares,
            "Durée médiane de remboursement": merged["median_years"].map(median_words),
        }
    )


def build_csv(debt: pd.DataFrame, repayment: pd.DataFrame) -> str:
    """Écrire les résultats pour un tableur réglé en français."""
    table = results_table(debt, repayment)
    return table.to_csv(sep=";", decimal=",", index=False, lineterminator="\r\n")


def as_list(items: list[str]) -> str:
    """Transformer des phrases en liste HTML."""
    return f"<ul>{''.join(f'<li>{text(item)}</li>' for item in items)}</ul>"


def build_key_limits() -> str:
    """Afficher les limites principales avec leur nom court."""
    items = "".join(
        f"<li><strong>{text(name)}</strong> {text(limit)}</li>"
        for name, limit in KEY_LIMITS
    )
    return f'<ul class="firm">{items}</ul>'


def build_credits() -> str:
    """Citer les données, le code et la police."""
    rain = text(" : pluie ERA5, additionnée et analysée par ce projet, sous licence ")
    font = text("Police de caractères : Archivo, © 2020 The Archivo Project Authors, ")
    return f"""<p><a href="{OPEN_METEO}">Données météo par Open-Meteo.com</a>{rain}
<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</p>
<p>{text(POWER_ACKNOWLEDGEMENT)} <a href="{NASA_POWER}">Voir NASA POWER</a>.</p>
<p>Le code est sous <a href="{REPOSITORY}/blob/main/LICENSE">licence MIT</a>.</p>
<p>{font}sous
<a href="fonts/OFL.txt">licence SIL Open Font License 1.1</a>.</p>"""


def build_page(tables: dict[str, pd.DataFrame], charts: list[Chart]) -> str:
    """Remplir le modèle avec les résultats."""
    debt, repayment, annual = (tables[name] for name in ("debt", "repayment", "annual"))
    answer = " ".join(build_answer(debt, repayment))
    headline = page.build_headline(debt)
    share = charts[0]
    return Template(page.asset("template.html")).substitute(
        title=text(TITLE),
        description=text(f"{share.title}."),
        page_url=PAGE_URL,
        share_image=f"{PAGE_URL}figures/{share.file_name}",
        share_image_alt=text(share.alt),
        style=page.asset("style.css").strip(),
        script=page.asset("script.js").strip(),
        data=page.build_data(debt, repayment),
        headline=" ".join(f"<span>{text(line)}</span>" for line in headline),
        lead=text(page.build_lead(debt)),
        definition=text(page.build_definition()),
        hero=page.build_hero(debt),
        explorer=page.build_explorer(debt, annual),
        repayment=page.build_repayment(repayment),
        history_heading=f"{year_count(len(config.STUDY_YEARS))} de pluie",
        history=page.build_history(annual, debt),
        table=page.build_table(debt, repayment),
        csv_name=CSV_NAME,
        key_limits=build_key_limits(),
        answer=f"<p>{text(QUESTION)}</p><p>{text(answer)}</p>"
        f"<p>{text(MEDIAN)}</p>"
        f"{as_list(build_key_numbers(debt, repayment))}",
        method=as_list(build_method()),
        first_season=season(config.STUDY_YEARS[0]),
        trends=text(trend_sentence(tables["trends"])),
        other_limits=as_list(build_limits(tables)),
        credits=build_credits(),
        open_meteo=OPEN_METEO,
        nasa_power=NASA_POWER,
        repository=REPOSITORY,
    )


def run_report(
    folder: Path = config.PROCESSED_DIR, docs: Path = config.DOCS_DIR
) -> None:
    """Créer les figures, la page et le CSV."""
    tables = load_tables(folder)
    charts = save_charts(tables, docs / "figures")
    for chart in charts:
        say(f"Figure créée : {docs / 'figures' / chart.file_name}\n  {chart.title}")
    output = docs / "index.html"
    output.write_text(build_page(tables, charts), encoding="utf-8")
    say(f"Page web créée : {output}")
    results = docs / CSV_NAME
    content = build_csv(tables["debt"], tables["repayment"])
    # utf-8-sig ajoute le BOM, sans lequel Excel affiche mal les accents.
    results.write_bytes(content.encode("utf-8-sig"))
    say(f"Résultats créés : {results}")
