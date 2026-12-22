# Translation Review

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

Translation Review checks AI-made Shopify product translations, from English to Italian and Dutch,
for the person who has to approve them.

## Status

This is a prototype. It runs locally, has no login, and has been tested only with sample data. The
checks on quantities and sizes work and can be measured from the command line. The review page and
the store connection are not built yet.

## Background

Shopify translates product texts automatically. Some results are wrong, such as "2.2 lb" turned
into "2.2 kg", and nobody can read them all. This tool is being built to rank translations by risk,
so that a person reads the riskiest first.

## Evaluation

The checks catch 6 of the 8 errors in the sample data, miss 2 and raise 2 false alarms. We planted
these errors ourselves in 35 translations of 9 fictional products, so the numbers show what the
checks can detect, not how they perform on a real catalogue.

| Planted error | Caught | Missed |
|---------------|--------|--------|
| Wrong weight, length or temperature | 4 | 0 |
| Number that reads differently in each language | 1 | 0 |
| Changed size | 1 | 0 |
| Swapped materials | 0 | 1 |
| Wrong meaning | 0 | 1 |

The two missed kinds cannot be detected: no check knows what a quantity or a word refers to.

False alarms are counted per warning, not per translation. These two come from one sentence, "A 2 in
1 jacket" rightly translated as "Una giacca 2 in 1", explained under Known limits.

CI fails if fewer errors are caught or more false alarms are raised than in
[evaluation/baseline.json](evaluation/baseline.json).

## Quick start

One command runs the evaluation from a clone of this repository. It needs
[uv](https://docs.astral.sh/uv/) and no store, and works offline once uv has installed the
dependencies.

```sh
uv run translation-review evaluate
```

## Checks

Each check compares the visible text of the original and the translation, and gives a reason in
plain words, such as `"2.2 lb" in the original became "2,2 kg"`.

- Quantities: every weight, length, temperature, percentage and plain number needs an equivalent
  on the other side, in any order. Converted weights and lengths may differ by 2%, temperatures by
  1 °C.
- Ambiguous numbers: "1.500 kg" is one and a half kilos in English and 1500 kilos in Italian and
  Dutch, so the same digits on both sides give a warning.
- Sizes: letter sizes from XXS to 3XL, and sizes marked US, UK, EU or IT, must stay the same.

## Known limits

The checks compare values and do not understand the text. A translation without warnings can still
be wrong.

- What a quantity refers to is not checked: "80% wool, 20% cotton" translated as "20% wool, 80%
  cotton" gives no warning.
- Repeated equal values are not counted: "2 pockets, 2 zips" against "2 pockets" gives no warning.
- "in" after a number in English is always read as inches. "2 in 1 jacket" translated as "giacca 2
  in 1" gives two false alarms: "2 in" is reported as missing and "2" as added.
- Units are recognised only as kg, g, lb, oz, cm, m, in, ft, °C, °F and %, plus "lbs", "inch" and
  "inches". A unit written as another word, such as "pollici", gives a false alarm.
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
