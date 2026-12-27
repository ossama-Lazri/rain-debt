"""Point d'entrée en ligne de commande : python -m raindebt."""

import argparse
import sys
from collections.abc import Callable, Sequence
from typing import NoReturn

import requests

from raindebt import __version__, clean, climate, config, debt, fetch, report, stats
from raindebt.french import NBSP, area_name, number, say, season, typeset

# Échecs prévus, affichés en une phrase au lieu d'une trace Python.
ERRORS = (
    fetch.FetchError,
    clean.CleanError,
    climate.AnalysisError,
    report.ReportError,
    requests.RequestException,
    OSError,
)


def show_info(args: argparse.Namespace) -> int:
    """Afficher les réglages de l'étude et les zones agricoles."""
    study, baseline = config.STUDY_YEARS, config.BASELINE_YEARS
    start, end = config.STUDY_START, config.STUDY_END
    say(f"Période étudiée : du {start:%d/%m/%Y} au {end:%d/%m/%Y}")
    for label, period in {"Campagnes": study, "Période de référence": baseline}.items():
        first, last = season(period[0]), season(period[-1])
        say(f"{label} : {first} à {last} ({len(period)} campagnes)")
    say(f"Zones agricoles : {len(config.AREAS)} (latitude, longitude)")
    for area in config.AREAS:
        latitude, longitude = number(area.latitude, 2), number(area.longitude, 2)
        print(f"  {area_name(area.name):<10} {latitude:>6} {longitude:>6}")
    return 0


def run_fetch(args: argparse.Namespace) -> int:
    """Télécharger les données brutes, ou un court extrait avec --test."""
    with requests.Session() as session:
        if args.test:
            fetch.fetch_test(session)
        else:
            fetch.fetch_all(session, force=args.force)
    return 0


def run_clean(args: argparse.Namespace) -> int:
    """Construire les tables traitées à partir des fichiers bruts."""
    clean.run_clean()
    return 0


def run_analyse(args: argparse.Namespace) -> int:
    """Calculer la dette, les indices, les tendances et les scénarios."""
    rain, et0 = debt.run_analysis()
    stats.run_statistics(rain, et0)
    return 0


def run_report(args: argparse.Namespace) -> int:
    """Construire les figures et la page web à partir des tables traitées."""
    report.run_report()
    return 0


def run_all(args: argparse.Namespace) -> int:
    """Lancer clean, analyse et report ; une erreur arrête la suite."""
    for step in (run_clean, run_analyse, run_report):
        step(args)
    return 0


class FrenchFormatter(argparse.HelpFormatter):
    """Mise en forme de l'aide avec un intitulé français."""

    def add_usage(self, usage, actions, groups, prefix=None) -> None:
        french = typeset("utilisation : ") if prefix is None else prefix
        super().add_usage(usage, actions, groups, french)

    def start_section(self, heading) -> None:
        super().start_section(f"{heading}{NBSP}")


class FrenchParser(argparse.ArgumentParser):
    """Analyseur d'arguments dont l'aide et les erreurs sont en français."""

    def __init__(self, **options) -> None:
        super().__init__(add_help=False, formatter_class=FrenchFormatter, **options)
        self._optionals.title = "options"
        self.add_argument(
            "-h", "--help", action="help", help=typeset("afficher cette aide")
        )

    def error(self, message: str) -> NoReturn:
        """Afficher l'utilisation, puis s'arrêter."""
        self.print_usage(sys.stderr)
        text = "erreur : commande ou option absente ou inconnue ; voir --help"
        self.exit(2, f"{typeset(text)}\n")


def build_parser() -> argparse.ArgumentParser:
    """Préparer les commandes ; chacune indique sa fonction dans `handler`."""
    parser = FrenchParser(
        prog="raindebt",
        description=(
            "Déficit de pluie et remboursement dans 12 zones agricoles du Maroc."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="afficher la version",
    )
    commands = parser.add_subparsers(
        dest="command", metavar="COMMANDE", required=True, title="commandes"
    )

    def add(name: str, handler: Callable, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=typeset(text))
        command.set_defaults(handler=handler)
        return command

    add("info", show_info, "afficher les réglages de l'étude et les zones")
    fetch_command = add("fetch", run_fetch, "télécharger les données quotidiennes")
    mode = fetch_command.add_mutually_exclusive_group()
    mode.add_argument(
        "--force",
        action="store_true",
        help=typeset("télécharger à nouveau et remplacer les fichiers existants"),
    )
    mode.add_argument(
        "--test",
        action="store_true",
        help=typeset(
            f"afficher {fetch.TEST_DAYS} jours pour une zone, sans rien enregistrer"
        ),
    )
    add("clean", run_clean, "contrôler les données et créer les tables de base")
    add("analyse", run_analyse, "calculer la dette, les tendances et les scénarios")
    add("report", run_report, "créer les figures et la page web dans docs")
    add("all", run_all, "lancer clean, analyse et report à la suite")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Lancer la commande choisie et donner son code de sortie."""
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except ERRORS as error:
        print(typeset(f"erreur : {error}"), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
