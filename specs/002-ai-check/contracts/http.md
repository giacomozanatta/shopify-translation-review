# Contract: page

Everything in the [existing contract](../../001-translation-review/contracts/http.md) still applies: the CSRF
token, the security headers, escaped text, no JavaScript. The routes below exist only with `serve --ai`.

| Route | Effect |
|-------|--------|
| `POST /ai/check` | Checks one item, waits up to 60 seconds, then `303` to the queue with that item first and open. Fields as in `POST /decisions`, without `action` and `value` |
| `GET /ai/run` | Before a run: how many calls the current filters give, and "Start". During one: progress, reloaded every 3 seconds, and "Stop". After it: how many were checked, failed and left |
| `POST /ai/run` | Starts a run for the current filters, `303` to `GET /ai/run`. If one is running, nothing new starts |
| `POST /ai/stop` | No new call starts. `303` to `GET /ai/run` |

On the page:

- Each item has "Check with Claude" after Approve, Edit and Reject, and the toolbar has "Check all".
- A result shows "AI check", its warnings or "nothing found", the model, the version and the date.
- Without a result: "AI check not run", and the reason if it failed.
- During a run every page has one line: "Checking 12 of 34", with a link to the progress and "Stop".
- Next to both buttons: "Sends the text to Anthropic".
