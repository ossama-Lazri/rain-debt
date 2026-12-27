"""HTML pieces of the web page. Every value comes from the processed tables."""

import json
import re
from html import escape
from importlib.resources import files

import numpy as np
import pandas as pd

from raindebt import config
from raindebt.charts import (
    heatmap_title,
    median_words,
    number,
    odds_title,
    percent,
    repaid_text,
    season,
)
from raindebt.debt import DEBT_YEARS
from raindebt.stats import HORIZON_YEARS, REPORTED_YEARS

# Class and wording of the rain index, from its lowest value rounded to 0.1.
INDEX_STEPS = (
    (-np.inf, "d3", "very dry"),
    (-1.4, "d2", "dry"),
    (-0.9, "d1", "drier than its middle year"),
    (-0.4, "m0", "close to its middle year"),
    (0.5, "w1", "wetter than its middle year"),
    (1.0, "w2", "wet"),
    (1.5, "w3", "very wet"),
)
LABELLED_YEARS = 5  # one year label out of five on the wide heatmap


def asset(name: str) -> str:
    """Read a file of the web folder."""
    return files("raindebt").joinpath("web", name).read_text(encoding="utf-8")


def slug(area: str) -> str:
    """Turn an area name into an identifier, such as 'souss'."""
    return re.sub(r"[^a-z0-9]+", "-", area.lower()).strip("-")


def by_debt(debt: pd.DataFrame) -> pd.DataFrame:
    """Order the areas by the debt still owed; missing values come last."""
    return debt.sort_values("remaining_debt_2026_mm", ascending=False, kind="stable")


def safe_json(value: object) -> str:
    """Encode JSON that cannot close or open a tag inside a script element."""
    text = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    for character in "<>&":
        text = text.replace(character, f"\\u{ord(character):04x}")
    return text


def bars(before: float, after: float, scale: float) -> str:
    """Draw a debt: solid is still owed, hollow was repaid, dark was added."""
    if not (np.isfinite(before) and np.isfinite(after)):
        return ""
    parts = {
        "owed": min(before, after),
        "back": max(before - after, 0),
        "grew": max(after - before, 0),
    }
    return "".join(
        f'<i class="{name}" style="--s:{size / scale:.4f}"></i>'
        for name, size in parts.items()
        if size > 0
    )


def change_note(before: float, after: float, share: float) -> str:
    """Say what the wet season did to a debt."""
    if not (np.isfinite(before) and np.isfinite(after)):
        return "no data"
    if after > before:
        change = f"{number(after - before)} mm"
        return f"Debt grew by {change}" if before > 0 else f"New debt of {change}"
    if before == 0:
        return "no debt"
    return "Fully repaid" if after == 0 else f"{percent(share)} repaid"


def build_headline(debt: pd.DataFrame) -> list[str]:
    """State whether the debt outlived the drought, in two short sentences."""
    owing = debt["remaining_debt_2026_mm"].dropna().gt(0)
    if owing.all():
        return [
            "The drought ended.",
            "The rain debt didn\N{RIGHT SINGLE QUOTATION MARK}t.",
        ]
    if owing.any():
        return [
            "The drought ended.",
            f"{int(owing.sum())} of {len(owing)} areas still owe rain.",
        ]
    return ["The drought ended.", "The rain debt is repaid."]


def build_lead(debt: pd.DataFrame) -> str:
    """Give the main result in one sentence."""
    owing = debt["remaining_debt_2026_mm"].dropna().gt(0)
    count = f"all {len(owing)}" if owing.all() else f"{owing.sum()} of {len(owing)}"
    share = debt["repaid_share"].median()
    result = f"{count} farming areas still owe rain"
    if pd.isna(share):
        return f"After {season(config.RECOVERY_YEAR)}, {result}."
    return (
        f"In a typical (median) area, the {season(config.RECOVERY_YEAR)} season repaid "
        f"{percent(share)} of the missing rain; {result}."
    )


def build_definition() -> str:
    """Explain rain debt and its unit."""
    return (
        "Rain debt is the rain an area has missed since September "
        f"{config.DROUGHT_YEARS[0] - 1}, compared with its normal rain. One millimetre "
        "(mm) is one litre on each square metre."
    )


