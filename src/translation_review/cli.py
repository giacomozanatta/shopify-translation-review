import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from translation_review.evaluation import BaselineError, evaluate, read_baseline, report
from translation_review.sample_data import load_catalogue


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="translation-review",
        description="Review AI-made product translations on this computer, riskiest first.",
    )
    commands = parser.add_subparsers(dest="command")
    evaluate_parser = commands.add_parser(
        "evaluate", help="measure the checks on sample translations with planted errors"
    )
    evaluate_parser.add_argument(
        "--baseline",
        type=Path,
        metavar="PATH",
        help="fail when fewer errors are caught, or more false alarms raised, than in this file",
    )
    arguments = parser.parse_args(argv)
    if arguments.command == "evaluate":
        return _evaluate(arguments.baseline)
    parser.print_help()
    return 0


def _evaluate(baseline_path: Path | None) -> int:
    result = evaluate(load_catalogue())
    print(report(result))
    if baseline_path is None:
        return 0
    try:
        baseline = read_baseline(baseline_path)
    except BaselineError as error:
        print(error, file=sys.stderr)
        return 1
    if result.is_worse_than(baseline):
        print(
            f"Worse than the baseline of {baseline.caught} caught "
            f"and {baseline.false_alarms} false alarms",
            file=sys.stderr,
        )
        return 1
    return 0
