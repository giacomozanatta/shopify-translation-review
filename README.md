# Translation Review

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

Translation Review ranks AI-made translations in a Shopify store by risk, so the person approving
them starts with the likely mistakes. It supports English to Italian and Dutch.

## Status

This is a prototype. It runs locally, has no login, and has been tested only with sample data
on a development store.

## Demo

The Dutch text of a jacket says that it can go in the dryer, and the original says the opposite. The
AI check finds the error, Claude drafts a correction, and the store shows it once the draft is
approved. The waits are shortened.

![A wrong Dutch care instruction is found, corrected, approved and shown in the store](docs/demo-dutch.gif)

The same demo is available as a video [in Dutch](docs/demo-dutch.mp4) and, with swapped materials
in a translation, [in Italian](docs/demo-italian.mp4).

## Background

Shopify translates product texts automatically. Some results are wrong, such as "2.2 lb" turned
into "2.2 kg", and nobody can read them all. This tool puts the riskiest translations first and
gives the reason for each warning.

## Evaluation

The checks catch 15 of the 17 errors in the sample data, miss 2 and raise 2 false alarms. We planted
these errors ourselves in 39 translations of 10 fictional products, so the numbers show what the
checks can detect, not how they perform on a real catalogue.

| Planted error | Caught | Missed |
|---------------|--------|--------|
| Wrong weight, length or temperature | 4 | 0 |
| Number that reads differently in each language | 1 | 0 |
| Changed size | 1 | 0 |
| Altered brand name | 1 | 0 |
| Changed placeholder | 1 | 0 |
| Added link or script | 2 | 0 |
| Broken tag | 1 | 0 |
| Missing list item or line break | 2 | 0 |
| Original changed after the translation | 2 | 0 |
| Swapped materials | 0 | 1 |
| Wrong meaning | 0 | 1 |

The two missed kinds need an understanding of the text, which these checks do not have. The sample
data has no empty, identical or unusually long or short translation, so those checks are
tested but not measured here.

False alarms are counted per warning, not per translation. These two come from one sentence, "A 2 in
1 jacket" rightly translated as "Una giacca 2 in 1", explained under Known limits.

`uv run translation-review evaluate` lists every error and false alarm. CI fails if fewer errors are
caught or more false alarms are raised than in [evaluation/baseline.json](evaluation/baseline.json).

The optional AI check catches both missed errors in the sample data, and all 10 errors of meaning in
22 more invented translations. It adds 1 or 2 false alarms, for "similar colours" translated as "the same
colour". 12 of the 22 translations, with 6 of the errors, were kept apart and not used while writing the
instructions for the model.

| Translations | Errors | Caught by the checks | Caught with the AI check | False alarms added |
|--------------|--------|----------------------|--------------------------|--------------------|
| Sample data, 39 | 17 | 15 | 17 | 0 |
| Invented, 10 | 4 | 0 | 4 | 0 |
| Invented and kept apart, 12 | 6 | 0 | 6 | 1 or 2 |

These numbers come from two runs on 22 December 2026 with `claude-sonnet-5-6`. The errors are few and
clear, and a model can answer differently each time, so a real catalogue will give other results.
`uv run translation-review evaluate --ai` repeats the measurement in about three minutes and sends
only the invented texts to Anthropic.

Claude can also draft corrections. In one run on the 10 sample translations with errors, 15 of the 17
errors were gone, and 95% of the words stayed as they were. The other two were corrected as well, but the
AI check raised a false alarm on that draft, so they are not counted. That is also the only new high
warning. `uv run translation-review evaluate --fix` repeats this in about a minute.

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

## Connecting a store

The review page can show the translations of a Shopify store in place of the sample data. It keeps
every decision on this computer, and writes it to the store only when started with `--write`.

It requires Shopify Admin API 2027-01 or later. This version adds the `source` field, which records
whether a translation was automatic or reviewed by a person. Earlier versions store every write as
`MANUAL`, so automatic translations could not be told apart. Version 2027-01 is a release candidate
at the time of writing. It is set in
[client.py](src/translation_review/shopify/client.py).

