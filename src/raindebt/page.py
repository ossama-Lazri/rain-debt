"""Morceaux HTML de la page web. Chaque valeur vient des tables traitées."""

import json
import re
from html import escape
from importlib.resources import files

import numpy as np
import pandas as pd

from raindebt import config
from raindebt.charts import heatmap_title, odds_title
from raindebt.debt import DEBT_YEARS
from raindebt.french import (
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
    season,
    still_in_debt,
    typeset,
    year_count,
)
from raindebt.stats import HORIZON_YEARS, REPORTED_YEARS

# Classe et description de l'indice, à partir de sa plus petite valeur arrondie à 0,1.
INDEX_STEPS = (
    (-np.inf, "d3", "très sèche"),
    (-1.4, "d2", "sèche"),
    (-0.9, "d1", "plus sèche que la médiane"),
    (-0.4, "m0", "proche de la médiane"),
    (0.5, "w1", "plus arrosée que la médiane"),
    (1.0, "w2", "arrosée"),
    (1.5, "w3", "très arrosée"),
)
NORMAL_LABEL = (
    f"Pluie normale (moyenne de {season(config.BASELINE_YEARS[0])} à "
    f"{season(config.BASELINE_YEARS[-1])})"
)
LABELLED_YEARS = 5  # une campagne sur cinq est écrite sur la grande grille


def asset(name: str) -> str:
    """Lire un fichier du dossier web."""
    return files("raindebt").joinpath("web", name).read_text(encoding="utf-8")


def text(words: str) -> str:
    """Préparer un texte français pour le HTML."""
    return escape(typeset(words))


def slug(area: str) -> str:
    """Tirer un identifiant du nom interne d'une zone, comme 'souss'."""
    return re.sub(r"[^a-z0-9]+", "-", area.lower()).strip("-")


def by_debt(debt: pd.DataFrame) -> pd.DataFrame:
    """Classer les zones par dette restante ; les valeurs manquantes à la fin."""
    return debt.sort_values("remaining_debt_2026_mm", ascending=False, kind="stable")


def safe_json(value: object) -> str:
    """Encoder du JSON qui ne peut ni ouvrir ni fermer une balise."""
    encoded = json.dumps(
        value, ensure_ascii=True, allow_nan=False, separators=(",", ":")
    )
    for character in "<>&":
        encoded = encoded.replace(character, f"\\u{ord(character):04x}")
    return encoded


def bars(before: float, after: float, scale: float) -> str:
    """Dessiner une dette : le reste, la part remboursée et la part ajoutée."""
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
    """Dire ce que la dernière campagne a changé à une dette."""
    if not (np.isfinite(before) and np.isfinite(after)):
        return NO_DATA
    if after > before:
        change = quantity(after - before)
        if before > 0:
            return f"La dette a augmenté de {change}"
        return f"Nouvelle dette de {change}"
    if before == 0:
        return NO_DEBT
    return (
        "Dette remboursée" if after == 0 else typeset(f"Remboursé : {percent(share)}")
    )


def build_headline(debt: pd.DataFrame) -> list[str]:
    """Dire en deux phrases si la dette dure après la sécheresse."""
    owing = debt["remaining_debt_2026_mm"].dropna().gt(0)
    if owing.all():
        second = "La dette de pluie, non."
    elif owing.any():
        count = areas_verb(int(owing.sum()), len(owing), "a", "ont")
        second = f"{count} encore une dette."
    else:
        second = "La dette de pluie est remboursée."
    return ["La sécheresse est finie.", second]


def build_lead(debt: pd.DataFrame) -> str:
    """Donner le résultat principal en deux phrases."""
    owing = debt["remaining_debt_2026_mm"].dropna().gt(0)
    share = debt["repaid_share"].median()
    year = season(config.RECOVERY_YEAR)
    result = capital(still_in_debt(int(owing.sum()), len(owing)))
    if pd.isna(share):
        return typeset(f"{result} après la campagne agricole {year}.")
    repaid = "n'a remboursé que" if 0 <= share < 0.5 else "a remboursé"
    return typeset(
        f"La campagne {year} {repaid} {percent(share)} de la dette dans une zone "
        f"typique (médiane). {result}."
    )


def build_definition() -> str:
    """Expliquer la dette de pluie, la campagne agricole et le millimètre."""
    return typeset(
        "La dette de pluie, c'est la pluie qui a manqué depuis septembre "
        f"{config.DROUGHT_YEARS[0] - 1} par rapport à la normale. Une campagne "
        "agricole va du 1er septembre au 31 août. Un millimètre (mm) correspond "
        "à un litre d'eau par mètre carré."
    )


