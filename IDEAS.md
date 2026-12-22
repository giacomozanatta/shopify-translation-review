# Ideas

Possible later features. Nothing here is planned or promised.

## Missing theme texts

Show the reviewer, read-only, the texts missing from the store theme's translations, as reported
by Shopify's own theme checker. Nothing in the theme is changed.

## Drafts by Claude

The next specification, after the meaning check in [specs/002-ai-check](specs/002-ai-check/spec.md). Every
action starts from a button, and nothing reaches the store until a person approves it.

- "Fix with Claude" drafts a corrected translation of an item with warnings, changing as little as
  possible. "Translate with Claude" drafts a missing one. Both work on one item or on all that the
  filters show, like "Check all".
- The rules run on every draft. The original, the current translation and the draft are shown together
  with the warnings. A draft is dropped if the original or the translation changes.
- "Approve all" first shows the number of items, how many have warnings, and the list to confirm. Items
  with any AI warning, or with a medium or high warning, are not selected.
- Each approval in bulk is its own entry in the history, says that a model wrote the draft, and can be
  undone.
- A settings page shows the model and the instructions. They can be edited, tried on one translation
  before saving, and restored. Every version is kept. No credentials are shown.

## Further ideas for the language model

- Webhooks that start a check when a product changes in the store.
- Consistent terms: the same word translated the same way in all products.
- Untranslated text: words left in the original language inside a translation.
- Other providers of language models.

## Protected names on the page

Add and remove the protected brand and product names from the review page, and store them per store
in the database, in place of the file `protected-names.txt`.
