# Implementation Plan: Corrections and translations drafted by Claude

**Branch**: `014-ai-drafts` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Summary

A draft is a text saved beside the AI results, found by the original and the translation it was written
for. When either changes, or the draft is approved, it is no longer found. Approving a draft is an edit
with one more note in the history, so writing, undo and safety stay as they are.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: none new

**Storage**: a table for drafts in the SQLite file of each store, a column for the cost of each AI result, and a
column in the log for how a draft was used

**Testing**: pytest with a fake model

**Target Platform**: the reviewer's computer, with Claude Code installed and signed in

**Performance Goals**: a checked draft in about 20 seconds, never more than two calls of 60 seconds

**Constraints**: no JavaScript; two calls at a time

**Scale/Scope**: tens to hundreds of items, one reviewer

## Constitution Check

| Principle | How the plan complies |
|-----------|----------------------|
| I. Publishing safety | Recorded drafts are made from the invented sample products only |
| II. Store safety | A draft becomes a store text only through the route that a person's click calls, with the token and the check that nothing changed. Drafts are escaped like store text |
| III. Reviewable code | One module for drafts, one for their wording; the page reuses the existing review of an item |
| IV. Test-first | A fake model everywhere; CI never calls the real one |
| V. Simplicity | Approving a draft reuses the edit. No new kind of decision, queue or framework |
| Dependencies and external APIs | The reported cost is documented: [cost tracking](https://code.claude.com/docs/en/agent-sdk/cost-tracking) |
| Workflow | Four pull requests, each useful alone |

No violations.

## Design

- **Correction** (FR-002, FR-003): the model gets both texts with their HTML, the reasons of all warnings, and the
  protected names. It returns the whole text and one sentence. An empty text is a failure.
- **Warnings of a draft** (FR-004): the draft is reviewed as if it were the translation, up to date, by the same
  function as every item. The AI check of a draft is an ordinary result for those two texts, so it is
  still there after the approval.
- **One item**: the request waits in a worker thread for both calls, like "Check with Claude".
- **Actions** (FR-006): an item with a draft shows Approve draft, Edit and Discard in place of its own actions.
  Each sends the number of the draft, so that only the draft that was seen can be approved.
- **History** (FR-009): a column says that the text was drafted, and whether the reviewer changed it.
- **Demo** (FR-014): recorded drafts are copied into the demo's file when it starts, unless a draft for the
  same texts was there before. Everything but asking for new ones then works.
- **Evaluation** (FR-013): `evaluate --fix` drafts a correction for each sample translation with a planted error.
  An error counts as gone when its rule no longer warns and the AI check of the draft finds nothing.
- **Cost** (FR-022): the average of saved results with a cost, or of the recorded ones when there is none yet.
- **Settings** (FR-017 to FR-021): planned in detail with the fourth pull request.

## Delivery

1. **Fix one translation**, with the evaluation, the demo and the cost.
2. **Translate one missing text, and draft many.**
3. **Approve many.**
4. **Settings.**

## Risks

- **A smooth draft that is wrong**: the same model writes and checks it. The page keeps the warning that
  automatic checks miss errors, and the evaluation reports drafts that a person should read.
- **More changed than needed**: the evaluation measures how many words of the translation stay.

## Complexity Tracking

No violations to justify.
