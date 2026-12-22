# Feature Specification: Translation Review

**Feature Branch**: `001-translation-review`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "Build translation-review: a tool that helps a non-technical
e-commerce content reviewer check AI-made product translations in a Shopify store, putting the
most likely mistakes first."

## User Scenarios & Testing *(mandatory)*

Shopify can already translate a store automatically, but checking the result is still manual,
and nobody can carefully read thousands of texts. This tool runs simple, explainable checks on
every translation and puts the most likely mistakes first, so a reviewer spends their time where
it matters.

### User Story 1 - Review queue sorted by risk (Priority: P1)

The reviewer opens the tool and sees the AI-made translations of product texts, riskiest first.
Each item shows the original text, the translation, the language, the field it belongs to, and
every warning with a plain-language reason (for example "1 kg in the original became 2.2 kg").
Items with no warnings are listed last and say "No warnings found", never "correct".

**Why this priority**: This is the core value: without risk ordering the reviewer is back to
reading everything.

**Independent Test**: Load the sample data and confirm that every labelled error the checks can
detect appears above every item with no warnings, each with its reason.

**Acceptance Scenarios**:

1. **Given** a translation where "2.2 lb" became "2.2 kg", **When** the reviewer opens the
   queue, **Then** the item shows a high-severity quantity warning naming both values.
2. **Given** a translation where "2.2 lb" became "1 kg", **When** the reviewer opens the
   queue, **Then** no quantity warning is shown for it.
3. **Given** a translation with the same quantities as the original in a different order,
   **When** the reviewer opens the queue, **Then** no quantity warning is shown for it.
4. **Given** a translation with no warnings, **When** it is displayed, **Then** it reads
   "No warnings found" and the word "correct" appears nowhere on the page.
5. **Given** store text that contains HTML or script markup, **When** it is displayed,
   **Then** its formatting is shown only with the page's own elements, its source is shown as
   escaped literal text, and neither is interpreted by the page.
6. **Given** a translation that adds a `<script>` tag or a link the original does not have,
   **When** the reviewer opens the queue, **Then** the item shows a high-severity markup warning
   saying what was added and where.
7. **Given** a translation where a `<b>` element moved within the sentence but is still there,
   and `</p>` end tags are left out, **When** the reviewer opens the queue, **Then** no markup
   warning is shown for it.
8. **Given** a description with headings, lists and bold text, **When** the reviewer opens the
   queue, **Then** it is shown formatted, without tags, with the highlights of its warnings; "Show
   HTML" shows its source instead.
9. **Given** a translation with a warning about its HTML, **When** the reviewer opens the queue,
   **Then** that item shows its source from the start.
10. **Given** items with and without warnings, **When** the reviewer opens the queue, **Then** those
    with warnings are open, and each of the others is one closed line that opens to its text and
    buttons.
11. **Given** a store product that is published, **When** the reviewer uses "View in store", **Then**
    the product page opens in the item's language in a new tab. The link is absent for a product
    or language that is not published, and in the offline demo.

---

### User Story 2 - Approve, edit or reject (Priority: P1)

For each item the reviewer chooses approve, edit (changing the text, then saving) or reject.
Approved and edited translations are recorded as human-reviewed. Rejected translations are
removed. By default nothing is written to the store: the decision is saved locally and the history
shows what would have been written. Every decision goes into a log that is never edited,
and any decision can be undone as long as nothing else has changed the text since.

**Why this priority**: Finding the mistake is only useful if the reviewer can act on it in the
same place, and a reviewer who can undo works faster and with less fear.

**Independent Test**: With sample data, approve one item, edit one and reject one; restart the
tool; confirm all three decisions are kept and logged, have left the queue, and that each showed
what would be written; then undo the edit and confirm the previous text and source are back.

**Acceptance Scenarios**:

1. **Given** the default mode, **When** the reviewer approves an item, **Then** the decision is
   saved locally, the item is marked human-reviewed and leaves the queue, and the page names the
   decision in one line with an undo.
