import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import httpx
import uvicorn
from fastapi import FastAPI

from translation_review.config import (
    InvalidSettings,
    WriteRefused,
    read_store_settings,
    require_write_access,
)
from translation_review.decisions import Decisions
from translation_review.evaluation import BaselineError, evaluate, read_baseline, report
from translation_review.log import Log
from translation_review.sample_data import load_catalogue
from translation_review.shopify.client import ShopifyClient, StoreError, UnapprovedScopes
from translation_review.shopify.verify import verify_store
from translation_review.stores import SampleStore
from translation_review.web.app import create_app

# The page has no login, so no other computer may reach it.
_HOST = "127.0.0.1"
_DEMO_LOG = Path("var/demo.sqlite3")
_DEMO_MODE = (
    "Offline demo with sample data. Decisions are saved on this computer and nothing is written "
    "to a store."
)


class ServerRunner(Protocol):
    def __call__(self, app: FastAPI, *, host: str, port: int) -> None: ...


def main(
    argv: Sequence[str] | None = None,
    run_server: ServerRunner = uvicorn.run,
    transport: httpx.BaseTransport | None = None,
) -> int:
    parser = argparse.ArgumentParser(
        prog="translation-review",
        description="Review AI-made product translations on this computer, riskiest first.",
    )
    commands = parser.add_subparsers(dest="command")
    demo_parser = commands.add_parser("demo", help="review sample translations, without a store")
    demo_parser.add_argument(
        "--port", type=_port, default=8000, help="port of the review page (default: 8000)"
    )
    evaluate_parser = commands.add_parser(
        "evaluate", help="measure the checks on sample translations with planted errors"
    )
    evaluate_parser.add_argument(
        "--baseline",
        type=Path,
        metavar="PATH",
        help="fail when fewer errors are caught, or more false alarms raised, than in this file",
    )
    verify_parser = commands.add_parser(
        "verify-store", help="check on a temporary product that the store works as expected"
    )
    verify_parser.add_argument(
        "--write", action="store_true", help="allow creating and deleting the temporary product"
    )
    arguments = parser.parse_args(argv)
    if arguments.command == "demo":
        return _demo(arguments.port, run_server)
    if arguments.command == "evaluate":
        return _evaluate(arguments.baseline)
    if arguments.command == "verify-store":
        return _verify_store(arguments.write, transport)
    parser.print_help()
    return 0


def _port(text: str) -> int:
    port = int(text)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("must be between 1 and 65535")
    return port


def _demo(port: int, run_server: ServerRunner) -> int:
    decisions = Decisions(SampleStore(load_catalogue()), Log(_DEMO_LOG))
    print(f"Open http://{_HOST}:{port} in a browser. Press Ctrl+C to stop.")
    run_server(create_app(decisions, _DEMO_MODE), host=_HOST, port=port)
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


def _verify_store(write: bool, transport: httpx.BaseTransport | None) -> int:
    try:
        settings = read_store_settings(os.environ)
        require_write_access(write, os.environ)
        client = ShopifyClient(settings, allow_writes=True, transport=transport)
        return 0 if verify_store(client, print) else 1
    except (InvalidSettings, WriteRefused) as error:
        print(error, file=sys.stderr)
        return 2
    except UnapprovedScopes as error:
        print(error, file=sys.stderr)
        return 4
    except StoreError as error:
        print(error, file=sys.stderr)
        return 1