def build_hero(debt: pd.DataFrame) -> str:
    """Draw the areas as columns hanging below the normal line."""
    recovery = season(config.RECOVERY_YEAR)
    ranked = by_debt(debt)
    depth = ranked[["debt_2025_mm", "remaining_debt_2026_mm"]].max().max()
    scale = depth if depth > 0 else 1
    items = []
    for row in ranked.itertuples():
        before, after = row.debt_2025_mm, row.remaining_debt_2026_mm
        known = np.isfinite(before) and np.isfinite(after)
        amount = f"{number(after)} mm" if known else "no data"
        note = change_note(before, after, row.repaid_share)
        detail = f" still owed. Debt before {recovery}: {number(before)} mm. "
        items.append(
            f'<li><a href="#area={slug(row.area)}" data-area="{slug(row.area)}">'
            f'<span class="name">{escape(row.area)}</span> '
            f'<span class="amount">{amount}'
            f'<span class="hide">{detail if known else ""}</span></span>'
            f'<span class="well">{bars(before, after, scale)}</span>'
            f'<span class="said">{note if known else ""}</span></a></li>'
        )
    return (
        '<div class="depth"><div class="deep">'
        '<p class="normal">Normal rain</p>'
        f'<ol class="wells" aria-label="Rain still owed by area after {recovery}, '
        f'largest first">{"".join(items)}</ol></div>'
        '<div class="guide"><p class="note">Select an area to see its history.</p>'
        '<ul class="key" aria-label="Key">'
        '<li><i class="owed"></i>Still owed (amount shown)</li>'
        f'<li><i class="back"></i>Repaid in {recovery}</li>'
        f'<li><i class="grew"></i>Debt added in {recovery}</li></ul></div></div>'
    )


def area_sentence(row: pd.Series) -> str:
    """Describe the debt of one area in plain language."""
    area, before = row["area"], row["debt_2025_mm"]
    after, share = row["remaining_debt_2026_mm"], row["repaid_share"]
    recovery = season(config.RECOVERY_YEAR)
    first, last = season(config.DROUGHT_YEARS[0]), season(config.DROUGHT_YEARS[-1])
    if not (np.isfinite(before) and np.isfinite(after)):
        return f"There is not enough data to calculate the rain debt of {area}."
    if before == 0:
        start = f"{area} had no rain debt at the end of {last}."
        end = f"By the end of {recovery} it owed {number(after)} mm." if after else ""
        return f"{start} {end}".strip()
    start = (
        f"Between {first} and {last}, {area} missed {number(before)} mm of rain, as "
        f"much as it normally gets in "
        f"{number(row['debt_2025_months_of_normal_rain'])} months."
    )
    if after > before:
        end = (
            f"{recovery} was drier than normal, so the debt grew to {number(after)} mm."
        )
    elif after == 0:
        end = f"{recovery} brought enough extra rain to repay it all."
    else:
        end = (
            f"{recovery} repaid {percent(share)} of that, so {number(after)} mm is "
            "still owed."
        )
    return f"{start} {end}"


def balance_chart(balance: pd.Series) -> str:
    """Draw the balance of one area at the end of each year since the drought began."""
    values = balance.reindex(list(DEBT_YEARS)).to_numpy(dtype=float)
    if np.isnan(values).all():
        return "<h4>Balance by year: no data</h4>"
    low, high = min(np.nanmin(values), 0), max(np.nanmax(values), 0)
    scale = (high - low) or 1
    if low < 0:
        deepest = season(DEBT_YEARS[int(np.nanargmin(values))])
        title = f"The debt was deepest at the end of {deepest}: {number(-low)} mm"
    else:
        title = "The balance never fell below normal"
    items = []
    for position, (year, value) in enumerate(zip(DEBT_YEARS, values, strict=True)):
        before = after = max(-value, 0)
        if year == config.RECOVERY_YEAR:
            before = max(-values[position - 1], 0)
        label = f"<b>{number(value)}</b>"
        above = value > 0
        up = f'{label}<i class="plus" style="--s:{value / scale:.4f}"></i>'
        items.append(
            f"<li><span>{season(year).replace('/', '/<wbr>')}</span>"
            f'<div class="up">{up if above else ""}</div>'
            f'<div class="down">{bars(before, after, scale)}'
            f"{'' if above else label}</div></li>"
        )
    flat = "" if high > 0 else " flat"
    return (
        f"<h4>{title}</h4>"
        f'<ol class="balance{flat}" style="--up:{high / scale:.4f};'
        f'--down:{-low / scale:.4f}">{"".join(items)}</ol>'
        '<p class="note chart-note">Running balance at the end of each year, in mm. '
        "Below the line is debt. Hollow means repaid and dark brown means added. Each "
        "area has its own scale.</p>"
    )


