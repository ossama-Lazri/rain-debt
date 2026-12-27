"""Les quatre figures du rapport. Les titres viennent des valeurs calculées."""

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
from raindebt.french import (
    MINUS,
    NO_DATA,
    NO_DEBT,
    area_name,
    areas_verb,
    capital,
    in_areas,
    median_words,
    number,
    percent,
    quantity,
    repaid_text,
    repay,
    season,
    still_in_debt,
    typeset,
    year_count,
)
from raindebt.stats import HORIZON_YEARS, REPORTED_YEARS, SIMULATIONS

DPI = 200
TEXT = "#333333"
MUTED = "#5f5f5f"
GRID = "#e3e3e3"
WET = "#018571"
DRY = "#c98a3c"
DARK_DRY = "#7a3e0a"
MISSING = "#bdbdbd"

# Du brun au bleu-vert, en passant par un gris neutre.
INDEX_COLOURS = LinearSegmentedColormap.from_list(
    "dry_wet",
    ["#6b3a06", "#c98a3c", "#ecd9b8", "#f2f2f2", "#b5dcd5", "#3d9e90", "#014d43"],
)
INDEX_MARK = 1.0  # à partir de cet indice, la case porte un signe

SOURCE = typeset(
    "Source : pluie ERA5, par Open-Meteo. Calculs : projet Dette de pluie."
)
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
    """Figure enregistrée et textes qui la décrivent."""

    file_name: str
    title: str
    alt: str


def ledger_title(debt: pd.DataFrame) -> str:
    """Dire combien de zones ont encore une dette."""
    known = debt["remaining_debt_2026_mm"].dropna()
    owing = int(known.gt(0).sum())
    title = capital(still_in_debt(owing, len(known)))
    return typeset(f"{title} après {season(config.RECOVERY_YEAR)}")


def repaid_title(debt: pd.DataFrame) -> str:
    """Donner la plus grande part remboursée et les zones où la dette a augmenté."""
    owed = debt[debt["debt_2025_mm"].gt(0) & debt["repaid_share"].notna()]
    year = season(config.RECOVERY_YEAR)
    if owed.empty:
        return typeset(f"Aucune zone n'avait de dette de pluie avant {year}")
    cleared = int(owed["repaid_share"].ge(1).sum())
    if cleared:
        subject = areas_verb(cleared, len(owed), "a", "ont")
        title = f"En {year}, {subject} remboursé toute leur dette de pluie"
        if cleared == 1:
            title = title.replace("toute leur", "toute sa")
    else:
        best = percent(owed["repaid_share"].clip(lower=0).max())
        title = f"En {year}, aucune zone n'a remboursé plus de {best} de sa dette"
    grew = owed.loc[owed["repaid_share"].lt(0), "area"].tolist()
    if grew:
        title += f" ; la dette a augmenté {in_areas(grew)}"
    return typeset(title)


def heatmap_title(annual: pd.DataFrame) -> str:
    """Comparer les campagnes de la sécheresse à la médiane de chaque zone."""
    seasons = config.DROUGHT_YEARS
    values = annual.loc[annual["hydro_year"].isin(seasons), "rain_index"].dropna()
    dry = int(values.lt(0).sum())
    return typeset(
        f"De {season(seasons[0])} à {season(seasons[-1])}, la pluie est restée sous la "
        f"médiane de la zone dans {dry} cas sur {len(values)}"
    )


def odds_title(repayment: pd.DataFrame, horizon: int = HORIZON_YEARS) -> str:
    """Dire combien de zones remboursent dans au moins la moitié des simulations."""
    chance = repayment[f"repaid_within_{horizon}_years"].dropna()
    likely, total = int(chance.ge(0.5).sum()), len(chance)
    if likely == 1 < total:
        subject = f"une seule des {total} zones rembourse sa dette"
    else:
        subject = repay(likely, total)
        if 1 < likely < total / 2:
            subject = f"seules {subject}"
    return typeset(
        f"{capital(subject)} en {year_count(horizon)} dans au moins la "
        "moitié des simulations"
    )