2. **Given** the default mode, **When** the reviewer edits and saves an item, **Then** the edited
   text is saved locally as human-reviewed and the history shows what changed.
3. **Given** the reviewer chooses reject, **When** the page asks for confirmation, **Then** it
   warns that automatic translation may add the text again and suggests editing instead.
4. **Given** the default mode, **When** the reviewer confirms a reject, **Then** the page names
   the decision in one line with an undo, and the text is then listed as missing a translation.
5. **Given** the original or the translation changed in the store after the item was displayed,
   **When** the reviewer submits a decision, **Then** nothing is written or recorded, the
   reviewer is told the text changed, and the new version is shown with fresh warnings.
6. **Given** writing is enabled and the target is the allowed store, **When** the reviewer
   approves, edits or rejects, **Then** the store is updated accordingly and the page names
   the decision in one line with an undo.
7. **Given** an edit whose text and source have not changed since, **When** the reviewer undoes
   it, **Then** the previous text and its previous source are restored and the undo is added to
   the log as a new entry.
8. **Given** a decision whose text was changed again afterwards, **When** the reviewer tries to
   undo it, **Then** nothing is changed, the reviewer is told why, and the log is untouched.
9. **Given** writing is enabled and the program stopped after a write started but before its
   outcome was logged, **When** the tool starts again, **Then** the page shows that write as
   unconfirmed so the reviewer can check it in the store, and it cannot be undone.
10. **Given** a local approve, edit or reject, **When** the original or the translation changes in
    the store afterwards, **Then** the item is back in the queue with its current text and
    warnings, and the decision is still in the log.
11. **Given** a translation approved with writing enabled, **When** its original changes in the store,
    **Then** the item is back in the queue with the outdated warning and its origin,
    human-reviewed; approving it again clears the warning and it leaves the queue.
12. **Given** local decisions made in dry run, **When** the tool runs with writing enabled, **Then**
    they hide no item: the queue shows what the store holds.

---

### User Story 3 - Offline demo with sample data (Priority: P1)

A visitor who has just cloned the repository starts the tool with sample data and tries every
feature without a store, an account or a key.

**Why this priority**: The repository is meant to be tried by others; it must also be the
reviewer's safe practice ground.

**Independent Test**: On a machine with no store credentials and no network, follow the README
from a fresh clone and reach the queue in at most 3 commands.

**Acceptance Scenarios**:

1. **Given** a fresh clone and no store configuration, **When** the visitor runs the documented
   commands, **Then** the queue opens with the sample data in at most 3 commands.
2. **Given** the offline demo, **When** the visitor approves, edits or rejects, **Then** the
   decision is saved locally and nothing attempts to contact a store.

---

### User Story 4 - Missing translations (Priority: P2)

The reviewer sees which product texts have no translation in a language, on their own page, "Missing".
Outdated translations need no list of their own, because they are in the queue (FR-017).

**Why this priority**: Gaps are common and easy to fix once visible, but are not the main risk the
tool targets.

**Independent Test**: In the demo, "Missing" lists one text: the Dutch description of the Nordvik Duo
Jacket. Reject a translation and confirm that it is listed too, and undo to confirm that it leaves.

**Acceptance Scenarios**:

1. **Given** a product text with no Dutch translation, **When** the reviewer opens "Missing", **Then**
   the text is one closed line with its product, field and language, which opens to the original.
2. **Given** a product with no translations at all, **When** the reviewer opens "Missing", **Then** its
   title and description are each listed once per language.
3. **Given** the reviewer rejects a translation, **When** they open "Missing", **Then** the text is
   listed, and an undo of the reject takes it off the list and back to the queue.
4. **Given** a language chosen on one page, **When** the reviewer opens the other, **Then** the same
   language is chosen there.
5. **Given** a store where Dutch is not enabled, **When** the reviewer opens "Missing", **Then** no
   Dutch text is listed.
6. **Given** a translation that is empty, **When** the reviewer opens "Missing", **Then** it is not
   listed, because it is in the queue with its warning.
7. **Given** every text has its translations, **When** the reviewer opens "Missing", **Then** the page
   says "Nothing is missing".

