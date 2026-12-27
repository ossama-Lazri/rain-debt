"""Build the figures and the web page from the processed tables."""

from html import escape
from pathlib import Path

import pandas as pd

from raindebt import config
from raindebt.charts import (
    Chart,
    listed,
    median_words,
    number,
    percent,
    repaid_text,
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
CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; background: #fff; color: #333; line-height: 1.6;
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main, footer { max-width: 60rem; margin: 0 auto; padding: 1.5rem 1.25rem; }
h1 { font-size: 2.25rem; line-height: 1.15; margin: 1rem 0 .5rem; }
h2 { font-size: 1.4rem; line-height: 1.3; margin: 3rem 0 .75rem; }
p, li { max-width: 44rem; }
.question { font-size: 1.15rem; color: #555; }
.answer { font-size: 1.15rem; border-left: 4px solid #018571; padding-left: 1rem; }
.numbers { display: grid; gap: 1rem; margin: 2rem 0; padding: 0;
  grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr)); }
.numbers div { display: flex; flex-direction: column-reverse;
  justify-content: flex-end; border-top: 2px solid #ccc; padding-top: .75rem; }
.numbers dd { margin: 0; font-size: 2rem; font-weight: 700; line-height: 1.2; }
.numbers dt { color: #555; }
figure { margin: 2.5rem 0; }
img { display: block; width: 100%; min-width: 40rem; height: auto; }
figcaption { color: #555; margin-top: .5rem; max-width: 44rem; }
.scroll { overflow-x: auto; }
.scroll:focus-visible, a:focus-visible { outline: 3px solid #018571;
  outline-offset: 2px; }
table { border-collapse: collapse; width: 100%; font-size: .925rem;
  font-variant-numeric: tabular-nums; }
caption { text-align: left; color: #555; padding-bottom: .5rem; }
th, td { padding: .5rem .6rem; border-bottom: 1px solid #ddd; text-align: right;
  vertical-align: bottom; }
th:first-child { text-align: left; }
tbody td { white-space: nowrap; }
a { color: #016b5b; }
footer { color: #555; border-top: 1px solid #ddd; margin-top: 2rem; }
"""
CAPTIONS = {
    "debt_ledger.png": "Bars going down mean a growing debt. A last bar shorter than "
    "the one before it means that part of the debt was repaid.",
    "repaid_share.png": "The full bar is the debt before the wet season. The "
    "percentage is the share repaid; a negative share means that the debt grew.",
    "drought_heatmap.png": "Each row is compared with its own history, so a dry year "
    "in a wet area and a dry year in a dry area have similar colours.",
    "repayment_odds.png": "The simulations redraw past years at random. They show what "
    "could happen if the future resembles the past.",
}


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


def build_table(debt: pd.DataFrame, repayment: pd.DataFrame) -> str:
    """Build the table of all areas."""
    recovery = season(config.RECOVERY_YEAR)
    merged = debt.merge(repayment, on="area", validate="one_to_one")
    headings = [
        "Area",
        "Normal rain (mm a year)",
        f"Debt before {recovery} (mm)",
        "Debt (months of normal rain)",
        "Debt (m³ per hectare)",
        f"{recovery} compared with normal (mm)",
        "Share repaid",
        "Still owed (mm)",
        f"Repaid within {HORIZON_YEARS} years",
        "Half of simulations repaid after",
    ]
    head = "".join(f'<th scope="col">{escape(text)}</th>' for text in headings)
    body = []
    for _, row in merged.iterrows():
        cells = [
            number(row["normal_rain_mm"]),
            number(row["debt_2025_mm"]),
            number(row["debt_2025_months_of_normal_rain"], 1),
            number(row["debt_2025_m3_per_ha"]),
            number(row["anomaly_2026_mm"]),
            repaid_text(row["debt_2025_mm"], row["repaid_share"]),
            number(row["remaining_debt_2026_mm"]),
            percent(row[LAST]),
            median_words(row["median_years"]),
        ]
        data = "".join(f"<td>{escape(cell)}</td>" for cell in cells)
        body.append(f'<tr><th scope="row">{escape(row["area"])}</th>{data}</tr>')
    return (
        '<div class="scroll" role="region" aria-labelledby="table-title" tabindex="0">'
        '<table><caption id="table-title">Rain debt and repayment by area</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
    )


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
    """List the limits of the study."""
    grew = tables["debt"].loc[tables["debt"]["repaid_share"].lt(0), "area"].tolist()
    limits = [
        "Rain debt describes rainfall only. It does not measure dams, rivers or "
        "groundwater.",
        "ERA5 and NASA POWER are gridded estimates, not rain gauges. The results have "
        "not been checked against Moroccan station records.",
        "Mountain snow is poorly captured.",
        source_sentence(tables["rain_source_comparison"]),
        "Water demand may be too low near the coast, where a temperature grid cell can "
        "include sea. This does not affect the rain debt.",
        "Each farming area is represented by one point, so rain can differ within it.",
        "The simulations are not forecasts. They treat years as independent and "
        "assume that the past represents the future, without further climate change.",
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


def build_page(tables: dict[str, pd.DataFrame], charts: list[Chart]) -> str:
    """Build the complete HTML page."""
    debt, repayment = tables["debt"], tables["repayment"]
    numbers = "".join(
        f"<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd></div>"
        for value, label in build_key_numbers(debt, repayment)
    )
    figures = "".join(
        f'<figure><div class="scroll" role="region" aria-label="Figure {position}" '
        f'tabindex="0"><img src="figures/{chart.file_name}" '
        f'alt="{escape(f"{chart.title}. {chart.alt}")}"></div>'
        f"<figcaption>{escape(CAPTIONS[chart.file_name])}</figcaption></figure>"
        for position, chart in enumerate(charts, start=1)
    )
    answer = " ".join(build_answer(debt, repayment))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rain Debt: Morocco after the drought</title>
<meta name="description" content="{escape(charts[0].title)}">
<style>{CSS}</style>
</head>
<body>
<main>
<h1>Rain Debt</h1>
<p class="question">{escape(QUESTION)}</p>
<h2>Answer</h2>
<p class="answer">{escape(answer)}</p>
<dl class="numbers">{numbers}</dl>
<h2>Figures</h2>
{figures}
<h2>All areas</h2>
{build_table(debt, repayment)}
<h2>Trends</h2>
<p>{escape(trend_sentence(tables["trends"]))}</p>
<h2>Method</h2>
{as_list(build_method())}
<h2>Limits</h2>
{as_list(build_limits(tables))}
</main>
<footer>
<p><a href="https://open-meteo.com/">Weather data by Open-Meteo.com</a>: ERA5 rainfall,
summed and analysed by this project, under
<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</p>
<p>{escape(POWER_ACKNOWLEDGEMENT)}
<a href="https://power.larc.nasa.gov/">NASA POWER</a> provides the temperatures.</p>
<p><a href="{REPOSITORY}">Code, method and data</a></p>
</footer>
</body>
</html>
"""


def run_report(
    folder: Path = config.PROCESSED_DIR, docs: Path = config.DOCS_DIR
) -> None:
    """Create the figures and the page."""
    tables = load_tables(folder)
    charts = save_charts(tables, docs / "figures")
    page = docs / "index.html"
    page.write_text(build_page(tables, charts), encoding="utf-8")
    for chart in charts:
        print(f"{docs / 'figures' / chart.file_name}\n  {chart.title}")
    print(page)
