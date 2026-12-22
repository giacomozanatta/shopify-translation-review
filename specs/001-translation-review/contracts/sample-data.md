# Contract: Sample Data File

`src/translation_review/sample_data/products.json`, UTF-8. The same file feeds the offline demo,
the evaluation and `sample load` (FR-029, FR-031). All names are fictional.

## Shape

```json
{
  "protected_names": ["Nordvik", "Alpenglow"],
  "products": [
    {
      "handle": "nordvik-alpine-parka",
      "vendor": "Nordvik",
      "title": {
        "en": "Nordvik Alpine Parka",
        "translations": {
          "it": {"value": "Parka Alpine Nordvik", "source": "AUTO_TRANSLATED", "labels": []},
          "nl": {"value": "Nordvik Alpine Parka", "source": "AUTO_TRANSLATED", "labels": []}
        }
      },
      "body_html": {
        "en": "<p>Weighs 2.2 lb. Machine wash at 30 °C.</p>",
        "translations": {
          "it": {"value": "<p>Pesa 1 kg. Lavare in lavatrice a 30 °C.</p>",
                 "source": "AUTO_TRANSLATED", "labels": []}
        },
        "updated_en": null
      }
    }
  ]
}
```

## Rules

- Fields are exactly `title` and `body_html`, matching the store's translatable keys.
- `translations` may omit `it` or `nl`: that translation is missing.
- `source` is `AUTO_TRANSLATED`, `MANUAL` or `UNKNOWN`, the store's literals (research.md, R1);
  it defaults to `AUTO_TRANSLATED` when omitted (FR-029).
- `labels` lists the warning kinds expected on that translation (data-model.md, WarningKind),
  plus `MATERIAL_SWAP` and `MEANING`, which no check produces and the evaluation must report as
  missed. An empty list means no warning is expected.
- `updated_en`, when not null, replaces the original after the translations are registered,
  making them outdated. Offline the loader applies it the same way and marks them outdated.
- Loading rejects the file, naming the product, if a field, locale, source or label is unknown.

## Required content (FR-029)

- 10 products; about a third with deliberate, labelled errors.
- Descriptions of about 60 to 130 words, laid out as on a shop's product page: an introduction, then
  headings, lists and short paragraphs on features, fit, materials and care, one tag per line.
  The text is original, and all brands are fictional.
- At least: one wrong unit conversion; correct conversions in several units; one correct
  translation with quantities in a different order; one material swap; one wrong meaning; one
  changed size; one altered protected name; one changed placeholder; one ambiguous number;
  at least one missing, one outdated and one `UNKNOWN` translation, plus one `MANUAL`, including
  one outdated `MANUAL`.
- One known false alarm, with no label: "A 2 in 1 jacket" translated as "Una giacca 2 in 1". The
  check reads "2 in" as inches; telling it from "waist 32 in" needs understanding, so there is no
  special rule. "Waist 32 in" also appears once as "vita 81 cm" and once, labelled, as "32 cm".
- HTML structure, one case per level: high, a `MALFORMED_MARKUP` case (a `<strong>` left open);
  medium, a `BLOCK_STRUCTURE` case (a list item missing); low, an `INLINE_STRUCTURE` case (a `<br>`
  missing). Plus one translation with a moved `<b>` and omitted `</p>`, labelled with no
  structure warning.
- Security cases, labelled `UNSAFE_MARKUP`: one translation with an added link to
  `https://example.com/`, and one with an added `<script>` whose body is only a comment
  (`<script>/* sample */</script>`). Both are harmless if ever rendered, and the page never
  renders them (FR-027).
