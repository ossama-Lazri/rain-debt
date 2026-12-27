"""The four figures of the report. Titles are built from the computed values."""

import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib import rc_context
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

from raindebt import config
from raindebt.debt import DEBT_YEARS
from raindebt.stats import HORIZON_YEARS, REPORTED_YEARS, SIMULATIONS

DPI = 200
TEXT = "#333333"
MUTED = "#5f5f5f"
GRID = "#e3e3e3"
WET = "#018571"
DRY = "#c98a3c"
DARK_DRY = "#7a3e0a"
MISSING = "#bdbdbd"

# Brown to blue-green through a neutral grey.
INDEX_COLOURS = LinearSegmentedColormap.from_list(
    "dry_wet",
    ["#6b3a06", "#c98a3c", "#ecd9b8", "#f2f2f2", "#b5dcd5", "#3d9e90", "#014d43"],
)
INDEX_MARK = 1.0  # cells at or beyond this index carry a sign

SOURCE = "Source: ERA5 rainfall through Open-Meteo. Calculations: Rain Debt."
STYLE = {
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "text.color": TEXT,
    "axes.labelcolor": TEXT,
    "axes.edgecolor": GRID,
    "axes.facecolor": "white",
    "figure.facecolor": "white",
    "axes.axisbelow": True,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.spines.left": False,
    "axes.spines.bottom": False,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "hatch.linewidth": 1.0,
}


@dataclass(frozen=True, slots=True)
class Chart:
    """A saved figure and the words that describe it."""

    file_name: str
    title: str
    alt: str


def season(hydro_year: int) -> str:
    """Name a hydrological year by its two calendar years, such as 2025/26."""
    return f"{hydro_year - 1}/{hydro_year % 100:02d}"


def number(value: float, digits: int = 0) -> str:
    """Format a value with a true minus sign; missing values become words."""
    if not np.isfinite(value):
        return "no data"
    text = f"{value:,.{digits}f}"
    if float(text.replace(",", "")) == 0:
        text = text.lstrip("-")
    return text.replace("-", "\N{MINUS SIGN}")


def percent(share: float) -> str:
    """Format a share as a percentage, keeping small non-zero values visible."""
    if not np.isfinite(share):
        return "no data"
    if 0 < share < 0.005:
        return "<1%"
    return f"{number(100 * share)}%"


def listed(names: list[str]) -> str:
    """Join names as in a sentence."""
    return " and ".join([", ".join(names[:-1]), names[-1]] if names[1:] else names)


def repaid_text(debt: float, share: float) -> str:
    """Describe a repaid share, including the cases where there is none."""
    if not np.isfinite(debt):
        return "no data"
    return "no debt" if debt == 0 else percent(share)


def ledger_title(debt: pd.DataFrame) -> str:
    """State how many areas are still in debt."""
    known = debt["remaining_debt_2026_mm"].dropna()
    owing = int(known.gt(0).sum())
    who = f"All {len(known)}" if owing == len(known) else f"{owing} of {len(known)}"
    if owing == 0:
        who = "None of the"
    return f"{who} farming areas still owe rain after {season(config.RECOVERY_YEAR)}"


def repaid_title(debt: pd.DataFrame) -> str:
    """State the largest repaid share and name the areas where the debt grew."""
    owed = debt[debt["debt_2025_mm"].gt(0) & debt["repaid_share"].notna()]
    year = season(config.RECOVERY_YEAR)
    if owed.empty:
        return f"No area had a rain debt to repay in {year}"
    cleared = int(owed["repaid_share"].ge(1).sum())
    if cleared:
        title = f"{year} cleared the rain debt in {cleared} of {len(owed)} areas"
    else:
        best = percent(owed["repaid_share"].clip(lower=0).max())
        title = f"{year} repaid at most {best} of any area's rain debt"
    grew = owed.loc[owed["repaid_share"].lt(0), "area"].tolist()
    return f"{title}, and the debt grew in {listed(grew)}" if grew else title


def heatmap_title(annual: pd.DataFrame) -> str:
    """Compare the drought years with each area's median year."""
    years = config.DROUGHT_YEARS
    values = annual.loc[annual["hydro_year"].isin(years), "rain_index"].dropna()
    dry = int(values.lt(0).sum())
    return (
        f"From {season(years[0])} to {season(years[-1])}, rain was below the area's "
        f"median in {dry} of {len(values)} cases"
    )


