# Data Model: Translation Review

All types are immutable dataclasses or enums unless stated. Numbers in checks use `Decimal`.

## Catalogue (read from the sample files or the store)

### Source (enum)

A `StrEnum` whose values are the store's `TranslationSource` literals, confirmed by
introspection: `AUTO_TRANSLATED`, `MANUAL`, `UNKNOWN`. It is the single mapping to the store
(research.md, R1); the sample file, fixtures and log use the same literals.
Origin shown to the reviewer: `AUTO_TRANSLATED` → "AI-made", `MANUAL` → "human-reviewed",
`UNKNOWN` → "unknown". A `MANUAL` translation stays `MANUAL` when its original changes.

### Field (enum)

`TITLE` (store key `title`), `DESCRIPTION` (store key `body_html`). Fixed order: title, then
description.

### Locale

`en` is the original language; `it` and `nl` are the translation languages (spec, FR-001). A
`Locale` enum with these three values; nothing else is loaded.

### ProductText

One field of one product in the original language.

| Field | Type | Notes |
|-------|------|-------|
| `product_id` | `str` | Store GID, or the sample handle offline |
| `product_title` | `str` | For display and fixed ordering |
| `position` | `int` | Product order in the catalogue, for the fixed sort |
| `field` | `Field` | |
| `value` | `str` | Original text, may contain HTML |
| `digest` | `str` | Store content digest; offline, a SHA-256 of the value |

### Translation

| Field | Type | Notes |
|-------|------|-------|
| `text` | `ProductText` | The original it translates |
| `locale` | `Locale` | `it` or `nl` |
| `value` | `str` | May be empty (FR-003) |
| `source` | `Source` | |
| `outdated` | `bool` | From the store (FR-013) |

A missing translation is the absence of a `Translation` for a (`ProductText`, `Locale`) pair.

### TranslationKey

(`product_id`, `field`, `locale`): identifies one translation slot across reads, decisions and
the log.

### Fingerprint

SHA-256 over original value, translation value (or empty marker), source and outdated mark, rendered into each
form. Compared on submit to detect a change since display (FR-024).

### Catalogue

Product texts, translations and the protected-name list, as read at one moment. Offline it comes
from `sample_data/products.json`; online from the store, with the protected names from
`protected-names.txt` (FR-010). An original that is empty in the store is left out.
Online it also holds the address of each published product in each published language (FR-040).

## Checks

### Severity (enum, ordered)

`LOW` < `MEDIUM` < `HIGH`.

### WarningKind (enum)

| Kind | Severity | Spec |
|------|----------|------|
| `EMPTY` | HIGH | FR-003 |
| `IDENTICAL` | MEDIUM | FR-004 |
| `QUANTITY_MISMATCH` | HIGH | FR-005, FR-006 |
| `AMBIGUOUS_NUMBER` | MEDIUM | FR-008 |
| `SIZE_CHANGED` | HIGH | FR-009 |
| `NAME_ALTERED` | HIGH | FR-010 |
| `UNSAFE_MARKUP` | HIGH | FR-011: script, event attribute or link added; link target changed |
| `MALFORMED_MARKUP` | HIGH | FR-011: malformed tag; required end tag missing |
| `PLACEHOLDER_CHANGED` | HIGH | FR-011: placeholder missing, changed or added |
| `BLOCK_STRUCTURE` | MEDIUM | FR-011: `p`, `li`, `ul`, `ol`, `h1`–`h6`, `table` missing or added |
| `INLINE_STRUCTURE` | LOW | FR-011: `br` or `b`, `strong`, `em`, `i`, `span` missing or added |
| `UNUSUAL_LENGTH` | LOW | FR-012 |
| `OUTDATED` | HIGH | FR-013 |

Severity is a property of the kind, not stored separately.

### Span

`start`, `end` (character offsets in the raw text) and `text` (the original words), so the page
can highlight them.

### Warning

| Field | Type | Notes |
|-------|------|-------|
| `kind` | `WarningKind` | |
| `reason` | `str` | Plain language, e.g. `"1 kg" in the original became "2.2 kg"` |
| `original_spans` | `tuple[Span, ...]` | May be empty |
| `translation_spans` | `tuple[Span, ...]` | May be empty |

### Quantity

| Field | Type | Notes |
|-------|------|-------|
| `span` | `Span` | Number and unit as written |
| `dimension` | `Dimension` | `WEIGHT`, `LENGTH`, `TEMPERATURE`, `PERCENT`, `PLAIN` |
| `usual` | `Decimal \| None` | Value in the base unit, read with the text's language format |
| `other` | `Decimal \| None` | Value read with the other format, when different and valid |

At least one of `usual` and `other` is set. Base units: gram, millimetre, degree Celsius;
percentages and plain numbers are unitless.

Validation: equivalent when dimensions are equal and amounts differ by at most 2% of the larger
amount; temperature by at most 1 °C; percentages and plain numbers exactly equal (FR-006).

## Review queue

### ReviewItem

`Translation` plus its `warnings: tuple[Warning, ...]` and `fingerprint`.

Sort key (FR-014): highest severity descending, warning count descending, then `position`,
`field`, `locale`. Items without warnings last.

Views: `queue` (source `AUTO_TRANSLATED`, or any source with `outdated = true`), `unknown` (source `UNKNOWN`),
`missing` (below). `MANUAL` appears in `queue` only when outdated, and never in `unknown` (FR-017).

### MissingText

