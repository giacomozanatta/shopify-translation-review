# Ideas

Possible later features. Nothing here is planned or promised.

## Missing theme texts

Show the reviewer, read-only, the texts missing from the store theme's translations, as reported
by Shopify's own theme checker. Nothing in the theme is changed.

## After the language model check

The check itself is specified in [specs/002-ai-check](specs/002-ai-check/spec.md). It leaves out:

- Consistent terms: the same word translated the same way in all products.
- Untranslated text: words left in the original language inside a translation.
- Bulk corrections: suggestions for many translations at once.
- Other providers of language models.

## Protected names on the page

Add and remove the protected brand and product names from the review page, and store them per store
in the database, in place of the file `protected-names.txt`.
