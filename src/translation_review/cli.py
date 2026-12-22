import argparse
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="translation-review",
        description="Review AI-made product translations on this computer, riskiest first.",
    )
    parser.parse_args(argv)
    parser.print_help()
    return 0
