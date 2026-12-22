import json
import sys
from pathlib import Path

import pytest

from translation_review.ai.model import ClaudeCommand, ModelError, Reply

ANSWER = {"meaning": "preserved"}


def command(tmp_path: Path, body: str, timeout: float = 20) -> ClaudeCommand:
    """A command that runs this code in place of Claude Code."""
    program = tmp_path / "claude"
    program.write_text(f"#!{sys.executable}\nimport json, os, sys, time\n{body}\n")
    program.chmod(0o755)
    return ClaudeCommand("some-model", "Compare.", {"type": "object"}, str(program), timeout)


def printing(output: object, code: int = 0) -> str:
    return f"print({json.dumps(output)!r}); sys.exit({code})"


def test_answer_is_the_structured_output(tmp_path: Path) -> None:
    body = printing({"is_error": False, "structured_output": ANSWER})

    assert command(tmp_path, body).answer("text") == Reply(ANSWER, cost=None)


def test_reported_cost_comes_with_the_answer(tmp_path: Path) -> None:
    body = printing({"structured_output": ANSWER, "total_cost_usd": 0.0125})

    assert command(tmp_path, body).answer("text") == Reply(ANSWER, cost=0.0125)


def test_command_gets_the_text_and_nothing_else_of_the_user(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHOPIFY_CLIENT_SECRET", "fake")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    body = (
        'print(json.dumps({"structured_output": {"arguments": sys.argv[1:], '
        '"input": sys.stdin.read(), "folder": os.listdir("."), "names": list(os.environ)}}))'
    )

    seen = command(tmp_path, body).answer("Però: 2 kg").content

    arguments = seen["arguments"]
    assert seen["input"] == "Però: 2 kg"
    assert seen["folder"] == []
    assert "Però: 2 kg" not in arguments
    assert "PATH" in seen["names"]
    assert not {"SHOPIFY_CLIENT_SECRET", "ANTHROPIC_API_KEY"} & set(seen["names"])
    assert arguments[0] == "-p"
    assert arguments[arguments.index("--model") + 1] == "some-model"
    assert arguments[arguments.index("--system-prompt") + 1] == "Compare."
    assert json.loads(arguments[arguments.index("--json-schema") + 1]) == {"type": "object"}
    assert arguments[arguments.index("--tools") + 1] == ""
    assert {"--strict-mcp-config", "--safe-mode", "--no-session-persistence"} <= set(arguments)


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (printing({"is_error": True, "result": "Usage limit reached"}, 1), "Usage limit reached"),
        (printing({"is_error": True, "result": "Not signed in"}), "Not signed in"),
        (printing({"is_error": False, "result": "I cannot"}), "no answer in the expected format"),
        (printing(["unexpected"]), "no answer in the expected format"),
        ("print('not JSON')", "no answer in the expected format"),
        ("sys.exit(3)", "no answer in the expected format"),
    ],
)
def test_failure_is_an_error_with_a_reason(tmp_path: Path, body: str, reason: str) -> None:
    with pytest.raises(ModelError, match=reason):
        command(tmp_path, body).answer("text")


def test_slow_answer_is_given_up(tmp_path: Path) -> None:
    with pytest.raises(ModelError, match="no answer within"):
        command(tmp_path, "time.sleep(30)", timeout=0.5).answer("text")


def test_missing_command_is_named(tmp_path: Path) -> None:
    model = ClaudeCommand("some-model", "", {}, str(tmp_path / "none"))

    with pytest.raises(ModelError, match="Claude Code is not installed"):
        model.answer("text")


def test_command_that_cannot_be_run_is_an_error(tmp_path: Path) -> None:
    program = tmp_path / "claude"
    program.write_text("not a program")

    with pytest.raises(ModelError, match="cannot be started"):
        ClaudeCommand("some-model", "", {}, str(program)).answer("text")