def build_hero(debt: pd.DataFrame) -> str:
    """Dessiner les zones en colonnes sous la ligne de la pluie normale."""
    recovery = season(config.RECOVERY_YEAR)
    ranked = by_debt(debt)
    depth = ranked[["debt_2025_mm", "remaining_debt_2026_mm"]].max().max()
    scale = depth if depth > 0 else 1
    items = []
    for row in ranked.itertuples():
        before, after = row.debt_2025_mm, row.remaining_debt_2026_mm
        known = np.isfinite(before) and np.isfinite(after)
        amount = quantity(after) if known else NO_DATA
        note = change_note(before, after, row.repaid_share)
        detail = text(f" à rembourser. Dette avant {recovery} : {quantity(before)}. ")
        items.append(
            f'<li><a href="#zone={slug(row.area)}" data-area="{slug(row.area)}">'
            f'<span class="name">{escape(area_name(row.area))}</span> '
            f'<span class="amount">{amount}'
            f'<span class="hide">{detail if known else ""}</span></span>'
            f'<span class="well">{bars(before, after, scale)}</span>'
            f'<span class="said">{note if known else ""}</span></a></li>'
        )
    return (
        '<div class="depth"><div class="deep">'
        '<p class="normal">Pluie normale</p>'
        f'<ol class="wells" aria-label="Reste à rembourser par zone après {recovery}, '
        f'plus forte dette en premier">{"".join(items)}</ol></div>'
        '<div class="guide"><p class="note">Choisir une zone pour voir son '
        'historique.</p><ul class="key" aria-label="Légende">'
        '<li><i class="owed"></i>Reste à rembourser (valeur affichée)</li>'
        f'<li><i class="back"></i>Remboursé en {recovery}</li>'
        f'<li><i class="grew"></i>Dette ajoutée en {recovery}</li></ul></div></div>'
    )


def area_sentence(row: pd.Series) -> str:
    """Décrire simplement la dette d'une zone."""
    before, after = row["debt_2025_mm"], row["remaining_debt_2026_mm"]
    name, where = area_name(row["area"]), in_areas([row["area"]])
    recovery = season(config.RECOVERY_YEAR)
    first, last = season(config.DROUGHT_YEARS[0]), season(config.DROUGHT_YEARS[-1])
    if not (np.isfinite(before) and np.isfinite(after)):
        return typeset(
            "Les données ne suffisent pas pour calculer la dette de pluie de la zone "
            f"{name}."
        )
    if before == 0:
        start = f"La zone {name} n'avait pas de dette de pluie à la fin de {last}."
        end = f"À la fin de {recovery}, sa dette est de {quantity(after)}."
        return typeset(f"{start} {end}" if after else start)
    months = number(row["debt_2025_months_of_normal_rain"])
    start = (
        f"De {first} à {last}, il a manqué {quantity(before)} de pluie {where}. C'est "
        f"l'équivalent de {months} mois de pluie normale."
    )
    if after > before:
        end = (
            f"La campagne {recovery} a été plus sèche que la normale : la dette a "
            f"augmenté et atteint {quantity(after)}."
        )
    elif after == 0:
        end = f"La campagne {recovery} a apporté assez de pluie pour tout rembourser."
    else:
        end = (
            f"La campagne {recovery} a remboursé {percent(row['repaid_share'])} de "
            f"cette dette. Il reste {quantity(after)} à rembourser."
        )
    return typeset(f"{start} {end}")


def balance_chart(balance: pd.Series) -> str:
    """Dessiner le solde d'une zone à la fin de chaque campagne."""
    values = balance.reindex(list(DEBT_YEARS)).to_numpy(dtype=float)
    if np.isnan(values).all():
        return f"<h4>{text(f'Solde par campagne : {NO_DATA}')}</h4>"
    low, high = min(np.nanmin(values), 0), max(np.nanmax(values), 0)
    scale = (high - low) or 1
    if low < 0:
        deepest = season(DEBT_YEARS[int(np.nanargmin(values))])
        title = f"Dette la plus forte : {quantity(-low)}, à la fin de {deepest}"
    else:
        title = "Le solde n'est jamais passé sous la normale"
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
        f"<h4>{text(title)}</h4>"
        f'<ol class="balance{flat}" style="--up:{high / scale:.4f};'
        f'--down:{-low / scale:.4f}">{"".join(items)}</ol>'
        '<p class="note chart-note">'
        + text(
            "Solde cumulé à la fin de chaque campagne, en mm. Sous la ligne, la zone a "
            "une dette. Barre vide : dette remboursée. Barre brun foncé : dette "
            "ajoutée. Chaque zone a sa propre échelle."
        )
        + "</p>"
    )


