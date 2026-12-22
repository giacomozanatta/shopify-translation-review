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
    read_protected_names,
    read_store_settings,
    require_write_access,
)
from translation_review.decisions import Decisions, StoreDecisions
from translation_review.evaluation import BaselineError, evaluate, read_baseline, report
from translation_review.log import Log
from translation_review.sample_data import load_catalogue
from translation_review.shopify.client import ShopifyClient, UnapprovedScopes
from translation_review.shopify.languages import LanguageProblem, require_languages
from translation_review.shopify.sample_loader import load_sample, reset_sample
from translation_review.shopify.store import ShopifyStore
from translation_review.shopify.verify import verify_store
from translation_review.stores import SampleStore, StoreError
from translation_review.web.app import create_app

# The page has no login, so no other computer may reach it.
_HOST = "127.0.0.1"
_DEMO_LOG = Path("var/demo.sqlite3")
_PROTECTED_NAMES = Path("protected-names.txt")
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
    serve_parser = commands.add_parser("serve", help="review the translations of a store")
    serve_parser.add_argument(
        "--write",
        action="store_true",
        help="write each decision to the store; without it, only show what would be written",
    )
    serve_parser.add_argument(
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
    sample_parser = commands.add_parser("sample", help="put the sample products in a store")
    sample_parser.add_argument(
        "action", choices=("load", "reset"), help="create or update the products, or delete them"
    )
    sample_parser.add_argument(
        "--write",
        action="store_true",
        help="change the store; without it, only show what would change",
    )
    arguments = parser.parse_args(argv)
    if arguments.command == "demo":
        return _demo(arguments.port, run_server)
    if arguments.command == "evaluate":
        return _evaluate(arguments.baseline)
    if arguments.command in ("serve", "sample", "verify-store"):
        try:
            return _run_store_command(arguments, run_server, transport)
        except (InvalidSettings, WriteRefused, StoreError) as error:
            print(error, file=sys.stderr)
            return _exit_code(error)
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


def _run_store_command(
    arguments: argparse.Namespace, run_server: ServerRunner, transport: httpx.BaseTransport | None
) -> int:
    settings = read_store_settings(os.environ)
    if arguments.write or arguments.command == "verify-store":
        require_write_access(arguments.write, os.environ)
    client = ShopifyClient(settings, allow_writes=arguments.write, transport=transport)
    if arguments.command == "serve":
        return _serve(client, settings.store, arguments, run_server)
    if arguments.command == "verify-store":
        return 0 if verify_store(client, print) else 1
    act = load_sample if arguments.action == "load" else reset_sample
    act(client, arguments.write, print)
    if not arguments.write:
        print("Nothing was changed. Add --write to change the store.")
    return 0


def _serve(
    client: ShopifyClient, address: str, arguments: argparse.Namespace, run_server: ServerRunner
) -> int:
    protected_names = _protected_names()
    require_languages(client, every=False)
    store = ShopifyStore(client, protected_names)
    print(f"Reading {address}")
    store.catalogue()
    log = Log(Path("var") / f"{address}.sqlite3")
    if arguments.write:
        decisions: Decisions = StoreDecisions(store, log)
        mode = f"Writing to {address}. Each decision changes the store."
    else:
        decisions = Decisions(store, log)
        mode = (
            f"Dry run on {address}. Decisions are saved on this computer and nothing is "
            "written to the store."
        )
    print(mode)
    print(f"Open http://{_HOST}:{arguments.port} in a browser. Press Ctrl+C to stop.")
    run_server(create_app(decisions, mode, sync=store.sync), host=_HOST, port=arguments.port)
    return 0


def _protected_names() -> tuple[str, ...]:
    try:
        return read_protected_names(_PROTECTED_NAMES)
    except FileNotFoundError:
        print(f"{_PROTECTED_NAMES} was not found: brand and product names are not checked")
        return ()


def _exit_code(error: Exception) -> int:
    match error:
        case InvalidSettings() | WriteRefused():
            return 2
        case LanguageProblem():
            return 3
        case UnapprovedScopes():
            return 4
        case _:
            return 1
