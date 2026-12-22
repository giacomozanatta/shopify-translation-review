from pathlib import Path

import pytest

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
