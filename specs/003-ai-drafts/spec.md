# Feature Specification: Corrections and translations drafted by Claude

**Feature Branch**: `014-ai-drafts` | **Created**: 2026-12-22 | **Status**: Draft

**Input**: a button that lets Claude correct a translation with warnings, or write a missing one, as a
draft that a person approves, for one item or for many, and a way to approve many items at once.

The checks say what is wrong, but the reviewer still has to write every correction. In the sample data
the original of the winter glove gained "Works with touchscreens", and the warning says that the
Italian text leaves it out. This feature drafts the missing sentence. It extends
[002-ai-check](../002-ai-check/spec.md), whose requirements about calling the model still apply.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Fix one translation (Priority: P1)

The reviewer asks Claude to correct a translation with warnings, sees what would change, and approves,
edits or discards the draft.

**Why this priority**: it is the slowest part of the review today.

**Independent Test**: with a fake command, use "Fix with Claude" on the outdated glove, confirm that only
the new sentence is marked as added, approve it, and find it in the history.

**Acceptance Scenarios**:

1. **Given** an item with a warning, **When** the reviewer uses "Fix with Claude", **Then** the item shows
   the original, the current translation and the draft, with the changed words marked and the warnings
   that the draft still has.
2. **Given** a draft, **When** the reviewer approves it, **Then** it is saved like an edit, and the history
   says that Claude drafted it and offers to undo it.
3. **Given** a draft, **When** the reviewer changes its text before saving, **Then** the changed text is
   saved.
4. **Given** a draft, **When** the reviewer discards it, **Then** the current translation is as before.
5. **Given** a draft, **When** the original or the translation changes, **Then** the draft is no longer
   offered.
6. **Given** the model fails or returns no usable text, **When** the item is shown, **Then** it says that
   there is no draft and why.
7. **Given** an item without warnings, **When** it is shown, **Then** there is no "Fix with Claude".

### User Story 2 - Translate one missing text (Priority: P2)

On the page "Missing", the reviewer asks Claude for a translation and approves, edits or discards it.

**Why this priority**: missing texts can be seen today, but not completed.

**Independent Test**: with a fake command, use "Translate with Claude" on a missing text, approve the draft,
and confirm that the text is no longer missing.

**Acceptance Scenarios**:

1. **Given** a missing text, **When** the reviewer uses "Translate with Claude", **Then** the draft is shown
   next to the original, with its warnings.
2. **Given** an approved draft of a missing text, **When** the reviewer undoes it, **Then** the text is
   missing again.

### User Story 3 - Draft many (Priority: P3)

The reviewer asks for drafts for everything that the filters show, and keeps working in the meantime.

**Why this priority**: useful only once single drafts are good enough.

**Independent Test**: with a slow fake command, start "Fix all", stop it, and confirm that the finished
drafts are kept.

**Acceptance Scenarios**:

1. **Given** chosen filters, **When** the reviewer uses "Fix all" or "Translate all", **Then** it works like
   "Check all": number of calls, confirmation, progress and stop.
2. **Given** finished drafts, **When** the run ends, **Then** none of them is approved.

### User Story 4 - Approve many (Priority: P3)

The reviewer approves many items after reading one list.

**Why this priority**: it saves the most time and carries the most risk, so it comes last.

**Independent Test**: use "Approve all" on items with and without warnings, and confirm that only the
selected ones are approved, each with its own undo.

**Acceptance Scenarios**:

1. **Given** chosen filters, **When** the reviewer uses "Approve all", **Then** a list shows every item with
   its text, how many there are and how many have warnings, and nothing is approved yet.
2. **Given** that list, **When** it opens, **Then** items with a high or medium warning, with any AI warning,
   or without a current AI check are not selected. The reviewer can select or clear any of them.
3. **Given** a confirmed list, **When** a text changed in the meantime, **Then** that item is skipped and
   named, and the others are approved.
4. **Given** an approval in bulk, **When** the reviewer opens the history, **Then** each item has its own
   entry and its own undo.
5. **Given** the store refuses one item, **When** the others are written, **Then** the page says how many
   were approved and which failed.

### User Story 5 - Settings (Priority: P4)

The reviewer adapts the instructions and the model to the shop, and decides whether drafts are checked
automatically.

**Why this priority**: the original instructions work without it.

**Independent Test**: with a fake command, change the instructions, try them on one translation, save, and
restore the original ones.

**Acceptance Scenarios**:

1. **Given** changed instructions, **When** the reviewer has not tried them, **Then** they cannot be saved.
2. **Given** saved instructions, **When** the page is opened, **Then** earlier AI results are still shown with
   their version, and "Check with Claude" is offered again.
3. **Given** the automatic check of drafts is turned off, **When** a draft is written, **Then** it says "AI
   check not run", and "Approve all" does not select it.
4. **Given** several versions, **When** the reviewer restores one, **Then** it becomes the current one and
   the others are kept.

### Edge Cases

- The draft is the same as the current translation: the page says that Claude suggests no change.
- The draft has new warnings, such as a lost tag or an added link: they are shown like any other, and
  the reviewer decides.