def build_explorer(debt: pd.DataFrame, annual: pd.DataFrame) -> str:
    """Construire le choix de la zone et un panneau par zone."""
    ranked = by_debt(debt)
    recovery = season(config.RECOVERY_YEAR)
    links, panels = [], []
    for position, (_, row) in enumerate(ranked.iterrows()):
        name, key = escape(area_name(row["area"])), slug(row["area"])
        before = row["debt_2025_mm"]
        current = ' aria-current="true"' if position == 0 else ""
        links.append(
            f'<li><a href="#zone={key}" data-area="{key}"{current}>{name}</a></li>'
        )
        facts = {
            NORMAL_LABEL: quantity(row["normal_rain_mm"]),
            f"Dette avant {recovery}": quantity(before),
            f"Part remboursée en {recovery}": (
                "Rien, la dette a augmenté"
                if row["remaining_debt_2026_mm"] > before
                else repaid_text(before, row["repaid_share"])
            ),
            "Reste à rembourser": quantity(row["remaining_debt_2026_mm"]),
        }
        listed_facts = "".join(
            f"<div><dt>{label}</dt><dd>{value}</dd></div>"
            for label, value in facts.items()
        )
        balance = annual[annual["area"].eq(row["area"])].set_index("hydro_year")
        panels.append(
            f'<article class="panel{" on" if position == 0 else ""}" '
            f'id="zone={key}" data-panel="{key}">'
            f'<span class="old" id="area={key}"></span>'
            f'<div><h3 tabindex="-1">{name}</h3>'
            f'<p class="summary">{escape(area_sentence(row))}</p>'
            f'<dl class="facts">{listed_facts}</dl></div>'
            f"<div>{balance_chart(balance['balance_mm'])}</div></article>"
        )
    return (
        f'<ol class="picker" aria-label="Choisir une zone">{"".join(links)}</ol>'
        f'<div class="panels">{"".join(panels)}</div>'
    )


def odds_rows(repayment: pd.DataFrame, limit: int) -> list[tuple[str, float, str]]:
    """Classer les zones pour une durée : nom, part et texte."""
    column = f"repaid_within_{limit}_years"
    ranked = repayment.sort_values(column, ascending=False, kind="stable")
    return [
        (area, 0.0 if pd.isna(share) else float(share), percent(share, short=True))
        for area, share in zip(ranked["area"], ranked[column], strict=True)
    ]


def build_repayment(repayment: pd.DataFrame) -> str:
    """Construire le choix de la durée et les barres de la plus longue."""
    choices = "".join(
        f'<label><input type="radio" name="period" value="{limit}"'
        f"{' checked' if limit == HORIZON_YEARS else ''}>"
        f"<span>{year_count(limit)}</span></label>"
        for limit in REPORTED_YEARS
    )
    items = "".join(
        f'<li data-odds="{slug(area)}">{escape(area_name(area))}<span class="track">'
        f'<i style="--s:{share:.4f}"></i></span><b>{escape(words)}</b></li>'
        for area, share, words in odds_rows(repayment, HORIZON_YEARS)
    )
    return (
        '<div class="split"><div>'
        '<fieldset class="choice needs-js"><legend>Durée de remboursement</legend>'
        f"<div>{choices}</div></fieldset>"
        '<p class="caution">Ce sont des scénarios, pas des prévisions. Chaque '
        "simulation enchaîne des campagnes passées, tirées au hasard.</p></div>"
        f'<div><h3 id="odds-title">{escape(odds_title(repayment))}</h3>'
        '<p class="scale" aria-hidden="true"><span>'
        f"Moitié ({percent(0.5)})</span></p>"
        '<ol class="odds" aria-label="Part des simulations où la dette est '
        f'remboursée, par ordre décroissant">{items}</ol></div></div>'
    )


def index_class(value: float) -> str:
    """Donner la classe de couleur d'un indice."""
    shown = round(value, 1)
    return [name for start, name, _ in INDEX_STEPS if shown >= start][-1]


