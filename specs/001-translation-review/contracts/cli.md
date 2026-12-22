# Contract: Command Line

One entry point, `translation-review`, built with `argparse`. Every command exits 0 on success and
non-zero with a one-line reason on stderr otherwise. No command writes to a store without
`--write`, and `--write` is refused unless `SHOPIFY_STORE` equals `TRANSLATION_REVIEW_ALLOWED_STORE`
(FR-025, FR-026).

## Environment

Read from the process environment only; `uv run --env-file .env …` loads a local `.env`.
`.env.example` documents them with fake values.

| Variable | Needed by | Example |
|----------|-----------|---------|
| `SHOPIFY_STORE` | store commands | `example-store.myshopify.com` |
| `SHOPIFY_CLIENT_ID` | store commands | `fake-client-id` |
| `SHOPIFY_CLIENT_SECRET` | store commands | `fake-client-secret` |
| `TRANSLATION_REVIEW_ALLOWED_STORE` | any `--write` | `example-store.myshopify.com` |

Missing variables for the command being run: exit 2 naming the variable. Every store command
stops with exit 4 and an explanation if the store grants scopes beyond the three approved ones
(research.md, R3). The client ID and secret
are exchanged for a 24-hour access token with the client credentials grant (research.md, R2);
the token is kept in memory only and requested again when it expires.

## Commands

### `translation-review demo [--port N]`

Serves the review page on `127.0.0.1` (default port 8000) using `sample_data/products.json`.
Decisions go to `var/demo.sqlite3`. Never contacts a store; `--write` is not accepted.

### `translation-review serve [--port N] [--write]`

Serves the review page on `127.0.0.1` reading from the configured store. Without `--write`,
decisions are logged locally (`var/<store address>.sqlite3`) and nothing is written. With
`--write`, each decision is logged as `STARTED`, written to the store, then logged as `WRITTEN`
or `FAILED` (data-model.md). The page always shows which mode is active and any unconfirmed
write. `--write` is not accepted until writing decisions is built. The store is read at the start and
then at most every five minutes, or when the reviewer presses the sync button; a product is read again before each decision on it. Exits 3 if the
main language is not English or neither Italian nor Dutch is enabled.

The protected names are read at the start from `protected-names.txt` in the current folder, UTF-8,
one per line; empty lines and lines starting with `#` are ignored. If the file is missing, `serve`
prints once that names are not checked and continues. If it is not UTF-8, it exits 2.

Local decisions count only while the original and the translation are what the reviewer saw, and
never hide items with `--write` (data-model.md, Effective state in dry run).

### `translation-review evaluate [--baseline PATH]`

Runs the checks on the sample data and prints every labelled error as caught or missed, every
false alarm, and the totals. With `--baseline`, exits 1 if caught is lower or false alarms higher
than the baseline file.

### `translation-review sample load [--write]`

Loads the sample file into the configured store as draft products (research.md, R6). Without
`--write`, prints the products and translations it would create or update. Exits 3 with
instructions if Italian or Dutch is not enabled in the store. After loading, reads every
description back and lists any the store changed.

### `translation-review sample reset [--write]`

Deletes products tagged `translation-review-demo`, and nothing else. Without `--write`, lists
them.

### `translation-review verify-store --write`

First reads the `TranslationSource` enum by introspection and compares it with
`STORE_SOURCE_VALUES`; on a mismatch it prints both lists and exits 1 without writing anything.
Then runs the three read-back checks of research.md, R1 on a throwaway product tagged
`translation-review-demo`, prints pass or fail for each, deletes the product, and exits 1 if any
check failed. Requires `--write` because it creates and deletes a product.

## Local quality gate

`scripts/check.sh` runs, in order and stopping at the first failure: `ruff check`,
`ruff format --check`, `mypy --strict`, `pytest` with coverage, `translation-review evaluate
--baseline evaluation/baseline.json`, pip-audit on the exported hashed requirements
(research.md, R12), `gitleaks git`. It exits non-zero with a message if
gitleaks is not installed or is not the version in `scripts/gitleaks.env`. CI runs the same steps.
