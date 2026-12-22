# README guide

Follow these rules every time the README is touched. The Style section also applies to pull
request descriptions and commit messages.

## Principle

Follow Barbara Minto's Pyramid Principle.

- Start with the answer: the first sentence is the top of the pyramid, and everything below
  supports or explains it.
- Every section answers the question that the one above raises in the reader's mind: what it
  does, then whether it is needed, whether it works, how to run it, how it is built.
- Apply it inside each section too: the main point first, then the reasons or details. The first
  sentence of each paragraph carries its point.
- Ideas in the same group are of the same kind and in a logical order.
- Each section must make sense to someone who stops reading right after it.
- Test: reading only the first sentence of each section must give a correct summary of the
  project. If it does not, rewrite.
- Do not mention the Pyramid Principle in the README itself.

## Sections, in order

1. One sentence: what it does and for whom. The project owner will rewrite it by hand: leave
   their version untouched afterwards.
2. Status: "This is a prototype. It runs locally, has no login, and has been tested only with
   sample data." Once the store is supported, add "on a development store".
3. Demo video or screenshot.
4. Background: at most four short sentences, in the order situation, complication, answer.
   Shopify translates automatically; some results are wrong and nobody can read them all; this
   tool ranks them by risk.
5. Evaluation: errors caught, errors missed, false alarms. State that the errors were planted,
   and name the kinds it cannot detect.
6. Quick start: at most 3 commands, offline. State that it needs no store.
7. Connecting a store:
   - Requires Shopify Admin API 2027-01 or later. This version adds the `source` field, which
     records whether a translation was automatic or reviewed by a person. Earlier versions store
     every write as MANUAL, so automatic translations could not be told apart.
   - 2027-01 is a release candidate at the time of writing. Say where the version is set in the
     code.
   - App setup: scopes, release, install. "app_not_installed" means the app was created but not
     installed on the store.
   - Writing is off by default. Explain the flag and the allowed store.
8. Checks.
9. Security.
10. Known limits.
11. Development: written spec-first with an AI coding agent, with links to the spec and plan.
12. License: MIT.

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
