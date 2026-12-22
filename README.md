# Translation Review

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

AI translates a product catalogue in minutes, but a wrong unit or size in a description leads
to returns, and nobody has time to read every translation. Translation Review will run
explainable checks on AI-made Shopify product translations (English to Italian and Dutch) and
show them to a person riskiest first, to approve, edit or reject.

**Status**: project setup only. The command line prints its help; the checks and the review page
are not built yet.

## Demo

A demo video will be linked here.

## Known limits

These limits are part of the design:

- Quantities are compared, not what they refer to. "Cotton shell, wool lining" translated as
  "wool shell, cotton lining" is not noticed.
- Meaning is not judged. "No warnings found" does not mean the translation is right.
- Repeated equal values are not counted: "2 pockets, 2 zips" against "2 pockets" gives no
  warning.

## Development

Needs [uv](https://docs.astral.sh/uv/) and [gitleaks](https://github.com/gitleaks/gitleaks), in
the version set in `scripts/gitleaks.env`. On Linux x64, `scripts/install-gitleaks.sh DIRECTORY`
downloads it and verifies its checksum.

```sh
uv run translation-review --help
scripts/check.sh
```

`scripts/check.sh` runs linting, type checks, tests, a dependency audit and a secret scan of the
full git history.

## How it was built

Spec first, with [Spec Kit](https://github.com/github/spec-kit) and Claude Code: the
specification, plan and task list in [specs/](specs/001-translation-review/) were written and
reviewed before the code. Each step is one small pull request, with tests written first, reviewed
by a person before it is merged.

## Licence

[MIT](LICENSE)