A (`ProductText`, `Locale`) pair without a `Translation`, for each `Locale` in the catalogue's `languages`:
the translation languages enabled in the store, or both in the sample data (FR-018). It is computed
from the catalogue as the decisions leave it, so a rejected translation is missing and an undone
reject is not. Sort key: `position`, `field`, `locale`.

## Decision log (SQLite)

### Action (enum)

`APPROVE`, `EDIT`, `REJECT`, `UNDO`.

### Status (enum)

`LOCAL` (dry-run decision, never written), `STARTED` (store write about to be sent), `WRITTEN`
and `FAILED` (outcome of a `STARTED` entry).

### LogEntry (table `log_entries`)

| Column | Type | Notes |
|--------|------|-------|
| `id` | INTEGER PRIMARY KEY | Increasing |
| `status` | TEXT NOT NULL | CHECK in the four statuses |
| `outcome_of` | INTEGER | REFERENCES `log_entries(id)`; set only for `WRITTEN` and `FAILED`, UNIQUE |
| `product_id` | TEXT NOT NULL | |
| `field` | TEXT NOT NULL | |
| `locale` | TEXT NOT NULL | |
| `action` | TEXT NOT NULL | CHECK in the four actions |
| `previous_value` | TEXT | NULL when there was no translation |
| `new_value` | TEXT | NULL after reject |
| `source_before` | TEXT | NULL when there was no translation |
| `source_after` | TEXT | NULL after reject |
| `undoes` | INTEGER | REFERENCES `log_entries(id)`; set only for UNDO; points at a `LOCAL` or `WRITTEN` entry |
| `error` | TEXT | Store error message; set only for `FAILED` |
| `created_at` | TEXT NOT NULL | ISO 8601, UTC |
| `original_digest` | TEXT | Digest of the original the reviewer saw; NULL only in entries made before this column existed |
| `was_outdated` | INTEGER | 1 when the translation was outdated before the decision, else 0; NULL only in entries made before this column existed |

Outcome entries repeat the decision columns of their `STARTED` entry, so every row reads on its
own.

A file made before `original_digest` or `was_outdated` existed gets the column when it is opened. Its
entries are not changed.

Rules (FR-022, FR-023):

- Triggers abort any UPDATE or DELETE on `log_entries`: the log is append-only.
- APPROVE: `new_value = previous_value`, `source_after = MANUAL`.
- EDIT: `new_value` is the reviewer's text, `source_after = MANUAL`.
- Approve and edit are written against the current original's digest, so the translation is no
  longer outdated afterwards (FR-020).
- REJECT: `new_value` and `source_after` are NULL.
- Dry run: one `LOCAL` entry per decision.
- Writing: a `STARTED` entry is committed before the store call; after it, a `WRITTEN` or
  `FAILED` entry with `outcome_of` set is committed. A crash between the two leaves a `STARTED`
  entry without an outcome.
- Unconfirmed writes: `STARTED` entries that no outcome entry points at. The page lists them on
  every load until an outcome exists.
- UNDO of entry E: E must be `LOCAL` in dry run or `WRITTEN` when writing, and the current value
  and source must equal E's `new_value` and `source_after`, and the original and the outdated mark must be as E left them. In dry run E must also still count
  (see Effective state in dry run). Then `new_value = E.previous_value`,
  `source_after = E.source_before`. The undo itself is logged like any decision.

### State transitions of one translation slot

```text
missing ──(undo of a reject)──> present(value, source)
present(v, any source, outdated or not) ──approve──> present(v, MANUAL, current)
present(v, any) ──edit(w)──> present(w, MANUAL, current)
present(v, any) ──reject──> missing
any ──undo(E)──> state before E   [only if current state = state after E]
```

### Effective state in dry run

Dry run never writes, so the state shown is the catalogue with the `LOCAL` entries that still count
replayed on top, in id order (FR-036). An entry counts when all of these hold:

- its `original_digest` is the digest of the current original;
- its `previous_value` and `source_before` equal the translation at that point of the replay;
- for an UNDO, the entry it undoes counts.

An entry that does not count is skipped and stays in the log. If the store returns to exactly what
the reviewer saw, the entry counts again.

When writing, the store already holds the result and nothing is replayed, so `LOCAL` entries never
hide an item (FR-037).

### Outdated translations brought back by an undo

The store marks every registered translation as up to date. When the latest `WRITTEN` entry of a
translation is an UNDO of an entry with `was_outdated`, and the original, value and source are still
those of that UNDO, the translation is shown as outdated in both modes (FR-023).

## Sample data and evaluation

### Sample file (`sample_data/products.json`)

Schema in [contracts/sample-data.md](contracts/sample-data.md). Each translation carries
`labels: list[str]`, the expected warning kinds, plus two kinds no check produces:
`MATERIAL_SWAP` and `MEANING`.

### EvaluationResult

| Field | Type | Notes |
|-------|------|-------|
| `caught` | `tuple[LabelOutcome, ...]` | Label with a warning of the same kind on that translation |
| `missed` | `tuple[LabelOutcome, ...]` | Label without one |
| `false_alarms` | `tuple[LabelOutcome, ...]` | Warning whose kind is not among that translation's labels |

`LabelOutcome` = `TranslationKey` + kind. `OUTDATED` warnings come from the outdated sample entry
and are labelled like any other.

### Baseline (`evaluation/baseline.json`)

`{"caught": int, "false_alarms": int}`. The evaluation fails when `caught` is lower or
`false_alarms` higher than the baseline.
