# Translation Review

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

Translation Review ranks AI-made translations in a Shopify store by risk, from English to Italian
and Dutch, so the likely mistakes are reviewed first. It combines fixed rules with an optional AI
check by Claude, and a person approves every change.

## Demo

The Dutch text of a jacket says that it can go in the dryer, and the original says the opposite. The
AI check finds the error, Claude drafts a correction, and the store shows it once the draft is
approved. The waits are shortened.

![A wrong Dutch care instruction is found, corrected, approved and shown in the store](docs/demo-dutch.gif)

The same demo is available as a video [in Dutch](docs/demo-dutch.mp4) and, with swapped materials
in a translation, [in Italian](docs/demo-italian.mp4).

## Results

The rules catch 15 of the 17 errors in the sample data and raise 2 false alarms, and the AI check
catches the 2 missed ones. We invented the texts and planted the errors ourselves, and they are few,
so a real catalogue will give other results. The AI check was measured in two runs on 22 December
2026 with `claude-sonnet-5-6`.

| Translations | Errors | Caught by the rules | Caught with the AI check | False alarms added |
|--------------|--------|---------------------|--------------------------|--------------------|
| Sample data, 39 | 17 | 15 | 17 | 0 |
| Invented, 10 | 4 | 0 | 4 | 0 |
| Invented and kept apart, 12 | 6 | 0 | 6 | 1 or 2 |

[Evaluation](docs/evaluation.md) lists the kinds of error, how they are measured, and the results of
the corrections by Claude.

## Quick start

One command starts the demo from a clone of this repository. It needs
[uv](https://docs.astral.sh/uv/) and no store, and works offline once uv has installed the
dependencies.

```sh
uv run translation-review demo
```

The review page is then at <http://127.0.0.1:8000>, with the AI-made sample translations in order of
risk. Each one can be approved, edited or rejected, and the page "History" can undo a decision.
Items without warnings are closed lines that open to their text. The page "Missing" lists the texts
that have no translation yet. The results of the AI check and the drafts by Claude were recorded once,
on the date shown with them, and the demo never calls the model.
Decisions are kept in `var/demo.sqlite3` in the current folder. Deleting that file while the demo is
stopped resets it.

[Connecting a store](docs/store.md) explains how to use the page with a Shopify store. The store is
changed only with the option `--write`.

## How it works

### Rules

The rules compare the original and the translation, and give a reason for each warning, such as
`"2.2 lb" in the original became "2,2 kg"`. They cover quantities, sizes, names, placeholders, markup
and structure, and find empty, identical or outdated translations. [Checks](docs/checks.md#rules)
describes each one.

### AI check

The [AI check](docs/checks.md#ai-check) looks for errors of meaning, such as swapped materials. It is
off by default, needs Claude Code, and sends the product texts to Anthropic. Claude lists the facts of
both texts with quotes, and the tool compares them. It only adds warnings.

### Corrections by Claude

"Fix with Claude" [drafts a correction](docs/checks.md#corrections-by-claude) of a translation with
warnings. The rules and the AI check then check the draft, and the page marks its changes. Nothing is
saved in the store until a person approves it.

## Status and limits

This is a prototype. It runs locally, has no login, and has been tested only with sample data
on a development store. It requires Shopify Admin API 2027-01 or later.

- A translation without warnings can still be wrong, because the rules do not understand the text and
  the AI check can miss errors too.
- What a quantity refers to is checked only by the AI check: "80% wool, 20% cotton" translated as "20%
  wool, 80% cotton" gives no other warning.
- Some correct translations get a warning: numbers written as words are not read, so "2 pockets"
  translated as "due tasche" gives a false alarm.

The other limits are in [Known limits](docs/checks.md#known-limits). [Security](docs/security.md)
describes how the page, the store and its credentials are protected.

## Related tools

[Crowdin](https://crowdin.com/) is a full localisation platform with its own
[checks for numbers and tags, AI checks](https://support.crowdin.com/project-settings/qa-checks/) and a
[Shopify integration](https://apps.shopify.com/crowdin). This project is a small prototype built to
learn: it works directly on the texts in a Shopify store, and measures errors caught and false alarms
on a public test set.

## Development

The project is written spec-first with an AI coding agent: the
[specification](specs/001-translation-review/spec.md) and the
[plan](specs/001-translation-review/plan.md) come before the code, and a person reviews each pull
request.

`scripts/check.sh` runs the same steps as CI: linting, type checks, tests, the evaluation, a
dependency audit and a secret scan of the full git history. It needs
[gitleaks](https://github.com/gitleaks/gitleaks) in the version set in `scripts/gitleaks.env`. On
Linux x64, `scripts/install-gitleaks.sh DIRECTORY` downloads it and verifies its checksum.

## License

[MIT](LICENSE)
