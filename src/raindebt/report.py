"""Build the figures and the web page from the processed tables."""

from html import escape
from pathlib import Path
from string import Template

import pandas as pd

from raindebt import config, page
from raindebt.charts import (
    Chart,
    listed,
    number,
    percent,
    save_charts,
    season,
)
from raindebt.clean import MIN_SUPPORT_SHARE, STORM_MM
from raindebt.stats import (
    EARLY,
    HORIZON_YEARS,
    MAIN,
    NO_TREND_EVIDENCE,
    RECENT,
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
# Area whose mean daily temperature range is so small that its cell suggests sea.
SEA_CELL_AREA = "Abda"
PAGE_URL = "https://ossama-lazri.github.io/rain-debt/"
OPEN_METEO = "https://open-meteo.com/"
NASA_POWER = "https://power.larc.nasa.gov/"
REPOSITORY = "https://github.com/ossama-Lazri/rain-debt"
POWER_ACKNOWLEDGEMENT = (
    "The data was obtained from the National Aeronautics and Space Administration "
    "(NASA) Langley Research Center (LaRC) Prediction of Worldwide Energy Resource "
    "(POWER) Project funded through the NASA Earth Science/Applied Science Program."
)
QUESTION = (
    "Morocco declared its seven-year drought over in January 2026. How much rainfall "
    "deficit built up in 12 farming areas since September 2018, how much did 2025/26 "
    "repay, and how long could full repayment take?"
)
TITLE = "Rain Debt: Morocco after the drought"
# The limits shown directly, each with a short name.
KEY_LIMITS = (
    (
        "Rainfall only",
        "Rain debt describes rainfall only. It does not measure dams, rivers or "
        "groundwater.",
    ),
    (
        "Estimates, not rain gauges",
        "ERA5 and NASA POWER are gridded estimates, not rain gauges. The results have "
        "not been checked against Moroccan station records.",
    ),
    (
        "Scenarios, not forecasts",
        "The simulations are not forecasts. They treat years as independent and "
        "assume that the past represents the future, without further climate change.",
    ),
)


class ReportError(Exception):
    """The report cannot be built from the available tables."""


def load_tables(folder: Path) -> dict[str, pd.DataFrame]:
    """Load every table used by the report."""
    missing = [name for name in TABLES if not (folder / f"{name}.csv").exists()]
    if missing:
        raise ReportError(
            f"missing in {folder}: {', '.join(missing)}; run 'python -m raindebt "
            "clean' and then 'python -m raindebt analyse'"
        )
    return {
        name: pd.read_csv(folder / f"{name}.csv", dtype={"median_years": str})
        for name in TABLES
    }


def out_of(flags: pd.Series) -> str:
    """Count true values, such as '11 of 12'."""
    return f"{int(flags.sum())} of {len(flags)}"


def areas(flags: pd.Series) -> str:
    """Count areas in a sentence, such as 'all 12 areas' or '11 of 12 areas'."""
    return f"all {len(flags)} areas" if flags.all() else f"{out_of(flags)} areas"


def build_answer(debt: pd.DataFrame, repayment: pd.DataFrame) -> list[str]:
    """Answer the three parts of the question, one sentence each."""
    known = debt.dropna(subset=["debt_2025_mm", "remaining_debt_2026_mm"])
    if known.empty:
        raise ReportError("debt.csv has no complete area")
    owed = known["debt_2025_mm"]
    low, high = known.loc[owed.idxmin()], known.loc[owed.idxmax()]
    chance = repayment[LAST].dropna()
    recovery = season(config.RECOVERY_YEAR)
    share = known["repaid_share"].median()
    repaid = (
        f"repaid a median of {percent(share)} of the debt"
        if pd.notna(share)
        else "found no debt to repay"
    )
    return [
        f"From September {config.DROUGHT_YEARS[0] - 1} to August "
        f"{config.DROUGHT_YEARS[-1]}, a rainfall deficit built up in "
        f"{areas(owed.gt(0))}, from {number(low['debt_2025_mm'])} mm in "
        f"{low['area']} to {number(high['debt_2025_mm'])} mm in {high['area']}.",
        f"The {recovery} season was wetter than normal in "
        f"{areas(known['anomaly_2026_mm'].gt(0))} and {repaid}, but "
        f"{areas(known['remaining_debt_2026_mm'].gt(0))} still owe rain.",
        f"If future years resemble the past, {areas(chance.lt(0.5))} have still "
        f"not repaid after {HORIZON_YEARS} years in more than half of the simulations, "
        "which are scenarios and not forecasts.",
    ]


def build_key_numbers(
    debt: pd.DataFrame, repayment: pd.DataFrame
) -> list[tuple[str, str]]:
    """Return four values with their labels."""
    recovery = season(config.RECOVERY_YEAR)
    months = debt["debt_2025_months_of_normal_rain"].median()
    return [
        (
            f"{number(months)} months",
            f"of normal rain missing before {recovery} (median area)",
        ),
        (
            percent(debt["repaid_share"].median()),
            f"of the debt repaid by {recovery} (median area)",
        ),
        (
            out_of(debt["remaining_debt_2026_mm"].dropna().gt(0)),
            f"areas still in rain debt after {recovery}",
        ),
        (
            out_of(repayment[LAST].dropna().ge(0.5)),
            f"areas repay within {HORIZON_YEARS} years in at least half of simulations",
        ),
    ]


def build_method() -> list[str]:
    """Describe the method."""
    baseline, study = config.BASELINE_YEARS, config.STUDY_YEARS
    return [
        "A hydrological year runs from 1 September to 31 August. Normal rain is the "
        f"mean of {season(baseline[0])} to {season(baseline[-1])}.",
        "Each year's difference from normal is added to a running balance that starts "
        f"at 0 in September {config.DROUGHT_YEARS[0] - 1}. A negative balance is a "
        "rain debt.",
        "The repaid share is the extra rain of "
        f"{season(config.RECOVERY_YEAR)} divided by the debt before it.",
        "The drought index ranks the "
        f"{len(study)} years of each area and converts the ranks to a scale centred "
        "on 0.",
        f"The repayment scenarios add randomly drawn past years to the "
        f"{season(config.RECOVERY_YEAR)} balance, {SIMULATIONS:,} times over "
        f"{HORIZON_YEARS} years. All areas use the same drawn year. A debt counts as "
        "repaid once the balance reaches 0, even if a later dry year creates a debt.",
        "Rainfall comes from the ERA5 reanalysis, through Open-Meteo. Temperature, "
        "used for water demand, comes from NASA POWER.",
    ]


def trend_sentence(trends: pd.DataFrame) -> str:
    """Summarise the trend tests."""
    rain = trends[trends["variable"] == "rain"]
    demand = trends[trends["variable"] == "ET0"]
    unclear = rain["conclusion"].eq(NO_TREND_EVIDENCE)
    where = f"any of the {len(unclear)} areas" if unclear.all() else areas(unclear)
    rising = demand["conclusion"].eq("increasing")
    falling = demand.loc[demand["conclusion"].eq("decreasing"), "area"].tolist()
    decrease = f" and decreasing in {listed(falling)}" if falling else ""
    caution = (
        f" The temperature grid cell of {SEA_CELL_AREA} probably includes sea, so its "
        "result is uncertain."
        if SEA_CELL_AREA in falling
        else ""
    )
    return (
        f"Annual rain shows {NO_TREND_EVIDENCE} in {where} since "
        f"{season(config.STUDY_YEARS[0])}. Water demand (reference evapotranspiration) "
        f"is increasing in {areas(rising)}{decrease} (adjusted p-value below "
        f"{SIGNIFICANCE}).{caution}"
    )


def robustness_sentences(robustness: pd.DataFrame) -> list[str]:
    """State how the main conclusions hold in each alternative scenario."""
    labels = {
        RECENT.name: f"drawing only from the most recent {len(RECENT.sampled)} years",
        EARLY.name: f"using {season(EARLY.baseline[0])} to "
        f"{season(EARLY.baseline[-1])} as normal",
    }
    main = robustness[robustness["scenario"] == MAIN.name]
    sentences = []
    for name, table in robustness.groupby("scenario", sort=False):
        if name == MAIN.name:
            continue
        sentences.append(
            f"When {labels[name]}, {areas(table['balance_2026_mm'].lt(0))} "
            f"are still in debt, and {out_of(table[LAST].ge(0.5))} repay within "
            f"{HORIZON_YEARS} years in at least half of simulations, against "
            f"{out_of(main[LAST].ge(0.5))} in the main scenario."
        )
    return sentences


def start_year_sentence(start_year: pd.DataFrame) -> str:
    """State how the remaining debt depends on the first year counted."""
    balance = start_year.pivot(
        index="area", columns="start_year", values="balance_2026_mm"
    ).dropna()
    in_debt = balance.lt(0).sum()
    low, high = in_debt.min(), in_debt.max()
    if low == len(balance):
        count = f"all {low} areas"
    elif low == high:
        count = f"{low} of {len(balance)} areas"
    else:
        count = f"between {low} and {high} of {len(balance)} areas"
    smallest, largest = balance.min(axis=1), balance.max(axis=1)
    area = (largest - smallest).idxmax()
    return (
        "When the balance starts in any hydrological year from "
        f"{balance.columns[0]} to {balance.columns[-1]}, {count} are "
        f"in debt in {config.RECOVERY_YEAR}, but the amount depends on the start: the "
        f"balance of {area} varies most, from {number(smallest[area])} to "
        f"{number(largest[area])} mm."
    )


def source_sentence(comparison: pd.DataFrame) -> str:
    """Explain why NASA POWER rainfall is not used."""
    totals = comparison.groupby("period")[["power_storms", "unsupported_storms"]].sum()
    worst = totals.assign(
        share=totals["unsupported_storms"]
        / totals["power_storms"].where(lambda n: n > 0)
    )["share"].idxmax()
    return (
        f"NASA POWER rainfall was rejected. In hydrological years {worst}, "
        f"{totals.loc[worst, 'unsupported_storms']} of its "
        f"{totals.loc[worst, 'power_storms']} daily totals of {STORM_MM} mm or more "
        f"had less than {percent(MIN_SUPPORT_SHARE)} of that rain in ERA5 around the "
        "same date."
    )


def build_limits(tables: dict[str, pd.DataFrame]) -> list[str]:
    """List the limits that are not in KEY_LIMITS."""
    grew = tables["debt"].loc[tables["debt"]["repaid_share"].lt(0), "area"].tolist()
    limits = [
        "Mountain snow is poorly captured.",
        source_sentence(tables["rain_source_comparison"]),
        "Water demand may be too low near the coast, where a temperature grid cell can "
        "include sea. This does not affect the rain debt.",
        "Each farming area is represented by one point, so rain can differ within it.",
        *robustness_sentences(tables["robustness"]),
        start_year_sentence(tables["start_year"]),
    ]
    if grew:
        limits.append(
            f"The {season(config.RECOVERY_YEAR)} season was drier than normal in "
            f"{listed(grew)}, so the end of the "
            "declared drought does not describe every area."
        )
    return limits


def as_list(items: list[str]) -> str:
    """Turn sentences into an HTML list."""
    return f"<ul>{''.join(f'<li>{escape(item)}</li>' for item in items)}</ul>"


def build_key_limits() -> str:
    """Show the main limits with their short names."""
    items = "".join(
        f"<li><strong>{escape(name)}</strong> {escape(text)}</li>"
        for name, text in KEY_LIMITS
    )
    return f'<ul class="firm">{items}</ul>'


def build_credits() -> str:
    """Credit the data and the typeface."""
    return f"""<p><a href="{OPEN_METEO}">Weather data by Open-Meteo.com</a>: ERA5
rainfall, summed and analysed by this project, under
<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</p>
<p>{escape(POWER_ACKNOWLEDGEMENT)}
<a href="{NASA_POWER}">NASA POWER</a> provides the temperatures.</p>
<p>The code is under the <a href="{REPOSITORY}/blob/main/LICENSE">MIT licence</a>.</p>
<p>Typeface: Archivo, copyright 2020 The Archivo Project Authors, under the
<a href="fonts/OFL.txt">SIL Open Font License 1.1</a>.</p>"""


def build_page(tables: dict[str, pd.DataFrame], charts: list[Chart]) -> str:
    """Fill the template with the results."""
    debt, repayment, annual = (tables[name] for name in ("debt", "repayment", "annual"))
    answer = " ".join(build_answer(debt, repayment))
    numbers = [
        f"{value} {label}." for value, label in build_key_numbers(debt, repayment)
    ]
    headline = page.build_headline(debt)
    share = charts[0]
    return Template(page.asset("template.html")).substitute(
        title=escape(TITLE),
        description=escape(f"{share.title}."),
        page_url=PAGE_URL,
        share_image=f"{PAGE_URL}figures/{share.file_name}",
        share_image_alt=escape(share.alt),
        style=page.asset("style.css").strip(),
        script=page.asset("script.js").strip(),
        data=page.build_data(debt, repayment),
        headline=" ".join(f"<span>{escape(line)}</span>" for line in headline),
        lead=escape(page.build_lead(debt)),
        definition=escape(page.build_definition()),
        hero=page.build_hero(debt),
        explorer=page.build_explorer(debt, annual),
        repayment=page.build_repayment(repayment),
        history_heading=f"{len(config.STUDY_YEARS)} years of rain",
        history=page.build_history(annual, debt),
        table=page.build_table(debt, repayment),
        csv_url=f"{REPOSITORY}/raw/main/data/processed/debt.csv",
        key_limits=build_key_limits(),
        answer=f"<p>{escape(QUESTION)}</p><p>{escape(answer)}</p>{as_list(numbers)}",
        method=as_list(build_method()),
        first_season=season(config.STUDY_YEARS[0]),
        trends=escape(trend_sentence(tables["trends"])),
        other_limits=as_list(build_limits(tables)),
        credits=build_credits(),
        open_meteo=OPEN_METEO,
        nasa_power=NASA_POWER,
        repository=REPOSITORY,
    )


def run_report(
    folder: Path = config.PROCESSED_DIR, docs: Path = config.DOCS_DIR
) -> None:
    """Create the figures and the page."""
    tables = load_tables(folder)
    charts = save_charts(tables, docs / "figures")
    output = docs / "index.html"
    output.write_text(build_page(tables, charts), encoding="utf-8")
    for chart in charts:
        print(f"{docs / 'figures' / chart.file_name}\n  {chart.title}")
    print(output)
