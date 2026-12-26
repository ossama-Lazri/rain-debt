"""Command line entry point: python -m raindebt."""

import argparse
from collections.abc import Sequence

from raindebt import __version__, config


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

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the selected subcommand and return its exit code."""
    args = build_parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