---

### User Story 5 - Unknown-origin filter (Priority: P2)

Translations that cannot be identified as AI-made or human-reviewed are kept in their own
filter, checked the same way, so they are neither hidden nor mixed with AI-made ones.

**Why this priority**: Origin is not always known; the reviewer must decide how much to trust
those texts separately.

**Independent Test**: With sample data containing translations of each origin, switch the filter
and confirm each translation appears under exactly one origin.

**Acceptance Scenarios**:

1. **Given** a translation of unknown origin that is not outdated, **When** the reviewer opens the queue, **Then** it
   is not in the default AI-made view and is listed, risk-sorted, under the unknown-origin filter.
2. **Given** a human-reviewed translation that is not outdated, **When** the reviewer opens either filter, **Then** it
   does not appear in the queue.

---

### User Story 6 - Measure the checks (Priority: P2)

A maintainer runs an evaluation against the labelled sample data and gets a report: errors
caught, errors missed and false alarms, with every labelled error listed individually.

**Why this priority**: Without measurement nobody knows whether the checks help, and the known
limits must stay visible.

**Independent Test**: Run the evaluation on the sample data; confirm the swapped-materials and
wrong-meaning errors are listed as missed and the correct conversions and reordering produce no
false alarms.

**Acceptance Scenarios**:

1. **Given** the labelled sample data, **When** the evaluation runs, **Then** every labelled
   error appears once as caught or missed, with counts for caught, missed and false alarms.
2. **Given** a labelled swapped-materials error, **When** the evaluation runs, **Then** it is
   reported as missed.

---

### Edge Cases

- A translation that is empty or only whitespace is reported as empty, not as missing.
- A product title identical to the original (product names are often kept) gets no warning,
  nor does any text that consists only of a protected name; other identical texts do.
- A translation that adds a converted equivalent next to the original value ("1 kg (2.2 lb)")
  is not flagged, because every value has an equivalent in the original.
- A number written as a word ("2 pockets" → "due tasche") is reported as a missing quantity;
  the reviewer decides.
- "1,500" in English and "1.500" in Italian or Dutch are both 1500 by their usual formats: no
  warning.
- "1.500" in English (1.5) translated as "1.500" in Italian (usually 1500) matches only if the
  Italian number is read the English way: it is flagged as an ambiguous number.
- "1.5" in an Italian or Dutch text is not a valid number there, so it has only the other
  reading (1.5).
- "EU 42" translated as "IT 46" is flagged even if the conversion is right: sizes are never
  converted automatically.
- A size letter ("M") and a unit ("2 m") are told apart: a unit always follows a number.
- Quantities inside HTML attributes are ignored; only visible text is compared.
- Markup that cannot be read as tags (for example `<p class="x>`) is reported as malformed, never
  guessed or repaired.
- A tag the structure rules do not name (for example `div` or `img`) gives no warning when added
  or removed.
- An outdated human-reviewed translation keeps its human-reviewed origin until a person reviews
  it; it appears in the queue.
- Writing is requested for a store that is not the allowed store: the write is refused and
  nothing is changed.
- The store cannot be reached or refuses the write: the reviewer is told, and the attempt is
  logged as failed, not as written.
- Undoing a reject restores the removed translation with its previous source, under the same
  condition as any undo.

## Requirements *(mandatory)*

### Functional Requirements

**Scope of texts**

- **FR-001**: The tool MUST review the product title and product description of each product,
  with English as the original language and Italian and Dutch as translation languages.
- **FR-002**: Each translation's origin MUST be the source the store records for it: AI-made,
  human-reviewed or unknown. In dry run, a translation whose latest decision that still counts
  (FR-036) is approve or edit counts as human-reviewed.

**Checks** (each produces a warning with a severity and a plain-language reason)

- **FR-003**: Empty translation (empty or only whitespace) — high.
- **FR-004**: Translation identical to the original — medium; not raised for product titles or
  for texts that consist only of a protected name.