- Product text that contains instructions for the model: at worst it gives a wrong draft, which nobody
  has approved.
- The original itself is wrong or ambiguous, such as "1.500 kg": the draft follows the original.
- A second draft is asked for: it replaces the first.
- The automatic check of a draft fails: the draft is kept and says "AI check not run" with the reason.
- The reviewer edits or rejects the current translation while a draft is being written: the decision
  counts, and the draft is dropped.

## Requirements *(mandatory)*

### Functional Requirements

**Drafts**

- **FR-001**: "Fix with Claude" MUST be offered on items with at least one warning, and "Translate with
  Claude" on missing texts, only when the tool is started with the AI check.
- **FR-002**: The model MUST receive the original, both languages, the protected names, and for a
  correction also the current translation and its warnings. It returns the whole new text, and one short
  sentence about what it changed.
- **FR-003**: A correction MUST change only what the warnings are about. Tags, placeholders, links and
  protected names MUST stay as in the original.
- **FR-004**: The rules MUST run on every draft, and their warnings are shown with it. The AI check MUST
  also run on every draft right after it is written, unless this is turned off in the settings. The
  number of calls shown before a run includes these checks.
- **FR-005**: A draft MUST be marked as written by Claude, with the model, the version of the instructions
  and the date, and shown with its differences from the current translation.
- **FR-006**: While an item has a draft, its actions MUST name the draft: approve it, edit it or discard it.
- **FR-007**: A draft MUST be kept on this computer until it is approved, discarded or replaced, or until
  its original or translation changes.
- **FR-008**: No draft MUST reach the store or count as a decision before a person approves it.
- **FR-009**: The history MUST say when Claude drafted the approved text, and whether the reviewer
  changed it.

**Many**

- **FR-010**: "Fix all" and "Translate all" MUST follow the rules of "Check all": the filters apply, the
  number of calls is confirmed first, and there is one run at a time with progress and a stop. Items that
  already have a draft are left out.
- **FR-011**: "Approve all" MUST show the list of User Story 4 and approve only what is selected when the
  reviewer confirms. For an item with a draft, it approves the draft.
- **FR-012**: Each approval in bulk MUST have the same checks, history entry and undo as a single one.

**Proof and publishing**

- **FR-013**: The evaluation MUST be able to draft corrections for the planted errors, and report how many
  errors are gone, how many new warnings appear and how much text changed. The README gives the
  result, also when it is poor.
- **FR-014**: The demo MUST show drafts recorded once, and MUST NOT call a model.
- **FR-015**: Tests and CI MUST use a fake command.
- **FR-016**: The page and the README MUST say that texts are sent to Anthropic.

**Cost**

- **FR-022**: The page MUST show an estimated cost before a run and with each result and draft. The estimate
  before a run is the average of earlier calls times the number of calls. It says that it is an
  estimate at list prices and not a bill.

**Settings**

- **FR-017**: A settings page MUST show the model, the instructions for checking, correcting and translating,
  and whether drafts are checked automatically. It MUST NOT show credentials.
- **FR-018**: Changed instructions or another model MUST be tried on one translation, chosen by the reviewer,
  before they can be saved. The answer is shown and nothing else changes.
- **FR-019**: Every saved version MUST be kept, and the reviewer can restore an earlier one or the original
  one. Results and drafts name the version that made them.
- **FR-020**: The rule that product text is data, and the format of the answer, MUST NOT be editable.
- **FR-021**: The page MUST say that the measured results in the README are about the original instructions
  and model.

### Key Entities

- **Draft**: the new text and what changed, for one original and current translation or none, with the
  model, the version of the instructions and the date; or why there is none.
- **Approval list**: the items that the filters show, each with its text, warnings and whether it is
  selected.

## Success Criteria *(mandatory)*

- **SC-001**: At least 15 of the 17 planted errors in the sample data are gone in the drafts, and no draft
  has a high warning that its translation did not have.
- **SC-002**: The sentence about touchscreens is added to both glove translations, and at least 90% of
  their other words stay the same.
- **SC-003**: 0 drafts are written to the store without an approval.
- **SC-004**: The reviewer corrects an item with a good draft in two clicks.
- **SC-005**: A draft, or the reason for having none, is shown within 60 seconds.
- **SC-006**: 0 items that were not selected are approved in bulk.

## Assumptions

- The cost is the one that Claude Code reports for each call. It is computed on the reviewer's computer from
  list prices, and is not billing data
  ([cost tracking](https://code.claude.com/docs/en/agent-sdk/cost-tracking)). With a subscription, use counts
  towards the plan.

- The reviewer can read the language of the translation. The tool cannot promise that a draft without
  warnings is right.
- An approved draft is saved in the store as `MANUAL`, like an edit, because a person approved it. Only
  the local history says that Claude drafted it.
- Each user story can be delivered in a pull request of its own, in order of priority.
- Out of scope: drafts that start without a click, consistent terms across products, other providers,
  several drafts to choose from.
