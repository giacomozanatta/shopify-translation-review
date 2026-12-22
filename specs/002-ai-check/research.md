# Research: Optional meaning check with a language model

## R1. Calling Claude Code

**Decision**: `claude -p --model <model> --system-prompt <instructions> --output-format json --json-schema <format>
--tools "" --strict-mcp-config --safe-mode --no-session-persistence`, in an empty temporary folder, with the
texts on standard input and a time limit of 60 seconds. `SHOPIFY_*` variables and `ANTHROPIC_API_KEY` are
removed from its environment, so that it gets no store credentials and uses the sign-in.

**Rationale**, from [headless mode](https://code.claude.com/docs/en/headless) and the
[command line reference](https://code.claude.com/docs/en/cli-reference):

- The answer is in `structured_output`. The field is absent when there is no valid answer.
- `is_error` is `true` for a failed sign-in or a limit, while `subtype` stays `success`.
- Without a mode that turns them off, `-p` loads the user's hooks, MCP servers and CLAUDE.md files.
  `--safe-mode` turns customizations off and keeps the sign-in.
- Standard input is limited to 10 MB.

**Tried** on 2026-12-22 with version 2.1.356: a valid call exits 0 with the answer; an unknown model exits
1 with `is_error` and a readable `result`.

**Not documented**: the exit code when the answer does not fit the format, and which limits apply to a
subscription used this way.

**Alternatives considered**: `--bare` needs an API key. The API with the `anthropic` package needs a key and
a dependency.

## R2. Model and time

**Decision**: `claude-sonnet-5-6`, 2 calls at a time.

**Rationale**: tried on one short text and three sample descriptions, with draft instructions. It found
the swapped materials, the reversed care instruction and the changed button count, accepted 2.2 lb as
1 kg, and found nothing in the correct "2 in 1" translation that the rules flag wrongly. Every quote was in
the text. A description took about 10 seconds, so 37 items take about 3 minutes. Four texts are a trial,
not a measurement: that is the job of the evaluation.

**Alternatives considered**: a larger model, if the numbers are poor. More calls at a time would be
faster, but each one is a separate program and uses memory.

## R3. What counts as a fact

**Decision**: only concrete facts: amounts, sizes, materials, colours, counts, places of origin,
certifications, and whether something is suitable or allowed. Each quote is one continuous passage.

**Rationale**: in the trial, "windy days by the water" and "windy days by the sea" had different words for
the same thing, which would be a false high warning. The verdict also joined several quotes with "…",
which would not be found in the text.

**Alternatives considered**: letting the model say which facts differ. The specification rules it out, and a
comparison in code can be tested.

## R4. Progress without JavaScript

**Decision**: a progress page with `<meta http-equiv="refresh">`. It is allowed by the current content
security policy, which has no rule for it.

**Alternatives considered**: a script, which the policy blocks; reloading every page, which would lose text
typed in an edit box.