- **FR-005**: Quantity mismatch — high. Quantities are numbers with an optional unit: weight
  (kg, g, lb, oz), length (cm, m, in, ft), temperature (°C, °F), percentages and plain numbers.
  Every quantity in the original MUST have an equivalent in the translation and every quantity
  in the translation MUST have an equivalent in the original. Order does not matter.
- **FR-006**: Two quantities are equivalent when they measure the same thing and their amounts
  differ by at most 2% after conversion (for temperature: at most 1 °C). Percentages and plain
  numbers MUST be equal. "2.2 lb" and "1 kg" are equivalent; "2.2 lb" and "2.2 kg" are not.
- **FR-007**: Each number MUST first be read with the usual format of its text's language: in
  English "." is the decimal mark and "," groups thousands; in Italian and Dutch the reverse.
  "1.5" in English equals "1,5" in Italian or Dutch. A number that is not valid in its language's
  format has only the other reading.
- **FR-008**: Ambiguous number — medium. Raised when two quantities match only if one of them is
  read with the other language's format. If they match with the usual readings there is no
  warning; if they match with neither, it is a quantity mismatch (FR-005).
- **FR-009**: Size changed — high. Letter sizes (XXS to 3XL) and sizes with a system label (US,
  UK, EU, IT) MUST appear unchanged in the translation, and none may be added. Size systems are
  never converted.
- **FR-010**: Protected name altered — high. Each brand or product name from the protected-name
  list that appears in the original MUST appear unchanged in the translation. For the offline demo
  the list is part of the sample data. For a store it is read from `protected-names.txt` in the
  project folder: one name per line, ignoring empty lines and lines that start with `#`. The
  project includes this file with the names of the sample products. Without the file the tool
  still works, and says once at the start that names are not checked.
- **FR-011**: HTML structure. The tag structure of the two texts is compared, ignoring the text
  itself. Markup is read without repairing it. Each warning says what changed and where, in plain
  words (for example "A line break is missing after the first paragraph").
  - High: a `script` element, an event attribute (`on…`) or a link added; a link target changed;
    a malformed tag; a tag left open whose end tag is required.
  - Medium: a block element (`p`, `li`, `ul`, `ol`, `h1` to `h6`, `table`) missing or added.
  - Low: a line break (`br`) missing or added; inline formatting (`b`, `strong`, `em`, `i`,
    `span`) missing or added.
  - No warning: inline formatting that moved but is still there; optional end tags (`</p>`,
    `</li>`) left out.
  - High: a placeholder of the form `{{ … }}` or `{ … }` from the original missing or changed, or
    one added.
- **FR-012**: Unusual length — low. Raised when the translation's visible text is shorter than
  half or longer than twice the original's, for originals of at least 20 characters.
- **FR-013**: Outdated — high. Raised when the original changed after the translation was made.

**Queue**

- **FR-014**: The queue MUST list translations in risk order: highest warning severity first,
  then number of warnings, then a fixed order (product, field, language), with no-warning items
  last.
- **FR-015**: Each item MUST show original, translation, language, field and every warning with
  its reason. Original and translation are shown side by side with the differences the warnings
  point at highlighted. Items with warnings are open; each item without warnings is one closed line.
  Approve is the main button, followed by edit and reject. Each risk level is shown in words as well as colour, never by colour
  alone; keyboard focus is always visible. Each item names both languages ("English → Italian"), and
  the queue can be limited to one translation language and to chosen risk levels: an item
  is listed under the level of each of its warnings.
- **FR-016**: The page MUST NEVER describe a translation as correct; an item without warnings
  reads "No warnings found". The list of items to review MUST carry one notice: "Automatic checks can
  miss errors. Read before approving." What the checks cannot detect is explained in the README.
- **FR-017**: The queue MUST show AI-made translations, and outdated translations of every origin
  with the outdated warning and their origin. It MUST offer an unknown-origin filter.
  Human-reviewed translations that are not outdated MUST NOT appear in the queue.