def wrap_title(title: str, width: int) -> list[str]:
    """Couper un titre en lignes de longueur proche, sans mot isolé."""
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
    """Créer une figure avec son titre, son sous-titre et sa source.

    Les marges sont en pouces : gauche, droite, sous le sous-titre et bas.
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
        edge,
        1 - subtitle_top / height,
        typeset(subtitle),
        fontsize=10,
        color=MUTED,
        va="top",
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
    """Garder la première et la dernière étiquette dans leur cadre."""
    labels = axis.xaxis.get_ticklabels()
    if labels:
        labels[0].set_horizontalalignment("left")
        labels[-1].set_horizontalalignment("right")


def sign_colour(red: float, green: float, blue: float) -> str:
    """Choisir la couleur de texte la plus lisible sur une case."""
    return "white" if 0.299 * red + 0.587 * green + 0.114 * blue < 0.5 else TEXT


def ledger_note(debt: float, remaining: float) -> str:
    """Décrire l'évolution de la dette d'une zone pendant la dernière campagne."""
    if not (np.isfinite(debt) and np.isfinite(remaining)):
        return NO_DATA
    if debt == 0 and remaining == 0:
        return NO_DEBT
    return typeset(f"avant : {quantity(debt)}, reste : {quantity(remaining)}")


def draw_ledger(tables: dict[str, pd.DataFrame], title: str) -> Figure:
    """Dessiner le solde de chaque zone, à la même échelle."""
    debt = tables["debt"].sort_values("remaining_debt_2026_mm", ascending=False)
    seasons = list(DEBT_YEARS)
    balance = tables["annual"].pivot(
        index="area", columns="hydro_year", values="balance_mm"
    )[seasons]
    figure = new_figure(
        11,
        8.5,
        title,
        f"Solde cumulé en mm à la fin de chaque campagne, de {season(seasons[0])} à "
        f"{season(seasons[-1])}. Sous 0, la zone a une dette. La "
        "plus forte dette est en premier.",
        (0.95, 0.25, 0.85, 0.65),
    )
    axes = figure.subplots(3, 4, sharex=True, sharey=True)
    figure.subplots_adjust(hspace=0.36, wspace=0.12)
    colours = [DRY] * (len(seasons) - 1) + [DARK_DRY]
    for axis, row in zip(axes.flat, debt.itertuples(), strict=True):
        values = balance.loc[row.area].to_numpy()
        axis.bar(range(len(seasons)), values, width=0.72, color=colours)
        axis.axhline(0, color=TEXT, linewidth=1)
        axis.grid(axis="y")
        axis.set_title(
            area_name(row.area), loc="left", fontsize=11, fontweight="bold", pad=17
        )
        note = ledger_note(row.debt_2025_mm, row.remaining_debt_2026_mm)
        axis.text(0, 1.03, note, transform=axis.transAxes, fontsize=9, color=TEXT)
        for position in np.flatnonzero(~np.isfinite(values)):
            axis.text(position, 0, "?", ha="center", va="top", color=MUTED)
        axis.yaxis.set_major_formatter(lambda value, _: number(value))
        shown = [0, len(seasons) - 1]
        axis.set_xticks(shown, [season(seasons[position]) for position in shown])
        align_outer_labels(axis)
    lowest = np.nanmin(balance.to_numpy(), initial=0)
    highest = np.nanmax(balance.to_numpy(), initial=0)
    margin = 0.04 * max(highest - lowest, 1)
    axes.flat[0].set_ylim(lowest - margin, highest + margin)
    figure.legend(
        handles=[
            Patch(color=DRY, label=f"{season(seasons[0])} à {season(seasons[-2])}"),
            Patch(color=DARK_DRY, label=f"dernière campagne, {season(seasons[-1])}"),
        ],
        loc="upper right",
        bbox_to_anchor=(1 - 0.2 / 11, 1 - 0.8 / 8.5),
        ncols=2,
        frameon=False,
        fontsize=9.5,
    )
    return figure


def draw_repaid(tables: dict[str, pd.DataFrame], title: str) -> Figure:
    """Dessiner la dette de chaque zone : part remboursée et reste."""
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
        f"Dette de pluie en mm, accumulée de {season(config.DROUGHT_YEARS[0])} à "
        f"{season(config.DROUGHT_YEARS[-1])}. Le pourcentage est la part remboursée en "
        f"{season(config.RECOVERY_YEAR)}.",
        (1.15, 0.45, 0.5, 0.95),
    )
    axis = figure.subplots()
    style = {"height": 0.58, "edgecolor": "white", "linewidth": 1.2}
    axis.barh(rows, repaid, color=WET, label="Remboursé", **style)
    axis.barh(
        rows, owed - repaid, left=repaid, color=DRY, label="Reste à rembourser", **style
    )
    if added.any():
        axis.barh(
            rows,
            added,
            left=owed,
            color=DARK_DRY,
            hatch="////",
            label=f"Dette ajoutée en {season(config.RECOVERY_YEAR)}",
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
    axis.set_yticks(rows, debt["area"].map(area_name))
    axis.set_xlim(0, limit)
    axis.set_xlabel("Dette de pluie (mm)")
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
    """Dessiner l'indice de sécheresse, avec un signe sur les cases marquées."""
    index = (
        tables["annual"]
        .pivot(index="area", columns="hydro_year", values="rain_index")
        .reindex([area.name for area in config.AREAS])
    )
    values, seasons = index.to_numpy(), index.columns.to_numpy()
    figure = new_figure(
        13,
        5.7,
        title,
        f"Indice de sécheresse par campagne, de {season(seasons[0])} à "
        f"{season(seasons[-1])}. 0 : campagne médiane de la zone. Un cas : une zone "
        "pendant une campagne.",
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
    start = np.searchsorted(seasons, config.DROUGHT_YEARS[0])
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
        "Sécheresse déclarée",
        ha="center",
        va="bottom",
        fontsize=9.5,
    )
    axis.invert_yaxis()
    axis.set_yticks(np.arange(len(index)) + 0.5, index.index.map(area_name))
    ticks = np.flatnonzero((seasons % 5 == 0) | (seasons == seasons[-1]))
    axis.set_xticks(ticks + 0.5, [season(year) for year in seasons[ticks]])
    if ticks[-1] - ticks[-2] < 3:
        axis.set_xticks(
            np.delete(ticks, -2) + 0.5,
            [season(year) for year in seasons[np.delete(ticks, -2)]],
        )
    width, height = figure.get_size_inches()
    bar_axis = figure.add_axes(
        (1.15 / width, 0.78 / height, 3.6 / width, 0.15 / height)
    )
    bar = figure.colorbar(mesh, cax=bar_axis, orientation="horizontal")
    bar.outline.set_visible(False)
    bar.set_ticks(
        [-2, -1, 0, 1, 2],
        labels=[f"{MINUS}2 sec", f"{MINUS}1", "0", "1", "2 arrosé"],
    )
    figure.text(
        5.2 / width,
        0.85 / height,
        f"{MINUS} campagne sèche (indice {number(-INDEX_MARK)} ou moins)     "
        f"+ campagne arrosée (indice {number(INDEX_MARK)} ou plus)"
        + (f"     ? {NO_DATA}" if np.isnan(values).any() else ""),
        va="center",
        fontsize=9.5,
    )
    return figure