def build_explorer(debt: pd.DataFrame, annual: pd.DataFrame) -> str:
    """Build the area selector and one panel per area."""
    ranked = by_debt(debt)
    recovery = season(config.RECOVERY_YEAR)
    links, panels = [], []
    for position, (_, row) in enumerate(ranked.iterrows()):
        name, key = escape(row["area"]), slug(row["area"])
        before = row["debt_2025_mm"]
        current = ' aria-current="true"' if position == 0 else ""
        links.append(
            f'<li><a href="#area={key}" data-area="{key}"{current}>{name}</a></li>'
        )
        facts = {
            "Normal rain in a year": with_unit(row["normal_rain_mm"]),
            f"Debt before {recovery}": with_unit(before),
            f"Share repaid in {recovery}": (
                "Nothing, the debt grew"
                if row["remaining_debt_2026_mm"] > before
                else repaid_text(before, row["repaid_share"])
            ),
            "Still owed": with_unit(row["remaining_debt_2026_mm"]),
        }
        listed_facts = "".join(
            f"<div><dt>{label}</dt><dd>{value}</dd></div>"
            for label, value in facts.items()
        )
        balance = annual[annual["area"].eq(row["area"])].set_index("hydro_year")
        panels.append(
            f'<article class="panel{" on" if position == 0 else ""}" '
            f'id="area={key}" data-panel="{key}"><div>'
            f'<h3 tabindex="-1">{name}</h3>'
            f'<p class="summary">{escape(area_sentence(row))}</p>'
            f'<dl class="facts">{listed_facts}</dl></div>'
            f"<div>{balance_chart(balance['balance_mm'])}</div></article>"
        )
    return (
        f'<ol class="picker" aria-label="Choose an area">{"".join(links)}</ol>'
        f'<div class="panels">{"".join(panels)}</div>'
    )


def with_unit(value: float) -> str:
    """Format an amount of rain; a missing value has no unit."""
    return f"{number(value)} mm" if np.isfinite(value) else "no data"


def odds_rows(repayment: pd.DataFrame, years: int) -> list[tuple[str, float, str]]:
    """Rank the areas for one period: name, share and its text."""
    column = f"repaid_within_{years}_years"
    ranked = repayment.sort_values(column, ascending=False, kind="stable")
    return [
        (area, 0.0 if pd.isna(share) else float(share), percent(share))
        for area, share in zip(ranked["area"], ranked[column], strict=True)
    ]


def build_repayment(repayment: pd.DataFrame) -> str:
    """Build the period control and the bars of the longest period."""
    choices = "".join(
        f'<label><input type="radio" name="period" value="{years}"'
        f"{' checked' if years == HORIZON_YEARS else ''}><span>{years} years</span>"
        "</label>"
        for years in REPORTED_YEARS
    )
    items = "".join(
        f'<li data-odds="{slug(area)}">{escape(area)}<span class="track">'
        f'<i style="--s:{share:.4f}"></i></span><b>{text}</b></li>'
        for area, share, text in odds_rows(repayment, HORIZON_YEARS)
    )
    return (
        '<div class="split"><div>'
        '<fieldset class="choice needs-js"><legend>Repaid within</legend>'
        f"<div>{choices}</div></fieldset>"
        '<p class="caution">These are scenarios, not forecasts. They replay past '
        "years at random.</p></div>"
        f'<div><h3 id="odds-title">{escape(odds_title(repayment))}</h3>'
        '<p class="scale" aria-hidden="true"><span>Half (50%)</span></p>'
        '<ol class="odds" aria-label="Share of simulations in which the debt is '
        f'repaid, highest first">{items}</ol></div></div>'
    )


def index_class(value: float) -> str:
    """Return the colour class of a rain index."""
    shown = round(value, 1)
    return [name for start, name, _ in INDEX_STEPS if shown >= start][-1]