1. In the Shopify Dev Dashboard, create a development store, and an app with the scopes
   `write_products`, `write_translations` and `read_locales`. Release the app and install it on the
   store. The error `app_not_installed` means that the app was created but not installed. The tool
   stops if the app has any scope beyond these.
2. In the store's settings, enable Italian and Dutch. The main language must be English.
3. Copy `.env.example` to `.env` and fill it in. Git ignores this file.
4. List the brand and product names that must stay unchanged in
   [protected-names.txt](protected-names.txt), one per line. It starts with the names of the sample
   products. Empty lines and lines starting with `#` are ignored. Without this file, `serve` works
   but does not check names.

```sh
uv run --env-file .env translation-review verify-store --write
uv run --env-file .env translation-review sample load --write
uv run --env-file .env translation-review serve
```

`verify-store` checks on a temporary product that the store keeps the source of a translation and
marks it as outdated when the original changes. `sample load` creates the sample products as drafts,
and `sample reset --write` deletes them. `serve` changes the store only with `--write`. When a page
is loaded, it reads the store again if the last read is more than five minutes old. The button "Sync"
reads it at once. A product is also read again before each decision on it.

The eye icon next to a product name opens its page in the store, in the language of the translation.
It is there only for products and languages that are published. If the store is behind a password
page, the browser asks for the password first.

A decision counts only for the original and the translation it was made on. If either changes in the
store, the translation returns to the list with its current text and warnings, and the decision
stays in the history. An outdated translation is always listed, whoever made it. One that the store marks
as `MANUAL` and up to date is not, because a person has reviewed it.

Writing decisions to the store takes one more option:

```sh
uv run --env-file .env translation-review serve --write
```

Approve and edit save the translation in the store as `MANUAL`, and reject removes it. Undo writes
the previous text and source back, if nothing has changed since. Decisions made without `--write`
are not sent to the store and hide nothing in this mode. The log records each write before and after
it is made. If the tool stops in between, the page shows the write as unconfirmed, to be checked in
the store.

Commands that change the store need `--write`, and `TRANSLATION_REVIEW_ALLOWED_STORE` must name the
same store as `SHOPIFY_STORE`. Without `--write`, `sample load` and `sample reset` only show what
they would do, and `serve` keeps each decision on this computer.

## Checks

Each check compares the original and the translation, and gives a reason in plain words, such as `"2.2 lb" in the original became "2,2 kg"`.

- Quantities: every weight, length, temperature, percentage and plain number needs an equivalent
  on the other side, in any order. Converted weights and lengths may differ by 2%, temperatures by
  1 °C.
- Ambiguous numbers: "1.500 kg" is one and a half kilos in English and 1500 kilos in Italian and
  Dutch, so the same digits on both sides give a warning.
- Sizes: letter sizes from XXS to 3XL, and sizes marked US, UK, EU or IT, must stay the same.
- Names: brand and product names on a list must appear unchanged.
- Placeholders: every `{{ size }}` or `{count}` must be kept as written.
- Unsafe markup: a script, a link or code that runs on an event must not be added, and link targets
  must not change.
- Structure: tags must not be broken, and paragraphs, headings, lists, tables, line breaks, and bold,
  italic or styled text must not be lost or added. Formatting may move within the text.
- Whole text: a translation must not be empty, identical to the original, less than half or more
  than twice as long, or older than the last change to the original. Titles may stay identical.

### AI check