def draw_odds(tables: dict[str, pd.DataFrame], title: str) -> Figure:
    """Dessiner les chances de remboursement, un cadre par durée."""
    columns = {limit: f"repaid_within_{limit}_years" for limit in REPORTED_YEARS}
    table = tables["repayment"].sort_values(
        [columns[HORIZON_YEARS], columns[REPORTED_YEARS[0]]], na_position="first"
    )
    rows = np.arange(len(table))
    figure = new_figure(
        12,
        6.4,
        title,
        f"Part des {number(SIMULATIONS)} simulations où le solde revient à 0, à partir "
        f"de la fin de {season(config.RECOVERY_YEAR)}. Ce sont des scénarios, pas des "
        "prévisions.",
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
            inside = length > 80  # plus de place à côté de la barre
            axis.text(
                length - 2 if inside else length + 2,
                row,
                percent(share, short=True),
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
        heading = f"En {year_count(limit)}"
        axis.set_title(heading, loc="left", fontsize=11, fontweight="bold")
        axis.grid(axis="x")
        axis.set_xlim(0, 100)
        axis.set_xticks([0, 50, 100], [percent(0), percent(0.5), percent(1)])
        align_outer_labels(axis)
    axes[0].set_yticks(rows, table["area"].map(area_name))
    last = axes[-1]
    last.text(
        1.1,
        1.0,
        "Durée médiane de\nremboursement",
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
                label=typeset(f"{percent(0.5)} : la moitié des simulations"),
            )
        ],
        loc="lower left",
        bbox_to_anchor=(1.05 / 12, 0.34 / 6.4),
        frameon=False,
        fontsize=9.5,
    )
    return figure


