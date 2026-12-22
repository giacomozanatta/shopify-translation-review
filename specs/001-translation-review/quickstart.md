# Quickstart and Validation: Translation Review

How to prove the feature works end to end. Details of commands are in
[contracts/cli.md](contracts/cli.md); page behaviour in [contracts/http.md](contracts/http.md).

## Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- For the quality gate: [gitleaks](https://github.com/gitleaks/gitleaks), in the version set in
  `scripts/gitleaks.env`
- For store scenarios only: a development store created from the Shopify Dev Dashboard, an app
  installed on it with `write_products`, `write_translations`, `read_locales`, and Italian and
  Dutch enabled

## 1. Offline demo (no store, no key, no network)

```sh
git clone <repository-url> && cd shopify-translation-review
uv run translation-review demo
```

Open `http://127.0.0.1:8000`. Expected:

- The queue lists AI-made sample translations, riskiest first; the swapped "2.2 lb" → "2.2 kg"
  item is near the top with its reason highlighted.
- The correct "2.2 lb" → "1 kg" and the reordered translation show "No warnings found".
- The word "correct" appears nowhere; the limits statement is visible.
- Approve, edit and reject (after the reject warning) are each named in one line with an undo; undo
  restores the previous text and source; stopping and restarting keeps all of it.
- "Missing" lists the Dutch description of the Nordvik Duo Jacket, and any translation just rejected.
- History lists each decision on one line.

## 2. Local security

With the demo running:

```sh
curl -s -o /dev/null -w '%{http_code}\n' -H 'Host: attacker.example' http://127.0.0.1:8000/
# 400
curl -s -o /dev/null -w '%{http_code}\n' -X POST -d 'action=approve' http://127.0.0.1:8000/decisions
# 403
curl -sI http://127.0.0.1:8000/ | grep -i content-security-policy
# content-security-policy: default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'
```

The sample translations with an added link and an added `<script>` open as escaped source text with
a high-severity markup warning. With "Show HTML" off, the link is plain text and the script is absent.

The server is not reachable from another machine on the network.

## 3. Quality gate and evaluation

```sh
scripts/check.sh
uv run translation-review evaluate
```

Expected: all steps pass; the evaluation lists every labelled error as caught or missed, with
the material swap and the wrong meaning as missed and no false alarms on correct conversions or
reordering.

## 4. Development store (dry run, then write)

```sh
cp .env.example .env          # fill in the real values locally; never commit .env
uv run --env-file .env translation-review verify-store --write
uv run --env-file .env translation-review sample load            # shows what it would do
uv run --env-file .env translation-review sample load --write
uv run --env-file .env translation-review serve                  # dry run
uv run --env-file .env translation-review serve --write
uv run --env-file .env translation-review sample reset --write
```

Expected:

- `verify-store` prints the granted scopes, then pass for the enum values (`AUTO_TRANSLATED`,
  `MANUAL`, `UNKNOWN`), `AUTO_TRANSLATED` read-back, `MANUAL` read-back and outdated.
- `sample load --write` creates draft products and reports any description the store changed.
- `serve` shows the same queue as the demo; decisions show what would be written and the store is
  unchanged.
- `serve --write`: approve, edit, reject and undo appear in the Shopify admin; editing the
  translation in the admin while the page is open makes the next decision on it stop with the
  "text changed" message. Decisions made before in dry run hide nothing. After an approve, changing
  the original in the admin and pressing "Sync with the store" brings the item back, human-reviewed
  and outdated; approving it again clears it.
- Any `--write` with `SHOPIFY_STORE` different from `TRANSLATION_REVIEW_ALLOWED_STORE` is refused
  before any request is sent.
- `sample reset --write` deletes only products tagged `translation-review-demo`.
