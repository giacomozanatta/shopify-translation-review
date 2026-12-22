# Contract: commands

| Command | Effect |
|---------|--------|
| `serve --ai` | Shows AI results on the page and offers the check. Without `--ai`, nothing about it appears |
| `ai-check` | Checks the whole queue of the store. Needs the same variables as `serve`, and never writes to the store |
| `evaluate --ai` | Adds the AI check to the evaluation, on the sample data and `sample_data/ai_cases.json` |
| `evaluate --ai --record PATH` | Also saves the results on the sample data, for the demo |

`ai-check` prints, before the first call:

```text
34 translations to check, 3 already checked. Their texts are sent to Anthropic.
```

then one line per item, and at the end how many were checked, had findings, failed and were left. Ctrl+C
stops it and keeps what is done. Exit codes: 0 when every item has a result, 1 when some failed or were
left, and those of `serve` for settings and store problems.

`evaluate --ai` prints the lists of `evaluate`, then:

```text
                 Rules   Rules and AI check
Caught           ...     ...
Missed           ...     ...
False alarms     ...     ...
Not run          -       ...
```

once for the cases used while writing the instructions and once for those kept apart, followed by the time,
the model and the version of the instructions. `--baseline` compares the rules only.
