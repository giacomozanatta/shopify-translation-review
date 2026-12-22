# Data model: Optional meaning check with a language model

## Answer (from the model)

| Field | Content |
|-------|---------|
| `original_facts`, `translation_facts` | list of `part`, `subject`, `value`, `unit` (may be empty), `quote` |
| `meaning` | `preserved`, `not_preserved` or `unsure` |
| `reason` | one short sentence |
| `original_quotes`, `translation_quotes` | lists of passages that show the problem; empty if preserved |

Part, subject, value and unit are in the original's language, and numbers use a decimal point.

## AI warnings

| Kind | Level | When |
|------|-------|------|
| `AI_FACT` | high | same part and subject, different value |
| `AI_MEANING` | medium | `not_preserved` |
| `AI_UNSURE` | low | `unsure` |

- Part and subject are compared without case. If either side has the same fact more than once, one equal
  pair is enough.
- Every quote used must be in its text, with spaces treated alike. Otherwise the finding is dropped. A
  verdict needs at least one quote.
- Quotes become the highlights of the warning.

## Table `ai_results`

Rows are only added. The newest row for a digest counts.

| Column | Content |
|--------|---------|
| `id` | number |
| `texts_digest` | SHA-256 of original, translation and both languages |
| `model`, `instructions_version` | what produced it |
| `answer` | JSON, or NULL when the call failed |
| `error` | reason, or NULL when it worked; exactly one of the two is set |
| `seconds`, `created_at` | time taken and date |

A result is **current** when it has an answer and its model and version are those in use. Only items without
a current result are sent. An older answer is still shown, with its version. A failure never hides an
earlier answer for the same texts.

`sample_data/ai_results.json` holds the same fields for the demo.

## Instructions version

A number in the code, next to the text. A test compares the text with a stored digest, so that the text
cannot change without a new number.

## Run

In memory only: the items, how many are done and failed, whether a stop was asked, and the last reason for a
failure. There is at most one. States: `running` → `finished`, `stopped` or `failed` (three failures in a
row).

## Evaluation case

`evaluation/ai_cases.json`: `original`, `translation`, both languages, `error_words` (the wrong words in the
translation, empty if it is correct) and `kept_apart`.

- **Caught**: an AI warning highlights at least part of the `error_words`. `AI_UNSURE` does not count.
- **False alarm**: any AI warning that highlights no planted error.
- **Not run**: the call failed.

Translations of the sample data with an error in their words get `error_words` too. Their `labels`, and so
the baseline of the rules, do not change.
