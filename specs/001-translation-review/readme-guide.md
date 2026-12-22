# README guide

Follow these rules every time the README or a file in `docs/` is touched. The Style section also
applies to pull request descriptions and commit messages.

## Principle

Follow Barbara Minto's Pyramid Principle.

- Start with the answer: the first sentence is the top of the pyramid, and everything below
  supports or explains it.
- Every section answers the question that the one above raises in the reader's mind: what it
  does, what that looks like, whether it works, how to run it, how it is built.
- Apply it inside each section too: the main point first, then the reasons or details. The first
  sentence of each paragraph carries its point.
- Ideas in the same group are of the same kind and in a logical order.
- Each section must make sense to someone who stops reading right after it.
- Test: reading only the first sentence of each section must give a correct summary of the
  project. If it does not, rewrite.
- Do not mention the Pyramid Principle in the README itself.

## Sections, in order

The README stays under 120 lines. Details go to the files in `docs/`, linked where they are needed.

1. Two sentences: what it does, that it combines rules with an AI check by Claude, and that a
   person approves every change.
2. Demo: the animated image and the links to the two videos.
3. Results: three sentences and one table with the errors caught by the rules, the errors caught with
   the AI check, and the false alarms. State that the errors are invented, few, planted by us, and
   measured in two runs.
4. Quick start: at most 3 commands, offline. State that it needs no store.
5. How it works: rules, AI check, corrections by Claude. At most five lines each. State that the AI
   check sends texts to Anthropic.
6. Status and limits: a prototype that runs locally, has no login, and has been tested only with
   sample data on a development store. Name the API version and the three most important limits.
7. Related tools: facts only. Do not claim that this project is better or that another tool lacks a
   feature. Check each fact on the tool's own pages.
8. Development: written spec-first with an AI coding agent, with links to the spec and plan.
9. License: MIT.

## Details in docs/

- `docs/evaluation.md`: errors caught, errors missed and false alarms by kind, how they are measured,
  and the results of the corrections. State that the errors were planted, and name the kinds the
  rules cannot detect.
- `docs/store.md`: connecting a store, sync and writing.
  - Requires Shopify Admin API 2027-01 or later. This version adds the `source` field, which
    records whether a translation was automatic or reviewed by a person. Earlier versions store
    every write as MANUAL, so automatic translations could not be told apart.
  - 2027-01 is a release candidate at the time of writing. Say where the version is set in the
    code.
  - App setup: scopes, release, install. "app_not_installed" means the app was created but not
    installed on the store.
  - Writing is off by default. Explain the flag and the allowed store.
- `docs/checks.md`: every check, the AI check, the corrections and every known limit.
- `docs/security.md`: what is protected and how.

## Style

- Professional and plain. Noun headings, sentence case.
- No questions, in headings or in text. No "Why X" or "What is X" headings, no "Features",
  "Overview" or "Key highlights".
- No emoji, no slogans, no em-dashes, no bold inside sentences.
- No marketing words: powerful, seamless, robust, modern, simple, effortless, comprehensive,
  leverage.
- No "not just X, but Y", no lists of three for rhythm, no closing summary.
- Short factual sentences. Prefer a number or an example to an adjective.
- Bullets only for real lists. Otherwise write a paragraph.

## Rules

- Write only what already works. Add a section when its feature is merged.
- Run every command in the README before committing it.
- No absolute paths, real store names or personal data.
