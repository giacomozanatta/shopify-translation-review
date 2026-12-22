# Implementation Plan: Optional meaning check with a language model

**Branch**: `012-ai-check` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Summary

The model reads one original and its translation, and returns concrete facts with quotes and a verdict.
Code compares the facts, drops what it cannot find in the text, and turns the rest into ordinary
warnings. Results are saved next to the decision log and found again by the texts they belong to, so
nothing has to be invalidated. The evaluation comes before the page, because its numbers decide whether
the page is worth building.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: none new. `subprocess`, `threading`, `sqlite3` and `json` from the standard library
call the model, run in the background, and save and read results

**Storage**: one new table in the existing SQLite file of each store; one JSON file with recorded results
for the demo

**Testing**: pytest with a fake model, and a fake `claude` script for the one module that starts it

**Target Platform**: the reviewer's computer, with Claude Code installed and signed in

**Performance Goals**: about 10 seconds per description (measured, [research.md](research.md) R2); at most
60 seconds for one item

**Constraints**: 2 calls at a time, because each one is a separate program; no JavaScript

**Scale/Scope**: tens to hundreds of items per run, one reviewer

## Constitution Check

| Principle | How the plan complies |
|-----------|----------------------|
| I. Publishing safety | Cases and recorded results hold invented products only; no session, account or path is recorded |
| II. Store safety | The model returns text that becomes warnings and has no tools; no code path leads from it to a decision or a write. Its answers are escaped like store text. Store credentials are removed from the environment of the command |
| III. Reviewable code | Five small modules, one job each; a failed call is saved and shown with its reason |
| IV. Test-first | Tests use a fake model and a fake command; CI never calls the real one |
| V. Simplicity | No provider framework, job queue library or settings. The model and the instructions are constants |
| Dependencies and external APIs | No new dependency. The command's documentation is linked in research.md, and its behaviour was tried |
| Workflow | Two pull requests, each useful alone |

No violations.

## Project Structure

```text
src/translation_review/
├── ai/
│   ├── model.py        # LanguageModel interface, and ClaudeCommand that runs `claude -p`
│   ├── instructions.py # model name, instructions, their version, answer format
│   ├── findings.py     # answer -> warnings: compare facts, check quotes
│   ├── results.py      # saved results: SQLite for a store, read-only JSON for the demo
│   ├── check.py        # check one text, or many: 2 at a time, stop
│   └── scoring.py      # errors caught and false alarms of the AI check
├── checks/warnings.py  # three new kinds: AI_FACT, AI_MEANING, AI_UNSURE
├── review.py           # adds the warnings of a saved result to an item
├── evaluation.py       # unchanged: the rules alone
├── cli.py              # serve --ai, ai-check, evaluate --ai
└── web/                # buttons, confirmation and progress page
src/translation_review/sample_data/ai_cases.json    # invented cases, some kept apart
src/translation_review/sample_data/ai_results.json  # recorded for the demo
```

**Structure Decision**: a package of its own, so that the rules in `checks/` never depend on a model.

## Design

- **Interface** (FR-016): `LanguageModel.answer(text) -> dict`, or a `ModelError` with a reason to show.
  One class implements it. Tests pass a fake.
- **Input**: the readable text without tags, as JSON with both language codes from the data. The rules
  already check the HTML, and quotes can be mapped back to it.
- **Facts** (FR-001, FR-002): facts with the same part and subject are compared. Amounts with a known unit
  use the tolerances of the quantity check, other values must be the same words. A fact found on one
  side only gives no warning, because the model may have named it differently; the verdict covers what is
  left out.
- **Results** (FR-012, FR-013): each row has a digest of both texts and languages. The page looks up the
  newest row for the current texts. A changed text has no row, so it reads "AI check not run".
- **One item** (FR-009): the request waits in a worker thread, so other pages keep answering.
- **Many items** (FR-010): a run holds a fixed list of texts and two threads. It never reads the store or
  the decisions. It stops when asked, or after three failures in a row, which covers a missing command, a
  missing sign-in and a used-up limit.
- **Progress**: a page of its own reloads itself every 3 seconds with a plain HTML instruction. Other pages
  only show a line with a link and "Stop", so an open edit box is never reloaded.
- **Demo** (FR-018): the same lookup, in the recorded file.

## Delivery: two pull requests

1. **Check, command and evaluation**: `ai/`, `ai-check`, `evaluate --ai`, the cases, and the numbers in the
   README. A saved result shows its warnings on the page when `serve` is started with `--ai`.
   **Stop here** and show the numbers. If SC-001 or SC-002 fails, the owner decides whether to go on.
2. **Page**: "Check with Claude", "Check all" with confirmation, progress and stop, and the recorded
   results in the demo.

## Risks

- **False alarms from wording**: a trial call called "by the water" and "by the sea" different facts. The
  instructions therefore ask only for concrete facts; the cases with free wording measure this.
- **Answers vary**: the same text can get another answer. The evaluation is run once per version of the
  instructions and its date is reported; the README says that the numbers can vary.
- **Undocumented behaviour**: whether a run without a valid answer exits with an error is not documented,
  so a missing answer is treated as a failure whatever the exit code.
- **Cost**: usage counts towards the reviewer's plan. The number of calls is shown before a run.

## Complexity Tracking

No violations to justify.
