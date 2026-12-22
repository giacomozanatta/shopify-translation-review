# Checks and known limits

[Back to the README](../README.md)

Shopify translates product texts automatically. Some results are wrong, such as "2.2 lb" turned
into "2.2 kg", and nobody can read them all. This tool puts the riskiest translations first and
gives the reason for each warning.

## Rules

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

## AI check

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

The page shows an estimated cost for each result and before "Check all". Claude Code computes it from list
prices, so it is not a bill. With a Claude subscription, use counts towards the plan.

```sh
uv run --env-file .env translation-review ai-check
```

`ai-check` checks the whole list from the command line and never changes the store. Results are kept on
this computer, and a translation is checked again only if its text, its original, the model or the
instructions change.

The model lists the facts of both texts with quotes, and says whether the meaning is preserved. The tool
compares the facts itself and ignores any finding whose quote is not in the text. A different fact gives
a high warning, a changed meaning a medium one, and an unsure answer a low one. The AI check only adds
warnings: it cannot remove one, or approve, edit or reject a translation.

## Corrections by Claude

"Fix with Claude" drafts a correction of a translation with warnings. It is on the page only with `serve
--ai`. The model gets both texts, the warnings and the protected names, and is told to change nothing
else. The draft is then checked like any other translation, by the rules and by the AI check, which
takes about 15 seconds in all.

The draft appears below the current translation, with its changes marked and its remaining warnings. It
can be approved, edited or discarded. Until then it stays on this computer. An approved draft is saved
like an edit, and the history says that Claude drafted it. If the original or the translation changes
first, the draft is no longer shown.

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