def ledger_alt(tables: dict[str, pd.DataFrame]) -> str:
    """Décrire le graphique des soldes."""
    debt = tables["debt"].dropna(subset=["remaining_debt_2026_mm"])
    top = debt.loc[debt["remaining_debt_2026_mm"].idxmax()]
    low = debt.loc[debt["remaining_debt_2026_mm"].idxmin()]
    return typeset(
        f"{len(tables['debt'])} petits graphiques en barres montrent le solde cumulé "
        "de chaque zone. Le reste à rembourser va de "
        f"{quantity(low['remaining_debt_2026_mm'])} {in_areas([low['area']])} à "
        f"{quantity(top['remaining_debt_2026_mm'])} {in_areas([top['area']])}."
    )


def repaid_alt(tables: dict[str, pd.DataFrame]) -> str:
    """Décrire les parts remboursées."""
    ranked = tables["debt"].sort_values("repaid_share", ascending=False)
    shares = ", ".join(
        f"{area_name(row.area)} {repaid_text(row.debt_2025_mm, row.repaid_share)}"
        for row in ranked.itertuples()
    )
    return typeset(f"Barres de la dette et de la part remboursée par zone : {shares}.")


def heatmap_alt(tables: dict[str, pd.DataFrame]) -> str:
    """Décrire les campagnes sèches et arrosées depuis le début de la sécheresse."""
    annual = tables["annual"]
    recent = annual[annual["hydro_year"].isin(DEBT_YEARS)]
    mean = recent.groupby("hydro_year")["rain_index"].mean()
    return typeset(
        "Grille de cases colorées, avec une ligne par zone et une colonne par "
        "campagne : brun pour sec, bleu-vert pour arrosé. Depuis "
        f"{season(DEBT_YEARS[0])}, la campagne la plus sèche en moyenne est "
        f"{season(mean.idxmin())} et la plus arrosée est {season(mean.idxmax())}."
    )


def odds_alt(tables: dict[str, pd.DataFrame]) -> str:
    """Décrire les chances de remboursement."""
    column = f"repaid_within_{HORIZON_YEARS}_years"
    ranked = tables["repayment"].sort_values(column, ascending=False)
    shares = ", ".join(
        f"{area_name(r['area'])} {percent(r[column])}" for _, r in ranked.iterrows()
    )
    return typeset(
        "Quatre graphiques en barres, un par durée. Part des simulations où la dette "
        f"est remboursée en {year_count(HORIZON_YEARS)} : {shares}."
    )


def save_charts(tables: dict[str, pd.DataFrame], folder: Path) -> list[Chart]:
    """Dessiner et enregistrer les quatre figures."""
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
