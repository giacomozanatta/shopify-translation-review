# Translation Review Constitution

## Core Principles

### I. Publishing Safety (NON-NEGOTIABLE)

This repository is public. Everything committed, at any point in history, is published.

- A `.gitignore` MUST exist before any other file is committed, and MUST exclude `.env`
  files, local data, logs and editor or OS artefacts.
- Secrets (tokens, passwords, API keys, `.env` files) MUST NEVER be committed. The only
  committed environment file is `.env.example`, and it contains fake values only.
- Code, docs, specs, tests, fixtures, logs and screenshots MUST NOT contain absolute paths,
  usernames, email addresses, machine names or real store domains. Use relative paths and
  `example-store.myshopify.com`.
- All products, brands and people MUST be fictional. Nothing may refer to an employer, a
  client or a job application.
- Before the repository is published, and before each push that makes it public, the working
  tree and the full git history MUST be scanned for secrets and personal data, and every hit
  resolved.

Rationale: a leak in a public repository cannot be fully undone; history rewrites do not reach
clones, forks or caches.

### II. Store Safety (NON-NEGOTIABLE)

- Every operation that could change a store MUST run as a dry run by default and report what
  it would change.
- Writing MUST require an explicit flag, and MUST be refused unless the target store matches
  the single allowed store configured for the app.
- All store content MUST be treated as untrusted input and escaped wherever it is displayed.
  Store markup MUST NEVER be sent to the browser as markup. A preview MAY show formatting only
  with elements that the app creates itself from a fixed list, with no attribute taken from the
  store and with the text inside them escaped.
- Only a human can approve a translation. No code path may mark a translation as approved,
  or publish it, without an explicit action by a person in the review interface.
- The app has no login, so its server MUST listen only on the loopback interface and MUST
  NOT be reachable from any other machine.

Rationale: the app touches live merchant content; a wrong write or an exposed unauthenticated
interface does real damage, while a dry run costs nothing.

### III. Reviewable, Hand-Crafted Code

- Code MUST read as if a careful engineer wrote it by hand: small modules, short functions,
  clear names and complete type hints.
- Code, tests, comments and identifiers MUST NOT reference specs, requirements, tasks, phases
  or coding agents. Traceability lives in the spec files only.
- Comments explain why, never what. No banners, commented-out code, emoji, TODOs, or
  docstrings that merely restate the function name.
- Errors are handled where something useful can be done with them. An exception MUST NEVER
  be swallowed, and no silent fallback may hide a failure.

Rationale: every change is reviewed by a person in a short sitting; code that explains itself
and fails loudly is the only code that can be reviewed that way.

### IV. Test-First

- Tests MUST be written before the implementation, derived from the acceptance criteria, and
  seen to fail first.
- Tests MUST NOT use the network, a real store or a real key.
- Test names MUST describe behaviour. A test that would still pass with the feature broken
  MUST be fixed or removed.

Rationale: tests written from the acceptance criteria prove the feature, not the
implementation, and offline tests are safe to run anywhere, including in public CI.

### V. Simplicity and Scope

- No speculative abstractions, unused options, dead code or duplicated helpers.
- Each step MUST be finishable in one day. When in doubt, leave it out.

Rationale: the smallest thing that meets the acceptance criteria is the easiest to review,
test and keep safe.

## Dependencies and External APIs

- Dependencies are kept few. Every dependency MUST be justified in the plan, stating why the
  standard library or existing code is not enough.
- External APIs MUST NOT be guessed. Their use MUST be checked against the official
  documentation, and the plan or spec MUST link the pages relied on.

## Development Workflow

- One branch and one pull request per step, each small enough to review in 20 minutes.
- Nothing is merged, and the next step is not started, until the owner has reviewed the
  pull request.
- One logical change per commit, with a short imperative message.
- If the spec is wrong, work stops and a spec change is proposed. No workarounds.
- Nothing is claimed to work without having been run. Pull requests state what was run and
  its result.

## Governance

- This constitution overrides any other practice in this repository. Every plan MUST pass the
  Constitution Check against it, and every pull request review MUST verify compliance.
- Any deviation MUST be justified in the plan's complexity tracking and approved by the owner
  before implementation.
- Amendments are made by pull request, reviewed by the owner, and MUST update the version and
  the Last Amended date.
- Versioning follows semantic versioning: MAJOR for removing or redefining a principle, MINOR
  for adding a principle or section or materially expanding guidance, PATCH for clarifications
  and wording.

**Version**: 1.1.0 | **Ratified**: 2026-12-22 | **Last Amended**: 2026-12-22