def build_history(annual: pd.DataFrame, debt: pd.DataFrame) -> str:
    """Construire le tableau des indices, affiché en grille ou en frise."""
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
            else f'<td style="--i:0">{NO_DATA}</td>'
            for value in index.loc[area, years]
        )
        rows.append(
            f'<tr data-row="{slug(area)}"{" class=on" if position == 0 else ""}>'
            f'<th scope="row">{escape(area_name(area))}</th>{cells}</tr>'
        )
    options = "".join(
        f'<option value="{slug(area)}">{escape(area_name(area))}</option>'
        for area in order
    )
    key = "".join(
        f'<li><i class="swatch {name}"></i>{capital(words)}</li>'
        for _, name, words in INDEX_STEPS
    )
    return (
        f"<h3>{escape(heatmap_title(annual))}</h3>"
        '<p class="heat-note">'
        + text(
            "L'indice de sécheresse compare chaque campagne à l'historique de la même "
            "zone. Il vaut 0 pour la campagne médiane. Plus il est bas, plus la "
            "campagne est sèche."
        )
        + "</p>"
        '<p class="pick needs-js"><label for="history-area">Zone</label>'
        f'<select id="history-area">{options}</select></p>'
        '<p class="readout needs-js">Survoler une case, ou utiliser Tab puis les '
        "flèches, pour lire sa valeur ici.</p>"
        '<table class="heat"><caption>Indice de sécheresse par zone et par '
        f"campagne. La sécheresse déclarée va de {season(drought[0])} à "
        f"{season(drought[-1])}.</caption>"
        f'<colgroup><col class="names"><col span="{len(years)}"></colgroup>'
        f'<thead><tr class="span"><td colspan="{before + 1}"></td>'
        f'<th colspan="{len(drought)}" scope="colgroup">Sécheresse déclarée</th>'
        f'<td colspan="{after}"></td></tr>'
        f'<tr><th class="corner" scope="col">Zone</th>{"".join(heads)}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
        f'<ul class="key" aria-label="Légende">{key}</ul>'
    )


def median_rank(median: str) -> float:
    """Donner la valeur de tri d'une durée médiane."""
    if pd.isna(median):
        return np.nan
    return float(median) if median.isdigit() else HORIZON_YEARS + 1


def build_table(debt: pd.DataFrame, repayment: pd.DataFrame) -> str:
    """Construire le tableau de toutes les zones, avec tri."""
    recovery = season(config.RECOVERY_YEAR)
    chance = f"repaid_within_{HORIZON_YEARS}_years"
    merged = by_debt(debt).merge(repayment, on="area", validate="one_to_one")
    headings = [
        "Zone",
        "Pluie normale (mm par campagne)",
        f"Dette avant {recovery} (mm)",
        "Dette (mois de pluie normale)",
        "Dette (m³ par hectare)",
        f"Écart à la normale en {recovery} (mm)",
        "Part remboursée",
        "Reste à rembourser (mm)",
        f"Dette remboursée en {year_count(HORIZON_YEARS)} (part des simulations)",
        "Durée médiane de remboursement",
    ]
    owed = headings.index("Reste à rembourser (mm)")
    head = "".join(
        f'<th scope="col"{" aria-sort=descending" if position == owed else ""}>'
        f'<button type="button" disabled>{escape(words)}</button></th>'
        for position, words in enumerate(headings)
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
            f"{escape(words)}</td>"
            for value, words in cells
        )
        name = escape(area_name(row["area"]))
        body.append(f'<tr><th scope="row" data-v="{name}">{name}</th>{data}</tr>')
    return (
        '<div class="scroll" role="region" aria-labelledby="table-title" tabindex="0">'
        '<table class="results"><caption><span class="hide" id="table-title">'
        "Dette de pluie et remboursement par zone</span></caption>"
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"
    )


def build_data(debt: pd.DataFrame, repayment: pd.DataFrame) -> str:
    """Préparer le JSON du script : zones, chances de remboursement et textes."""
    order = [slug(area) for area in by_debt(debt)["area"]]
    odds = {
        str(limit): {
            "title": odds_title(repayment, limit),
            "rows": [
                [slug(area), round(share, 4), words]
                for area, share, words in odds_rows(repayment, limit)
            ],
        }
        for limit in REPORTED_YEARS
    }
    words = {name: f"campagne {words}" for _, name, words in INDEX_STEPS}
    return safe_json({"start": order[0], "areas": order, "odds": odds, "words": words})