def odds_title(repayment: pd.DataFrame, years: int = HORIZON_YEARS) -> str:
    """State how many areas repay in at least half of the simulations."""
    chance = repayment[f"repaid_within_{years}_years"].dropna()
    likely = int(chance.ge(0.5).sum())
    only = "Only " if 0 < likely < len(chance) / 2 else ""
    who = f"{only}{likely} of {len(chance)}" if likely else "None of the"
    verb = "repays its" if likely == 1 else "repay their"
    return (
        f"{who} areas {verb} debt within {years} years in at least half of simulations"
    )


def wrap_title(title: str, width: int) -> list[str]:
    """Wrap a title into lines of similar length, so no word is left alone."""
    count = len(textwrap.wrap(title, width))
    options = (textwrap.wrap(title, size) for size in range(width // 2, width + 1))
    return next(lines for lines in options if len(lines) <= count)


def new_figure(
    width: float,
    height: float,
    title: str,
    subtitle: str,
    margins: tuple[float, float, float, float],
) -> Figure:
    """Create a figure with its title, subtitle and source line.

    Margins are in inches: left, right, below the subtitle, and bottom.
    """
    figure = Figure(figsize=(width, height))
    edge = 0.25 / width
    lines = wrap_title(title, int(width * 7.6))
    subtitle_top = 0.22 + 0.29 * len(lines) + 0.06
    figure.text(
        edge,
        1 - 0.22 / height,
        "\n".join(lines),
        fontsize=15,
        fontweight="bold",
        va="top",
    )
    figure.text(
        edge, 1 - subtitle_top / height, subtitle, fontsize=10, color=MUTED, va="top"
    )
    figure.text(edge, 0.12 / height, SOURCE, fontsize=8.5, color=MUTED, va="bottom")
    left, right, below, bottom = margins
    figure.subplots_adjust(
        left=left / width,
        right=1 - right / width,
        top=1 - (subtitle_top + 0.2 + below) / height,
        bottom=bottom / height,
    )
    return figure


def align_outer_labels(axis: Axes) -> None:
    """Keep the first and last x labels inside their panel."""
    labels = axis.xaxis.get_ticklabels()
    if labels:
        labels[0].set_horizontalalignment("left")
        labels[-1].set_horizontalalignment("right")


def sign_colour(red: float, green: float, blue: float) -> str:
    """Return the text colour that reads best on a cell."""
    return "white" if 0.299 * red + 0.587 * green + 0.114 * blue < 0.5 else TEXT


def ledger_note(debt: float, remaining: float) -> str:
    """Describe the change of one area's debt during the wet year."""
    if not (np.isfinite(debt) and np.isfinite(remaining)):
        return "no data"
    if debt == 0 and remaining == 0:
        return "no debt"
    return f"owed {number(debt)} mm, now {number(remaining)} mm"


def draw_ledger(tables: dict[str, pd.DataFrame], title: str) -> Figure:
    """Draw the balance of each area as small panels on one scale."""
    debt = tables["debt"].sort_values("remaining_debt_2026_mm", ascending=False)
    years = list(DEBT_YEARS)
    balance = tables["annual"].pivot(
        index="area", columns="hydro_year", values="balance_mm"
    )[years]
    figure = new_figure(
        11,
        8.5,
        title,
        f"Rain balance in mm since September {DEBT_YEARS[0] - 1}, at the end of each "
        f"hydrological year ({season(years[0])} to {season(years[-1])}). "
        "Below 0 = debt. Largest debt first.",
        (0.95, 0.25, 0.85, 0.65),
    )
    axes = figure.subplots(3, 4, sharex=True, sharey=True)
    figure.subplots_adjust(hspace=0.36, wspace=0.12)
    colours = [DRY] * (len(years) - 1) + [DARK_DRY]
    for axis, row in zip(axes.flat, debt.itertuples(), strict=True):
        values = balance.loc[row.area].to_numpy()
        axis.bar(range(len(years)), values, width=0.72, color=colours)
        axis.axhline(0, color=TEXT, linewidth=1)
        axis.grid(axis="y")
        axis.set_title(row.area, loc="left", fontsize=11, fontweight="bold", pad=17)
        note = ledger_note(row.debt_2025_mm, row.remaining_debt_2026_mm)
        axis.text(0, 1.03, note, transform=axis.transAxes, fontsize=9, color=TEXT)
        for position in np.flatnonzero(~np.isfinite(values)):
            axis.text(position, 0, "?", ha="center", va="top", color=MUTED)
        axis.yaxis.set_major_formatter(lambda value, _: number(value))
        shown = [0, len(years) - 1]
        axis.set_xticks(shown, [season(years[position]) for position in shown])
        align_outer_labels(axis)
    lowest = np.nanmin(balance.to_numpy(), initial=0)
    highest = np.nanmax(balance.to_numpy(), initial=0)
    margin = 0.04 * max(highest - lowest, 1)
    axes.flat[0].set_ylim(lowest - margin, highest + margin)
    figure.legend(
        handles=[
            Patch(color=DRY, label=f"{season(years[0])} to {season(years[-2])}"),
            Patch(color=DARK_DRY, label=f"{season(years[-1])}, the wet season"),
        ],
        loc="upper right",
        bbox_to_anchor=(1 - 0.2 / 11, 1 - 0.8 / 8.5),
        ncols=2,
        frameon=False,
        fontsize=9.5,
    )
    return figure


def draw_repaid(tables: dict[str, pd.DataFrame], title: str) -> Figure:
    """Draw the debt of each area split into the repaid and the remaining part."""
    debt = tables["debt"].sort_values("repaid_share", na_position="first")
    owed = debt["debt_2025_mm"].fillna(0).to_numpy()
    anomaly = debt["anomaly_2026_mm"].fillna(0).to_numpy()
    repaid = np.clip(anomaly, 0, owed)
    added = np.where(owed > 0, np.maximum(-anomaly, 0), 0)
    rows = np.arange(len(debt))

    figure = new_figure(
        10,
        6.4,
        title,
        f"Rain debt in mm built up from {season(config.DROUGHT_YEARS[0])} to "
        f"{season(config.DROUGHT_YEARS[-1])}, and the part repaid by "
        f"{season(config.RECOVERY_YEAR)}. Label: share repaid.",
        (1.15, 0.45, 0.5, 0.95),
    )
    axis = figure.subplots()
    style = {"height": 0.58, "edgecolor": "white", "linewidth": 1.2}
    axis.barh(rows, repaid, color=WET, label="Repaid", **style)
    axis.barh(rows, owed - repaid, left=repaid, color=DRY, label="Still owed", **style)
    if added.any():
        axis.barh(
            rows,
            added,
            left=owed,
            color=DARK_DRY,
            hatch="////",
            label=f"Added in {season(config.RECOVERY_YEAR)}",
            **style,
        )
    ends = owed + added
    limit = max(ends.max(), 1) * 1.1
    for row, end, before, share in zip(
        rows, ends, debt["debt_2025_mm"], debt["repaid_share"], strict=True
    ):
        axis.text(
            end + limit * 0.008,
            row,
            repaid_text(before, share),
            va="center",
            fontweight="bold",
        )
    axis.set_yticks(rows, debt["area"])
    axis.set_xlim(0, limit)
    axis.set_xlabel("Rain debt (mm)")
    axis.xaxis.set_major_formatter(lambda value, _: number(value))
    axis.grid(axis="x")
    axis.legend(
        loc="lower left",
        bbox_to_anchor=(-0.01, 1.0),
        ncols=3,
        frameon=False,
        borderaxespad=0.2,
    )
    return figure


def draw_heatmap(tables: dict[str, pd.DataFrame], title: str) -> Figure:
    """Draw the drought index of every area and year, with signs on extreme cells."""
    index = (
        tables["annual"]
        .pivot(index="area", columns="hydro_year", values="rain_index")
        .reindex([area.name for area in config.AREAS])
    )
    values, years = index.to_numpy(), index.columns.to_numpy()
    figure = new_figure(
        13,
        5.7,
        title,
        "Standardised annual rainfall index by hydrological year, "
        f"{season(years[0])} to {season(years[-1])}. 0 = the area's median year. "
        "A case is one area in one year.",
        (1.15, 0.3, 0.45, 1.55),
    )
    axis = figure.subplots()
    limit = np.nanmax(np.abs(values), initial=INDEX_MARK)
    colours = INDEX_COLOURS.with_extremes(bad=MISSING)
    scale = Normalize(-limit, limit)
    masked = np.ma.masked_invalid(values)
    fills = colours(scale(masked))
    mesh = axis.pcolormesh(
        masked,
        cmap=colours,
        norm=scale,
        edgecolor="white",
        linewidth=0.8,
    )
    for sign, mask in {
        "\N{MINUS SIGN}": values <= -INDEX_MARK,
        "+": values >= INDEX_MARK,
        "?": ~np.isfinite(values),
    }.items():
        for row, column in np.argwhere(mask):
            axis.text(
                column + 0.5,
                row + 0.47,
                sign,
                ha="center",
                va="center",
                color=sign_colour(*fills[row, column, :3]),
                fontweight="bold",
            )
    start = np.searchsorted(years, config.DROUGHT_YEARS[0])
    span = len(config.DROUGHT_YEARS)
    axis.add_patch(
        Rectangle(
            (start, 0),
            span,
            len(index),
            fill=False,
            edgecolor=TEXT,
            linewidth=1.8,
            clip_on=False,
        )
    )
    axis.text(
        start + span / 2,
        -0.2,
        "Declared drought",
        ha="center",
        va="bottom",
        fontsize=9.5,
    )
    axis.invert_yaxis()
    axis.set_yticks(np.arange(len(index)) + 0.5, index.index)
    ticks = np.flatnonzero((years % 5 == 0) | (years == years[-1]))
    axis.set_xticks(ticks + 0.5, [season(year) for year in years[ticks]])
    if ticks[-1] - ticks[-2] < 3:
        axis.set_xticks(
            np.delete(ticks, -2) + 0.5,
            [season(year) for year in years[np.delete(ticks, -2)]],
        )
    width, height = figure.get_size_inches()
    bar_axis = figure.add_axes(
        (1.15 / width, 0.78 / height, 3.6 / width, 0.15 / height)
    )
    bar = figure.colorbar(mesh, cax=bar_axis, orientation="horizontal")
    bar.outline.set_visible(False)
    bar.set_ticks(
        [-2, -1, 0, 1, 2],
        labels=["\N{MINUS SIGN}2 dry", "\N{MINUS SIGN}1", "0", "1", "2 wet"],
    )
    figure.text(
        5.2 / width,
        0.85 / height,
        f"\N{MINUS SIGN} dry year (index {number(-INDEX_MARK)} or less)     "
        f"+ wet year (index {number(INDEX_MARK)} or more)"
        + ("     ? no data" if np.isnan(values).any() else ""),
        va="center",
        fontsize=9.5,
    )
    return figure


def draw_odds(tables: dict[str, pd.DataFrame], title: str) -> Figure:
    """Draw the repayment probability of each area, one panel per time limit."""
    columns = {limit: f"repaid_within_{limit}_years" for limit in REPORTED_YEARS}
    table = tables["repayment"].sort_values(
        [columns[HORIZON_YEARS], columns[REPORTED_YEARS[0]]], na_position="first"
    )
    rows = np.arange(len(table))
    figure = new_figure(
        12,
        6.4,
        title,
        f"Share of {SIMULATIONS:,} simulations in which the balance returns to 0, "
        f"counted from {season(config.RECOVERY_YEAR)}. Scenarios, not forecasts.",
        (1.15, 1.75, 0.6, 0.95),
    )
    axes = figure.subplots(1, len(columns), sharey=True, sharex=True)
    figure.subplots_adjust(wspace=0.1)
    for axis, (limit, column) in zip(axes, columns.items(), strict=True):
        shares = table[column].to_numpy()
        axis.barh(rows, np.nan_to_num(100 * shares), height=0.58, color=WET)
        axis.axvline(50, color=MUTED, linewidth=1.3, linestyle=(0, (5, 3)))
        for row, share in zip(rows, shares, strict=True):
            length = 100 * np.nan_to_num(share)
            inside = length > 80  # no room left beside the bar
            axis.text(
                length - 2 if inside else length + 2,
                row,
                percent(share),
                ha="right" if inside else "left",
                va="center",
                fontsize=9.5,
                color="white" if inside else TEXT,
                bbox={
                    "facecolor": WET if inside else "white",
                    "edgecolor": "none",
                    "pad": 0.8,
                },
            )
        axis.set_title(
            f"Within {limit} years", loc="left", fontsize=11, fontweight="bold"
        )
        axis.grid(axis="x")
        axis.set_xlim(0, 100)
        axis.set_xticks([0, 50, 100], ["0%", "50%", "100%"])
        align_outer_labels(axis)
    axes[0].set_yticks(rows, table["area"])
    last = axes[-1]
    last.text(
        1.1,
        1.0,
        "Half of simulations\nrepaid after",
        transform=last.transAxes,
        fontsize=9.5,
        fontweight="bold",
        va="bottom",
    )
    for row, median in zip(rows, table["median_years"], strict=True):
        last.text(110, row, median_words(median), va="center", fontsize=9.5)
    figure.legend(
        handles=[
            Line2D(
                [],
                [],
                color=MUTED,
                linewidth=1.3,
                linestyle=(0, (5, 3)),
                label="50%: half of simulations",
            )
        ],
        loc="lower left",
        bbox_to_anchor=(1.05 / 12, 0.34 / 6.4),
        frameon=False,
        fontsize=9.5,
    )
    return figure


def median_words(median: str) -> str:
    """Turn the saved median into words, such as 'more than 30 years'."""
    if pd.isna(median):
        return "no data"
    if median == "0":
        return "no debt"
    return f"{median} year" if median == "1" else f"{median} years"


def ledger_alt(tables: dict[str, pd.DataFrame]) -> str:
    """Describe the ledger in words."""
    debt = tables["debt"].dropna(subset=["remaining_debt_2026_mm"])
    top = debt.loc[debt["remaining_debt_2026_mm"].idxmax()]
    low = debt.loc[debt["remaining_debt_2026_mm"].idxmin()]
    return (
        "Twelve small bar charts of the rain balance of each area. The debt still "
        f"owed ranges from {number(low['remaining_debt_2026_mm'])} mm in {low['area']} "
        f"to {number(top['remaining_debt_2026_mm'])} mm in {top['area']}."
    )


def repaid_alt(tables: dict[str, pd.DataFrame]) -> str:
    """Describe the repaid shares in words."""
    ranked = tables["debt"].sort_values("repaid_share", ascending=False)
    shares = ", ".join(
        f"{row.area} {repaid_text(row.debt_2025_mm, row.repaid_share)}"
        for row in ranked.itertuples()
    )
    return f"Horizontal bars of the debt and the share repaid by area: {shares}."


def heatmap_alt(tables: dict[str, pd.DataFrame]) -> str:
    """Describe the wet and dry years since the start of the drought."""
    annual = tables["annual"]
    recent = annual[annual["hydro_year"].isin(DEBT_YEARS)]
    mean = recent.groupby("hydro_year")["rain_index"].mean()
    return (
        "Grid of coloured cells, one row per area and one column per year, brown for "
        f"dry and blue-green for wet. Since {season(DEBT_YEARS[0])}, the driest year "
        f"on average was {season(mean.idxmin())} and the "
        f"wettest {season(mean.idxmax())}."
    )


def odds_alt(tables: dict[str, pd.DataFrame]) -> str:
    """Describe the repayment probabilities in words."""
    column = f"repaid_within_{HORIZON_YEARS}_years"
    ranked = tables["repayment"].sort_values(column, ascending=False)
    shares = ", ".join(
        f"{r['area']} {percent(r[column])}" for _, r in ranked.iterrows()
    )
    return (
        f"Four panels of horizontal bars, one per time limit. Share of simulations "
        f"repaid within {HORIZON_YEARS} years: {shares}."
    )


def save_charts(tables: dict[str, pd.DataFrame], folder: Path) -> list[Chart]:
    """Draw and save the four figures."""
    folder.mkdir(parents=True, exist_ok=True)
    Draw = Callable[[dict[str, pd.DataFrame], str], Figure]
    Describe = Callable[[dict[str, pd.DataFrame]], str]
    figures: dict[str, tuple[str, Draw, Describe]] = {
        "debt_ledger": (ledger_title(tables["debt"]), draw_ledger, ledger_alt),
        "repaid_share": (repaid_title(tables["debt"]), draw_repaid, repaid_alt),
        "drought_heatmap": (
            heatmap_title(tables["annual"]),
            draw_heatmap,
            heatmap_alt,
        ),
        "repayment_odds": (odds_title(tables["repayment"]), draw_odds, odds_alt),
    }
    charts = []
    for name, (title, draw, describe) in figures.items():
        with rc_context(STYLE):
            draw(tables, title).savefig(folder / f"{name}.png", dpi=DPI)
        charts.append(Chart(f"{name}.png", title, describe(tables)))
    return charts