- **FR-018**: A separate page, "Missing", MUST list each product text that has no translation in a
  language enabled in the store, in the order product, field, language. Each is a closed line with the
  columns of the queue that apply (FR-015), and opens to the original, with its HTML on demand
  (FR-027). It has the language filter of the queue, with the number of missing texts per language, and
  the link of FR-040. It has no warnings, no risk filter and no decisions. A text that is empty in the
  original is not missing.

**Decisions**

- **FR-019**: Only a person, through an explicit action in the review page, can approve, edit or
  reject a translation. Nothing in the tool decides automatically.
- **FR-020**: Approve and edit MUST record the translation as human-reviewed; reject MUST remove
  the translation, after which the text counts as missing. Approving or editing an outdated
  translation records it against the current original, so it is no longer outdated.
- **FR-021**: Before a reject is confirmed, the page MUST warn that automatic translation may add
  the text again, and suggest editing instead.
- **FR-022**: Every decision MUST be added to a local log, kept across restarts, with the product
  text, language, action, previous and new value, source before and after, a digest of the
  original the reviewer saw, and date. Entries
  MUST NEVER be edited or deleted. In dry run the decision is logged as a local decision. When
  writing, a "started" entry MUST be logged before the store write and a "written" or "failed"
  entry after it. On startup the page MUST show every "started" entry that has no outcome, so the
  reviewer can check it in the store.
- **FR-023**: The reviewer MUST be able to undo a decision logged as "written", or, in dry run, as
  a local decision. An undo restores the previous text and its previous source, and is logged
  like any decision. It MUST be refused, with the reason shown, if the original, the translation or
  its source has changed since the decision. The store marks every write as up to date, so the tool
  MUST remember that an undo brought back an outdated translation, and keep it in the queue as
  outdated until it is decided again or changes in the store.
- **FR-024**: Before any decision or undo is recorded, the tool MUST compare the store's current
  original and translation with what was shown; if either changed, nothing is written or
  recorded, the reviewer is told, and the new version is shown with fresh warnings.
- **FR-036**: A local decision counts only for the exact original and translation, source included,
  that the reviewer saw. If either changes in the store, the item MUST return to the queue with its
  current text and warnings, and the decision stays in the log. A new translation that the store
  records as human-reviewed is listed only if it is outdated, like any other (FR-017). A decision logged before the digest
  of the original was recorded does not count, because a change of its original cannot be ruled out.
- **FR-037**: Decisions made in dry run MUST NOT hide items or change what is shown when the tool
  runs with writing enabled.

- **FR-038**: With a store, the page MUST have a button that reads the whole store again at once and
  then shows the same view and filters. It changes nothing in the store or the log. The offline demo
  has no such button.

- **FR-039**: The history MUST list each decision on one line: action, product, language, field, local
  time, status and, where possible, undo. Its details are shown on demand: only what changed for a
  changed text, otherwise the text itself.
- **FR-040**: For a product published in the store, each item MUST link to the product page in the
  item's language, in a new tab. The link is left out when the product or the language is not
  published, and in the offline demo.

**Store safety**

- **FR-025**: By default (dry run) the tool MUST NOT write to any store. Every page MUST show, as a
  badge next to the store's name, whether the tool runs as a demo, in test mode (dry run) or live. After each
  decision the page names it in one line with its undo, without repeating the text; the history
  shows the text that was, or would have been, written.
- **FR-026**: Writing MUST require an explicit flag and MUST be refused unless the target store is
  the single allowed store in the configuration.
- **FR-027**: All store content MUST be treated as untrusted and shown only as escaped text.
  Descriptions are shown formatted with a fixed list of elements that the tool creates itself:
  paragraphs, headings, lists, tables, line breaks, bold and italic. No attribute, script, style,
  image or link from the store may reach them. The source of each description MUST be available as
  escaped text, and is shown first when a warning is about the HTML.
- **FR-028**: The review page MUST be reachable only from the computer running it.

**Sample data and evaluation**

