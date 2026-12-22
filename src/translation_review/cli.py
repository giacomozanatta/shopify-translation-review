import argparse
import json
import os
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import httpx
import uvicorn
from fastapi import FastAPI

from translation_review.ai.check import AiResult, TextPair, check_many
from translation_review.ai.corrections import correct_samples, correction_report
from translation_review.ai.drafts import Drafter, Drafts
from translation_review.ai.findings import findings
from translation_review.ai.instructions import (
    ANSWER_FORMAT,
    DRAFT_FORMAT,
    FIX_INSTRUCTIONS,
    INSTRUCTIONS,
    MODEL,
    VERSION,
)
from translation_review.ai.model import ClaudeCommand, LanguageModel
from translation_review.ai.results import Results
from translation_review.ai.run import Checker
from translation_review.ai.scoring import details, load_cases, sample_cases, score, table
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
from translation_review.review import queue, texts_of
from translation_review.sample_data import as_record, load_ai_results, load_catalogue, load_drafts
from translation_review.shopify.client import ShopifyClient, UnapprovedScopes
from translation_review.shopify.languages import LanguageProblem, require_languages
from translation_review.shopify.sample_loader import load_sample, reset_sample
from translation_review.shopify.store import ShopifyStore
from translation_review.shopify.verify import verify_store
from translation_review.stores import SampleStore, StoreError
from translation_review.web.app import Mode, create_app

# The page has no login, so no other computer may reach it.
_HOST = "127.0.0.1"
_DEMO_LOG = Path("var/demo.sqlite3")
_PROTECTED_NAMES = Path("protected-names.txt")


class ServerRunner(Protocol):
    def __call__(self, app: FastAPI, *, host: str, port: int) -> None: ...


