# Evaluation

[Back to the README](../README.md)

## Checks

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
1 jacket" rightly translated as "Una giacca 2 in 1", explained under
[Known limits](checks.md#known-limits).

`uv run translation-review evaluate` lists every error and false alarm. CI fails if fewer errors are
caught or more false alarms are raised than in [evaluation/baseline.json](../evaluation/baseline.json).

## AI check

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

## Corrections by Claude

Claude can also draft corrections. In one run on the 10 sample translations with errors, 15 of the 17
errors were gone, and 95% of the words stayed as they were. The other two were corrected as well, but the
AI check raised a false alarm on that draft, so they are not counted. That is also the only new high
warning. `uv run translation-review evaluate --fix` repeats this in about a minute.
