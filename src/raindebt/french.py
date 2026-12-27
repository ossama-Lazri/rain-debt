"""Règles de langue : nombres, noms, listes, pluriels et traductions d'affichage.

Les fichiers CSV et le code gardent leurs valeurs internes ; elles ne sont traduites
qu'ici, au moment de l'affichage. Les textes s'écrivent avec des espaces et des
apostrophes simples : `typeset` applique ensuite la typographie française.
"""

import re

import numpy as np
import pandas as pd

NBSP = "\N{NO-BREAK SPACE}"
MINUS = "\N{MINUS SIGN}"
APOSTROPHE = "\N{RIGHT SINGLE QUOTATION MARK}"
NO_DATA = "données manquantes"
NO_DEBT = "pas de dette"

# Noms affichés, quand ils diffèrent des noms internes.
DISPLAY_NAMES = {"Zaer": "Zaër", "Saiss": "Saïss"}

VARIABLES = {"rain": "la pluie", "ET0": "l'ET0 (besoin en eau)"}
CONCLUSIONS = {
    "increasing": "en hausse",
    "decreasing": "en baisse",
    "no clear evidence of a trend": "pas de tendance clairement établie",
}
SCENARIOS = {
    "main": "scénario principal",
    "recent 20 years sampled": "tirage dans les 20 dernières campagnes",
    "baseline 1982-2011": "période de référence de 1981/82 à 2010/11",
}
PERIODS = {
    "1982-2019": "1981/82 à 2018/19",
    "2020-2025": "2019/20 à 2024/25",
    "2026": "2025/26",
}
# Contrôles de qualité, dans les tableaux du terminal.
CHECKS = {
    "duplicate_dates": "dates en double",
    "outside_period": "dates hors période",
    "duplicate_dates_era5": "dates en double (ERA5)",
    "outside_period_era5": "dates hors période (ERA5)",
    "missing_days_era5": "jours absents (ERA5)",
    "duplicate_dates_power": "dates en double (POWER)",
    "outside_period_power": "dates hors période (POWER)",
    "missing_days_power": "jours absents (POWER)",
    "missing_rain": "pluie manquante (ERA5)",
    "missing_power_rain": "pluie manquante (POWER)",
    "missing_temperature": "température manquante",
    "negative_rain": "pluie négative",
    "extreme_rain": "pluie extrême",
    "t_min_above_t_max": "minimum au-dessus du maximum",
    "power_unsupported_storms": "fortes pluies POWER non confirmées",
    "temperatures_filled": "températures complétées",
    "incomplete_months": "mois incomplets",
}

_UNITS = r"%|mm\b|m³|°C|km\b|ans?\b|mois\b|jours?\b|Ko\b"


def typeset(text: str) -> str:
    """Appliquer l'apostrophe courbe et les espaces insécables."""
    text = text.replace("'", APOSTROPHE)
    text = re.sub(r" (?=[:;?!»])", NBSP, text)
    text = text.replace("« ", f"«{NBSP}")
    return re.sub(rf"(?<=\d) (?={_UNITS})", NBSP, text)


def say(text: str = "") -> None:
    """Afficher un message dans le terminal."""
    print(typeset(text))


def number(value: float, digits: int = 0) -> str:
    """Écrire un nombre à la française ; une valeur absente devient un texte."""
    if not np.isfinite(value):
        return NO_DATA
    text = f"{value:,.{digits}f}"
    if float(text.replace(",", "")) == 0:
        text = text.lstrip("-")
    return text.translate({ord(","): NBSP, ord("."): ",", ord("-"): MINUS})


def quantity(value: float, unit: str = "mm", digits: int = 0) -> str:
    """Écrire un nombre et son unité ; une valeur absente n'a pas d'unité."""
    text = number(value, digits)
    return f"{text}{NBSP}{unit}" if np.isfinite(value) else text


def percent(share: float, short: bool = False) -> str:
    """Écrire une part en pourcentage, sans cacher les petites valeurs non nulles."""
    if not np.isfinite(share):
        return NO_DATA
    if 0 < share < 0.005:
        return f"<{NBSP}1{NBSP}%" if short else f"moins de 1{NBSP}%"
    return f"{number(100 * share)}{NBSP}%"


def plural(count: float, singular: str, several: str | None = None) -> str:
    """Accorder un mot : le pluriel commence à 2."""
    return singular if abs(count) < 2 else several or f"{singular}s"


def year_count(count: int) -> str:
    """Écrire une durée en années."""
    return f"{count}{NBSP}{plural(count, 'an')}"


def season(hydro_year: int) -> str:
    """Nommer une campagne par ses deux années civiles, comme 2025/26."""
    return f"{hydro_year - 1}/{hydro_year % 100:02d}"


def area_name(area: str) -> str:
    """Donner le nom affiché d'une zone."""
    return DISPLAY_NAMES.get(area, area)


def listed(names: list[str]) -> str:
    """Énumérer des noms de zones, comme dans une phrase."""
    shown = [area_name(name) for name in names]
    return " et ".join([", ".join(shown[:-1]), shown[-1]] if shown[1:] else shown)


def in_areas(names: list[str]) -> str:
    """Situer un fait, comme 'dans la zone Souss'."""
    return f"dans {plural(len(names), 'la zone', 'les zones')} {listed(names)}"


def areas(count: int, total: int | None = None) -> str:
    """Compter des zones : 'aucune zone', '11 des 12 zones', 'les 12 zones'."""
    if count == 0:
        return "aucune zone"
    if total is None:
        return f"{count} {plural(count, 'zone')}"
    if count == total:
        return "la seule zone étudiée" if total == 1 else f"les {total} zones"
    return f"{count} des {total} zones"


def negated(verb: str) -> str:
    """Placer 'ne' ou 'n' avec apostrophe devant un verbe."""
    return f"n{APOSTROPHE}{verb}" if verb[0] in "aeiouyhéèê" else f"ne {verb}"


def areas_verb(
    count: int, total: int | None, singular: str, several: str, negative: bool = False
) -> str:
    """Accorder un verbe avec un nombre de zones, négation comprise."""
    verb = singular if count < 2 else several
    if count == 0 or negative:
        verb = negated(verb)
    return f"{areas(count, total)} {verb}"


def still_in_debt(count: int, total: int) -> str:
    """Dire combien de zones ont encore une dette."""
    if count == 0:
        return areas_verb(0, total, "a", "ont") + " plus de dette de pluie"
    return areas_verb(count, total, "a", "ont") + " encore une dette de pluie"


def repay(count: int, total: int) -> str:
    """Dire combien de zones remboursent leur dette."""
    whose = "leur" if count > 1 else "sa"
    return f"{areas_verb(count, total, 'rembourse', 'remboursent')} {whose} dette"


def capital(text: str) -> str:
    """Mettre une majuscule au début, sans toucher au reste."""
    return text[:1].upper() + text[1:]


def median_words(median: str) -> str:
    """Traduire la durée médiane enregistrée, comme 'plus de 30 ans'."""
    if pd.isna(median):
        return NO_DATA
    if median == "0":
        return NO_DEBT
    if median.isdigit():
        return year_count(int(median))
    return f"plus de {year_count(int(median.removeprefix('more than ')))}"


def repaid_text(debt: float, share: float) -> str:
    """Décrire la part remboursée, y compris quand il n'y en a pas."""
    if not np.isfinite(debt):
        return NO_DATA
    return NO_DEBT if debt == 0 else percent(share)