def build_history(annual: pd.DataFrame, debt: pd.DataFrame) -> str:
    """Build the table of rain indices, shown as a heatmap or a timeline."""
    order = by_debt(debt)["area"].tolist()
    years = list(config.STUDY_YEARS)
    index = annual.pivot(index="area", columns="hydro_year", values="rain_index")
    drought = config.DROUGHT_YEARS
    before, after = years.index(drought[0]), len(years) - years.index(drought[-1]) - 1
    heads = []
    for position, year in enumerate(years):
        classes = [
            *(["tick"] if position % LABELLED_YEARS == 0 else []),
            *(["dry-spell"] if year in drought else []),
        ]
        attribute = f' class="{" ".join(classes)}"' if classes else ""
        heads.append(f'<th scope="col"{attribute}>{season(year)}</th>')
    rows = []
    for position, area in enumerate(order):
        cells = "".join(
            f'<td class="{index_class(value)}" style="--i:{round(value, 2):g}">'
            f"{number(value, 1)}</td>"
            if np.isfinite(value)
            else '<td style="--i:0">no data</td>'
            for value in index.loc[area, years]
        )
        rows.append(
            f'<tr data-row="{slug(area)}"{" class=on" if position == 0 else ""}>'
            f'<th scope="row">{escape(area)}</th>{cells}</tr>'
        )
    options = "".join(
        f'<option value="{slug(area)}">{escape(area)}</option>' for area in order
    )
    key = "".join(
        f'<li><i class="swatch {name}"></i>{words.capitalize()}</li>'
        for _, name, words in INDEX_STEPS
    )
    return (
        f"<h3>{escape(heatmap_title(annual).replace("'", '’'))}</h3>"
        '<p class="heat-note">Each area is compared only with its own history. An '
        "index of 0 is its middle year, below 0 is drier and above 0 is wetter.</p>"
        '<p class="pick needs-js"><label for="history-area">Area</label>'
        f'<select id="history-area">{options}</select></p>'
        '<p class="readout needs-js">Point at a year, or press Tab and use the arrow '
        "keys, to read it here.</p>"
        '<table class="heat"><caption>Rain index by area and year. The declared '
        f"drought, {season(drought[0])} to {season(drought[-1])}, is marked.</caption>"
        f'<colgroup><col class="names"><col span="{len(years)}"></colgroup>'
        f'<thead><tr class="span"><td colspan="{before + 1}"></td>'
        f'<th colspan="{len(drought)}" scope="colgroup">Declared drought</th>'
        f'<td colspan="{after}"></td></tr>'
        f'<tr><th class="corner" scope="col">Area</th>{"".join(heads)}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
        f'<ul class="key" aria-label="Key">{key}</ul>'
    )


def median_rank(median: str) -> float:
    """Return the sorting value of a saved median."""
    if pd.isna(median):
        return np.nan
    return float(median) if median.isdigit() else HORIZON_YEARS + 1


def build_table(debt: pd.DataFrame, repayment: pd.DataFrame) -> str:
    """Build the sortable table of all areas."""
    recovery = season(config.RECOVERY_YEAR)
    chance = f"repaid_within_{HORIZON_YEARS}_years"
    merged = by_debt(debt).merge(repayment, on="area", validate="one_to_one")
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
    owed = headings.index("Still owed (mm)")
    head = "".join(
        f'<th scope="col"{" aria-sort=descending" if position == owed else ""}>'
        f'<button type="button" disabled>{escape(text)}</button></th>'
        for position, text in enumerate(headings)
    )
    body = []
    for _, row in merged.iterrows():
        cells = [
            (row["normal_rain_mm"], number(row["normal_rain_mm"])),
            (row["debt_2025_mm"], number(row["debt_2025_mm"])),
            (
                row["debt_2025_months_of_normal_rain"],
                number(row["debt_2025_months_of_normal_rain"], 1),
            ),
            (row["debt_2025_m3_per_ha"], number(row["debt_2025_m3_per_ha"])),
            (row["anomaly_2026_mm"], number(row["anomaly_2026_mm"])),
            (
                row["repaid_share"],
                repaid_text(row["debt_2025_mm"], row["repaid_share"]),
            ),
            (row["remaining_debt_2026_mm"], number(row["remaining_debt_2026_mm"])),
            (row[chance], percent(row[chance])),
            (median_rank(row["median_years"]), median_words(row["median_years"])),
        ]
        data = "".join(
            f"<td{f' data-v="{value:.7g}"' if np.isfinite(value) else ''}>"
            f"{escape(text)}</td>"
            for value, text in cells
        )
        name = escape(row["area"])
        body.append(f'<tr><th scope="row" data-v="{name}">{name}</th>{data}</tr>')
    return (
        '<div class="scroll" role="region" aria-labelledby="table-title" tabindex="0">'
        '<table class="results"><caption><span class="hide" id="table-title">'
        "Rain debt and repayment by area</span></caption>"
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
    )


def build_data(debt: pd.DataFrame, repayment: pd.DataFrame) -> str:
    """Build the JSON used by the script: areas, repayment odds and index wording."""
    order = [slug(area) for area in by_debt(debt)["area"]]
    odds = {
        str(years): {
            "title": odds_title(repayment, years),
            "rows": [
                [slug(area), round(share, 4), text]
                for area, share, text in odds_rows(repayment, years)
            ],
        }
        for years in REPORTED_YEARS
    }
    words = {name: text for _, name, text in INDEX_STEPS}
    return safe_json({"start": order[0], "areas": order, "odds": odds, "words": words})
