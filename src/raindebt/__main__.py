"""Command line entry point: python -m raindebt."""

import argparse
import sys
from collections.abc import Sequence

import requests

from raindebt import __version__, clean, climate, config, debt, fetch, report, stats

# Expected failures, shown as one line instead of a traceback.
ERRORS = (
    fetch.FetchError,
    clean.CleanError,
    climate.AnalysisError,
    report.ReportError,
    requests.RequestException,
    OSError,
)


def show_info(args: argparse.Namespace) -> int:
    """Print the study settings and the farming areas."""
    study, baseline = config.STUDY_YEARS, config.BASELINE_YEARS
    print(f"Study period: {config.STUDY_START} to {config.STUDY_END}")
    print(f"Hydrological years: {study[0]} to {study[-1]} ({len(study)})")
    print(f"Baseline: {baseline[0]} to {baseline[-1]} ({len(baseline)})")
    print(f"Areas: {len(config.AREAS)}")
    for area in config.AREAS:
        print(f"  {area.name:<10} {area.latitude:6.2f} {area.longitude:6.2f}")
    return 0


def run_fetch(args: argparse.Namespace) -> int:
    """Download the raw data, or a small sample with --test."""
    with requests.Session() as session:
        if args.test:
            fetch.fetch_test(session)
        else:
            fetch.fetch_all(session, force=args.force)
    return 0


def run_clean(args: argparse.Namespace) -> int:
    """Build the processed tables from the raw files."""
    clean.run_clean()
    return 0


def run_analyse(args: argparse.Namespace) -> int:
    """Compute debt, indices, trends and scenarios from the processed tables."""
    rain, et0 = debt.run_analysis()
    stats.run_statistics(rain, et0)
    return 0


def run_report(args: argparse.Namespace) -> int:
    """Build the figures and the web page from the processed tables."""
    report.run_report()
    return 0


def run_all(args: argparse.Namespace) -> int:
    """Run clean, analyse and report; an error stops the sequence."""
    for step in (run_clean, run_analyse, run_report):
        step(args)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the parser; each subcommand sets `handler` to its function."""
    parser = argparse.ArgumentParser(
        prog="raindebt",
        description="Rainfall deficit and recovery in 12 Moroccan farming areas.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    info = commands.add_parser("info", help="show the study settings and areas")
    info.set_defaults(handler=show_info)

    fetch_command = commands.add_parser("fetch", help="download the raw daily data")
    mode = fetch_command.add_mutually_exclusive_group()
    mode.add_argument(
        "--force", action="store_true", help="download again, replacing existing files"
    )
    mode.add_argument(
        "--test",
        action="store_true",
        help=f"print {fetch.TEST_DAYS} days for one area and save nothing",
    )
    fetch_command.set_defaults(handler=run_fetch)

    clean_command = commands.add_parser(
        "clean", help="check the raw data and build the daily and monthly tables"
    )
    clean_command.set_defaults(handler=run_clean)

    analyse_command = commands.add_parser(
        "analyse", help="compute the rain debt, trends and repayment scenarios"
    )
    analyse_command.set_defaults(handler=run_analyse)

    report_command = commands.add_parser(
        "report", help="draw the figures and build the web page in docs"
    )
    report_command.set_defaults(handler=run_report)

    all_command = commands.add_parser(
        "all", help="run clean, analyse and report on the downloaded data"
    )
    all_command.set_defaults(handler=run_all)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the selected subcommand and return its exit code."""
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except ERRORS as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
