# Contract: page

The routes below follow the [contract of the check](../../002-ai-check/contracts/http.md).

| Route | Effect |
|-------|--------|
| `POST /ai/fix` | Drafts a correction of one item with warnings and checks the draft, then `303` to the queue with that item first. Only with `serve --ai` |
| `POST /ai/draft` | `action` is `approve`, `edit` (with `value`) or `discard`, with the `draft_id` that was shown. If the draft or the texts changed, nothing is saved and the item is shown again |
