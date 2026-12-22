from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from translation_review.cli import main


def test_help_lists_the_program_and_exits_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])

    assert exit_info.value.code == 0
    assert "translation-review" in capsys.readouterr().out


def test_evaluate_prints_each_group_with_its_total(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["evaluate"]) == 0

    output = capsys.readouterr().out
    assert "Caught (" in output
    assert "Missed (" in output
    assert "MATERIAL_SWAP" in output
    assert "MEANING" in output
    assert "False alarms (" in output


def test_evaluate_passes_when_no_worse_than_the_baseline(tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.json"
    baseline.write_text('{"caught": 0, "false_alarms": 999}')

    assert main(["evaluate", "--baseline", str(baseline)]) == 0


def test_evaluate_fails_when_worse_than_the_baseline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = tmp_path / "baseline.json"
    baseline.write_text('{"caught": 999, "false_alarms": 999}')

    assert main(["evaluate", "--baseline", str(baseline)]) == 1
    assert "999" in capsys.readouterr().err


def test_evaluate_fails_with_a_reason_when_the_baseline_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["evaluate", "--baseline", str(tmp_path / "none.json")]) == 1
    assert "none.json" in capsys.readouterr().err


class RecordedServer:
    def __init__(self) -> None:
        self.app: FastAPI | None = None
        self.host = ""
        self.port = 0

    def __call__(self, app: FastAPI, *, host: str, port: int) -> None:
        self.app, self.host, self.port = app, host, port


def test_demo_serves_the_sample_data_on_this_computer_without_a_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    for name in ("STORE", "CLIENT_ID", "CLIENT_SECRET"):
        monkeypatch.delenv(f"SHOPIFY_{name}", raising=False)
    server = RecordedServer()

    assert main(["demo"], run_server=server) == 0

    assert (server.host, server.port) == ("127.0.0.1", 8000)
    assert server.app is not None
    page = TestClient(server.app, base_url="http://127.0.0.1").get("/").text
    assert "Nordvik Alpine Parka" in page
    assert "Offline demo" in page
    assert (tmp_path / "var" / "demo.sqlite3").exists()


def test_demo_port_can_be_chosen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    server = RecordedServer()

    main(["demo", "--port", "8123"], run_server=server)

    assert (server.host, server.port) == ("127.0.0.1", 8123)


@pytest.mark.parametrize("option", [["--write"], ["--port", "70000"], ["--port", "web"]])
def test_demo_refuses_writing_and_invalid_ports(
    option: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    server = RecordedServer()

    with pytest.raises(SystemExit) as exit_info:
        main(["demo", *option], run_server=server)

    assert exit_info.value.code == 2
    assert option[0] in capsys.readouterr().err
    assert server.app is None
