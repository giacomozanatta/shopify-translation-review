#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if ! command -v gitleaks >/dev/null; then
    echo "gitleaks is not installed: see https://github.com/gitleaks/gitleaks" >&2
    exit 1
fi

source scripts/gitleaks.env
installed=$(gitleaks version)
if [[ "$installed" != "$GITLEAKS_VERSION" ]]; then
    echo "gitleaks $GITLEAKS_VERSION is required, found $installed" >&2
    exit 1
fi

requirements=$(mktemp)
trap 'rm -f "$requirements"' EXIT

uv sync --locked

uv run ruff check
uv run ruff format --check
uv run mypy --strict src tests

uv run pytest --cov

uv run translation-review evaluate --baseline evaluation/baseline.json

uv export --quiet --locked --format requirements.txt --no-emit-project --output-file "$requirements"
uvx pip-audit@2.10.1 -r "$requirements" --require-hashes --disable-pip

gitleaks git --redact
