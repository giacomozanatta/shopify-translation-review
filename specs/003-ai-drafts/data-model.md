# Data model: Corrections and translations drafted by Claude

## Table `ai_drafts`

Rows are only added. The newest row for a digest counts.

| Column | Content |
|--------|---------|
| `id` | number, sent back with every action on the draft |
| `texts_digest` | same digest as in `ai_results`: original, current translation, both languages |
| `model`, `instructions_version` | what produced it |
| `text`, `change` | the whole new text and one sentence, or NULL |
| `error` | why there is no draft, or NULL |
| `dismissed` | 1 when the row only says that the draft was approved or discarded |
| `seconds`, `cost`, `created_at` | time, estimated cost in dollars or NULL, date |

## Changes to existing tables

- `ai_results.cost`: estimated cost in dollars, NULL for earlier results.
- `log_entries.draft`: `UNCHANGED` when a draft was approved as written, `CHANGED` when the reviewer edited it,
  NULL for every other decision.

## Answer (from the model)

| Field | Content |
|-------|---------|
| `text` | the whole translation |
| `change` | one short sentence |