- **FR-029**: The tool MUST include sample data: 10 fictional clothing products in English, with
  descriptions as long and structured as on a real product page, with Italian and Dutch translations, a protected-name list, and labels for every deliberate error.
  About a third of the products MUST contain deliberate errors, including: wrong unit conversions;
  correct conversions; a correct translation with quantities in a different order; swapped
  materials; one wrong meaning; one HTML structure change at each level (high, medium, low); one
  moved `<b>` that must not be flagged; one harmless added link and one harmless added `<script>`
  tag. It MUST also include at least one missing, one outdated, and one unknown-origin
  translation. Translations are AI-made unless stated otherwise.
- **FR-030**: The tool MUST run entirely offline on the sample data, with no store, key or
  network.
- **FR-031**: A maintainer MUST be able to load the sample data into the allowed development
  store, with each translation's source as in the sample, subject to FR-025 and FR-026.
- **FR-032**: The evaluation MUST report every labelled error as caught (a warning of the
  labelled kind on that translation) or missed, and every warning on a translation without that
  label as a false alarm, with totals for each.

**Security**

- **FR-033**: The review page MUST send a strict Content Security Policy that allows no scripts,
  no inline styles and no external resources, only one stylesheet served by the tool itself, and
  it MUST work under it.
- **FR-034**: Access tokens, client secrets and request headers MUST NEVER appear in error
  messages, pages or logs.
- **FR-035**: The tool MUST use only three store permissions: write products, write translations
  and read locales. It MUST stop with an explanation if the store grants it any other.

### Key Entities

- **Product text**: one field (title or description) of one product, in the original language,
  with a fingerprint of its current content.
- **Translation**: the text of a product text in one language, with its origin and when it was
  made; may be missing or empty.
- **Warning**: a check result on a translation: kind, severity and plain-language reason.
- **Log entry**: one approve, edit, reject or undo on one translation, with previous and new
  value, source before and after, a digest of the original, and date; marked as a local decision, or as a write started,
  written or failed. Never changed once added.
- **Protected name**: a brand or product name that must not change in translation.
- **Error label**: in the sample data, the expected error kind on a translation, used by the
  evaluation.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A reviewer opens the tool and records a decision on the riskiest item in under 30
  seconds.
- **SC-002**: A visitor starts the offline demo from a fresh clone with at most 3 commands.
- **SC-003**: 100% of labelled errors in the sample data appear in the evaluation report as
  caught or missed; none is omitted.
- **SC-004**: 0 correct conversions or reorderings in the sample data are flagged.
- **SC-005**: In the default mode, 0 changes reach any store.
- **SC-006**: The word "correct" never appears as a verdict on any translation.
- **SC-007**: 100% of decisions and undos appear in the log, no log entry ever changes after it
  is added, and every store write has a "started" entry before it.
- **SC-008**: 0 occurrences of a token, secret or request header in any error, page or log
  produced by the test suite.

## Assumptions

- Product texts in scope are titles and descriptions; variants, options, SEO fields, collections
  and other resources are out of scope for this version.
- Only English originals and Italian and Dutch translations are supported; other languages in a
  store are not loaded.
- The 2% and 1 °C tolerances, the length bounds (half to twice, from 20 characters) and the
  severities are starting values, checked against the sample data by the evaluation.
- The store records a source for each translation (made by software, by a person, or unknown),
  readable and writable by the tool, in the Shopify Admin API 2027-01 release candidate. The
  project owner confirmed the values on the development store; planning also confirms them with
  a write and read-back. How the store marks a translation as outdated is also confirmed there.
  If the store cannot express either, the spec is amended rather than worked around.
- There is a single reviewer on a single computer; no login, no multiple users.
- Delivery: all P1 and P2 stories are in scope and the one-day target stands. The plan splits the
  work into the smallest useful pull requests, each leaving the project working and publishable
  as it is.
- Out of scope: translating texts, understanding meaning or what a quantity refers to ("80% wool,
  20% cotton" → "20% lana, 80% cotone" is not detected), editing the theme, reporting missing
  theme texts (see IDEAS.md), a full history of store texts, changes made outside this tool,
  deployment, visual design beyond one small stylesheet.