def main(
    argv: Sequence[str] | None = None,
    run_server: ServerRunner = uvicorn.run,
    transport: httpx.BaseTransport | None = None,
    model: LanguageModel | None = None,
    writer: LanguageModel | None = None,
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
    serve_parser.add_argument(
        "--ai",
        action="store_true",
        help="show the AI check and offer to run it, which sends texts to Anthropic",
    )
    commands.add_parser(
        "ai-check",
        help="look for errors of meaning in the store's translations with Claude Code; "
        "sends their texts to Anthropic",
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
    evaluate_parser.add_argument(
        "--ai",
        action="store_true",
        help="also measure the check of ai-check; sends the invented texts to Anthropic",
    )
    evaluate_parser.add_argument(
        "--record",
        type=Path,
        metavar="PATH",
        help="with --ai or --fix, save the results on the sample data for the demo",
    )
    evaluate_parser.add_argument(
        "--fix",
        action="store_true",
        help="only measure the corrections that Claude drafts for the planted errors; "
        "sends the invented texts to Anthropic",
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
    if arguments.command == "evaluate" and arguments.record and arguments.ai == arguments.fix:
        parser.error("--record needs either --ai or --fix")
    model = model or ClaudeCommand(MODEL, INSTRUCTIONS, ANSWER_FORMAT)
    writer = writer or ClaudeCommand(MODEL, FIX_INSTRUCTIONS, DRAFT_FORMAT)
    if arguments.command == "demo":
        return _demo(arguments.port, run_server)
    if arguments.command == "evaluate" and arguments.fix:
        return _evaluate_corrections(writer, model, arguments.record)
    if arguments.command == "evaluate":
        return _evaluate(arguments.baseline, model if arguments.ai else None, arguments.record)
    if arguments.command in ("serve", "ai-check", "sample", "verify-store"):
        try:
            return _run_store_command(arguments, run_server, transport, model, writer)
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
    drafts = Drafts(_DEMO_LOG)
    drafts.add_new(load_drafts())
    app = create_app(
        decisions, Mode.DEMO, "Sample store", ai_results=load_ai_results(), drafts=drafts
    )
    run_server(app, host=_HOST, port=port)
    return 0


def _evaluate(
    baseline_path: Path | None, model: LanguageModel | None, record_path: Path | None
) -> int:
    result = evaluate(load_catalogue())
    print(report(result))
    if model is not None:
        _evaluate_model(model, record_path)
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


def _evaluate_model(model: LanguageModel, record_path: Path | None) -> None:
    cases = {case.texts: case for case in sample_cases(load_catalogue()) + load_cases()}
    started = time.monotonic()
    results = {}
    for texts, result in check_many(cases, model):
        results[texts] = result
        print(f"{len(results)} of {len(cases)}", file=sys.stderr)
    checked = [(case, results[texts]) for texts, case in cases.items() if texts in results]
    groups = {
        "Sample data": [pair for pair in checked if pair[0].is_sample],
        "Invented cases": [
            pair for pair in checked if not pair[0].is_sample and not pair[0].kept_apart
        ],
        "Kept apart": [pair for pair in checked if pair[0].kept_apart],
    }
    if record_path is not None:
        _record(record_path, [as_record(result) for _, result in groups["Sample data"]])
    for title, group in groups.items():
        print(f"\n{title} ({len(group)} translations)\n{table(score(group))}")
        for line in details(group):
            print(f"  {line}")
    print(
        f"\n{len(checked)} of {len(cases)} checked in {time.monotonic() - started:.0f} seconds "
        f"with {model.name}, instructions {VERSION}"
    )


def _evaluate_corrections(
    writer: LanguageModel, reader: LanguageModel, record_path: Path | None
) -> int:
    corrections = correct_samples(load_catalogue(), load_ai_results().latest(), writer, reader)
    print(correction_report(corrections))
    if record_path is not None:
        content = {
            "drafts": [as_record(correction.draft) for correction in corrections],
            "results": [as_record(c.result) for c in corrections if c.result is not None],
        }
        _record(record_path, content)
    return 0


def _record(path: Path, content: object) -> None:
    path.write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _run_store_command(
    arguments: argparse.Namespace,
    run_server: ServerRunner,
    transport: httpx.BaseTransport | None,
    model: LanguageModel,
    writer: LanguageModel,
) -> int:
    settings = read_store_settings(os.environ)
    if arguments.command == "ai-check":
        client = ShopifyClient(settings, allow_writes=False, transport=transport)
        return _ai_check(client, settings.store, model)
    if arguments.write or arguments.command == "verify-store":
        require_write_access(arguments.write, os.environ)
    client = ShopifyClient(settings, allow_writes=arguments.write, transport=transport)
    if arguments.command == "serve":
        return _serve(client, settings.store, arguments, run_server, model, writer)
    if arguments.command == "verify-store":
        return 0 if verify_store(client, print) else 1
    act = load_sample if arguments.action == "load" else reset_sample
    act(client, arguments.write, print)
    if not arguments.write:
        print("Nothing was changed. Add --write to change the store.")
    return 0


def _ai_check(client: ShopifyClient, address: str, model: LanguageModel) -> int:
    require_languages(client, every=False)
    store = ShopifyStore(client, _protected_names())
    path = _store_file(address)
    # As the live page lists them: decisions of a dry run hide nothing.
    items = queue(StoreDecisions(store, Log(path)).catalogue())
    results = Results(path)
    saved = results.latest()
    pending = {}
    for item in items:
        texts = texts_of(item.translation)
        result = saved.get(texts.digest)
        if result is None or not result.is_current(model.name):
            pending[texts] = item.translation
    print(
        f"{len(pending)} translations to check, {len(items) - len(pending)} already checked. "
        "Their texts are sent to Anthropic."
    )
    done = failed = 0
    try:
        for texts, result in check_many(pending, model):
            results.add(result)
            done += 1
            failed += result.error is not None
            text = pending[texts].text
            outcome = result.error or _count_findings(result, texts)
            print(
                f"{done} of {len(pending)}: {text.product_title}, {text.field.name.lower()}, "
                f"{texts.translation_language}: {outcome}"
            )
    except KeyboardInterrupt:
        print("Stopped. The finished results are kept.")
    left = len(pending) - done
    print(f"{done - failed} checked, {failed} failed, {left} left")
    return 1 if failed or left else 0


def _count_findings(result: AiResult, texts: TextPair) -> str:
    count = len(findings(result.answer or {}, texts.original, texts.translation))
    return f"{count} found" if count else "nothing found"


def _store_file(address: str) -> Path:
    return Path("var") / f"{address}.sqlite3"


def _serve(
    client: ShopifyClient,
    address: str,
    arguments: argparse.Namespace,
    run_server: ServerRunner,
    model: LanguageModel,
    writer: LanguageModel,
) -> int:
    protected_names = _protected_names()
    require_languages(client, every=False)
    store = ShopifyStore(client, protected_names)
    print(f"Reading {address}")
    store.catalogue()
    log = Log(_store_file(address))
    if arguments.write:
        decisions: Decisions = StoreDecisions(store, log)
        mode = Mode.LIVE
        print(f"Writing to {address}. Each decision changes the store.")
    else:
        decisions = Decisions(store, log)
        mode = Mode.TEST
        print(
            f"Test mode on {address}. Decisions are saved on this computer and nothing is "
            "written to the store."
        )
    print(f"Open http://{_HOST}:{arguments.port} in a browser. Press Ctrl+C to stop.")
    if arguments.ai:
        results, drafts = Results(_store_file(address)), Drafts(_store_file(address))
        checker = Checker(model, results)
        app = create_app(
            decisions,
            mode,
            address,
            store.sync,
            ai_results=results,
            checker=checker,
            drafts=drafts,
            drafter=Drafter(writer, drafts, checker),
        )
    else:
        app = create_app(decisions, mode, address, store.sync)
    run_server(app, host=_HOST, port=arguments.port)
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
