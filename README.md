# Translation Review

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

Translation Review ranks AI-made translations in a Shopify store by risk, so the person approving
them starts with the likely mistakes. It supports English to Italian and Dutch.

## Status

This is a prototype. It runs locally, has no login, and has been tested only with sample data. The
review page works with that data. The store connection is not built yet.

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

The two missed kinds cannot be detected: no check knows what a quantity or a word refers to. The
sample data has no empty, identical or unusually long or short translation, so those checks are
tested but not measured here.

False alarms are counted per warning, not per translation. These two come from one sentence, "A 2 in
1 jacket" rightly translated as "Una giacca 2 in 1", explained under Known limits.

`uv run translation-review evaluate` lists every error and false alarm. CI fails if fewer errors are
caught or more false alarms are raised than in [evaluation/baseline.json](evaluation/baseline.json).

## Quick start

One command starts the demo from a clone of this repository. It needs
[uv](https://docs.astral.sh/uv/) and no store, and works offline once uv has installed the
dependencies.

```sh
uv run translation-review demo
```

The review page is then at <http://127.0.0.1:8000>, with the AI-made sample translations in order of
risk. Each one can be approved, edited or rejected, and the log on the page can undo a decision.
Decisions are kept in `var/demo.sqlite3` in the current folder. Deleting that file while the demo is
stopped resets it.

## Checks

Each check compares the original and the translation, and gives a reason in plain words, such as `"2.2 lb" in the original became "2,2 kg"`.

- Quantities: every weight, length, temperature, percentage and plain number needs an equivalent
  on the other side, in any order. Converted weights and lengths may differ by 2%, temperatures by
  1 °C.
- Ambiguous numbers: "1.500 kg" is one and a half kilos in English and 1500 kilos in Italian and
  Dutch, so the same digits on both sides give a warning.
- Sizes: letter sizes from XXS to 3XL, and sizes marked US, UK, EU or IT, must stay the same.
- Names: brand and product names on a fixed list must appear unchanged.
- Placeholders: every `{{ size }}` or `{count}` must be kept as written.
- Unsafe markup: a script, a link or code that runs on an event must not be added, and link targets
  must not change.
- Structure: tags must not be broken, and paragraphs, headings, lists, tables, line breaks, and bold,
  italic or styled text must not be lost or added. Formatting may move within the text.
- Whole text: a translation must not be empty, identical to the original, less than half or more
  than twice as long, or older than the last change to the original. Titles may stay identical.

## Security

The review page is for local use only. It has no login, so anyone using this computer can open it
and make decisions.

- Other computers cannot reach it: the server listens only on 127.0.0.1 and refuses requests for
  any host name except 127.0.0.1 and localhost.
- Other websites cannot make decisions through the browser: every form carries a token that changes
  each time the tool starts.
- Product texts cannot run code: they are shown as plain text, with their tags visible, and the
  content security policy blocks all scripts and external resources.
- Nothing is written to a store. The page shows what would be written, and decisions stay in a local
  log whose entries are never changed or deleted.

## Known limits

The checks compare values and markup and do not understand the text. A translation without warnings
can still be wrong. The rules are frozen: new failures are added to the sample data instead of new
special cases.

- What a quantity refers to is not checked: "80% wool, 20% cotton" translated as "20% wool, 80%
  cotton" gives no warning.
- Repeated equal values are not counted: "2 pockets, 2 zips" against "2 pockets" gives no warning.
- "in" after a number in English is always read as inches. "2 in 1 jacket" translated as "giacca 2
  in 1" gives two false alarms: "2 in" is reported as missing and "2" as added.
- Units are recognised only as kg, g, lb, oz, cm, m, in, ft, °C, °F and %, plus "lbs", "inch" and
  "inches". A unit written as another word, such as "32 pollici", gives a false alarm.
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
