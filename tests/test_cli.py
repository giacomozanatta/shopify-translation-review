import pytest

from translation_review.cli import main


def test_help_lists_the_program_and_exits_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])

    assert exit_info.value.code == 0
    assert "translation-review" in capsys.readouterr().out