The AI check looks for errors of meaning, such as swapped materials or a reversed care instruction. It
is off by default, and it sends the product texts to Anthropic. It needs
[Claude Code](https://code.claude.com/docs/en/overview), signed in on this computer, and its use counts
towards that account.

```sh
uv run --env-file .env translation-review serve --ai
```

With `--ai`, the review page shows the results and offers the check. It never starts by itself. "Check
with Claude" checks one translation, in about ten seconds. "Check all" checks the translations that the
filters show, two at a time. It says how many calls it will make and asks for confirmation, then runs in
the background with its progress and a button to stop it.

```sh
uv run --env-file .env translation-review ai-check
```

The page shows an estimated cost for each result and before "Check all". Claude Code computes it from list
prices, so it is not a bill. With a Claude subscription, use counts towards the plan.

`ai-check` checks the whole list from the command line and never changes the store. Results are kept on
this computer, and a translation is checked again only if its text, its original, the model or the
instructions change.

The model lists the facts of both texts with quotes, and says whether the meaning is preserved. The tool
compares the facts itself and ignores any finding whose quote is not in the text. A different fact gives
a high warning, a changed meaning a medium one, and an unsure answer a low one. The AI check only adds
warnings: it cannot remove one, or approve, edit or reject a translation.

### Corrections by Claude

"Fix with Claude" drafts a correction of a translation with warnings. It is on the page only with `serve
--ai`. The model gets both texts, the warnings and the protected names, and is told to change nothing
else. The draft is then checked like any other translation, by the rules and by the AI check, which
takes about 15 seconds in all.

The draft appears below the current translation, with its changes marked and its remaining warnings. It
can be approved, edited or discarded. Until then it stays on this computer. An approved draft is saved
like an edit, and the history says that Claude drafted it. If the original or the translation changes
first, the draft is no longer shown.

## Security

The review page is for local use only. It has no login, so anyone using this computer can open it
and make decisions.

- Other computers cannot reach it: the server listens only on 127.0.0.1 and refuses requests for
  any host name except 127.0.0.1 and localhost.
- Other websites cannot make decisions through the browser: every form carries a token that changes
  each time the tool starts.
- Product texts cannot run code: their formatting is rebuilt from a fixed list of the page's own
  elements, without links, images or attributes, and their HTML is shown only as plain text. The
  content security policy blocks all scripts and external resources.
- Decisions are written to a store only with `serve --write`. Otherwise they stay on this computer.
  Every decision stays in a local log whose entries are never changed or deleted.
- Product texts leave this computer only when the AI check is run, which sends them to Anthropic. The model gets
  no tools and no store credentials, and its answers can only become warnings, or
  drafts that a person has to approve.
- Only one store can be changed, by the commands that need `--write`. The access token is kept in
  memory, and neither it nor the client secret appears in errors or logs.

## Known limits

The checks compare values and markup and do not understand the text. The AI check can miss errors too,
so a translation without warnings can still be wrong. The rules are frozen: new failures are added to the sample data instead of new
special cases.

- "View in store" expects each language under its own path, such as `/it/`. In a store that gives a
  language its own domain, the link does not work.
- Translations of unknown origin are read from a store but listed only when they are outdated.
- Shopify marks every translation it receives as up to date. After an undo of a decision on an
  outdated translation, only this tool still shows it as outdated.
- What a quantity refers to is checked only by the AI check: "80% wool, 20% cotton" translated as "20% wool, 80%
  cotton" gives no other warning.
- Repeated equal values are not counted: "2 pockets, 2 zips" against "2 pockets" gives no warning.
- "in" after a number in English is always read as inches. "2 in 1 jacket" translated as "giacca 2
  in 1" gives two false alarms: "2 in" is reported as missing and "2" as added.
- Units are recognised only as kg, g, lb, oz, cm, m, in, ft, °C, °F and %, plus "lbs", "inch" and
  "inches". A unit written in another way, such as "32 pollici" or `32"`, gives a false alarm.
- When one of several similar tags is lost, such as one item of a list, the warning is right but may
  name the wrong place.
- Numbers written as words are not read: "2 pockets" translated as "due tasche" gives a false alarm.

## Development

The project is written spec-first with an AI coding agent: the
[specification](specs/001-translation-review/spec.md) and the
[plan](specs/001-translation-review/plan.md) come before the code, and a person reviews each pull
request.

`scripts/check.sh` runs the same steps as CI: linting, type checks, tests, the evaluation, a
dependency audit and a secret scan of the full git history. It needs
[gitleaks](https://github.com/gitleaks/gitleaks) in the version set in `scripts/gitleaks.env`. On
Linux x64, `scripts/install-gitleaks.sh DIRECTORY` downloads it and verifies its checksum.

```sh
scripts/check.sh
```

## License

[MIT](LICENSE)
