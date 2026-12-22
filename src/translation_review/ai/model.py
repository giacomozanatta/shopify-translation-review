import json
import os
import subprocess
import tempfile
from collections.abc import Mapping
from typing import Any, Protocol

_TIME_LIMIT_SECONDS = 60


class ModelError(Exception):
    """Why there is no usable answer, in words for the reviewer."""


class LanguageModel(Protocol):
    @property
    def name(self) -> str: ...

    def answer(self, text: str) -> dict[str, Any]: ...


class ClaudeCommand:
    """Asks Claude Code on this computer, with the user's sign-in and none of their settings."""

    def __init__(
        self,
        name: str,
        instructions: str,
        answer_format: Mapping[str, Any],
        program: str = "claude",
        time_limit: float = _TIME_LIMIT_SECONDS,
    ) -> None:
        self.name = name
        self._time_limit = time_limit
        self._command = [
            *(program, "-p", "--model", name, "--system-prompt", instructions),
            *("--output-format", "json", "--json-schema", json.dumps(answer_format)),
            *("--tools", "", "--strict-mcp-config", "--safe-mode", "--no-session-persistence"),
        ]

    def answer(self, text: str) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as empty_folder:
            try:
                process = subprocess.run(  # noqa: S603
                    self._command,
                    input=text,
                    capture_output=True,
                    encoding="utf-8",
                    cwd=empty_folder,
                    env=_environment(),
                    timeout=self._time_limit,
                )
            except FileNotFoundError:
                raise ModelError("Claude Code is not installed") from None
            except OSError as error:
                raise ModelError(f"Claude Code cannot be started: {error.strerror}") from error
            except subprocess.TimeoutExpired:
                raise ModelError(f"no answer within {self._time_limit:g} seconds") from None
        return _structured_output(process.stdout)


def _environment() -> dict[str, str]:
    """Without the store's credentials, and without a key that would replace the sign-in."""
    return {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("SHOPIFY_") and name != "ANTHROPIC_API_KEY"
    }


def _structured_output(printed: str) -> dict[str, Any]:
    try:
        output = json.loads(printed)
    except ValueError:
        output = None
    match output:
        case {"is_error": True, "result": str(reason)}:
            raise ModelError(reason)
        case {"structured_output": dict(answer)}:
            return answer
        case _:
            raise ModelError("no answer in the expected format")
