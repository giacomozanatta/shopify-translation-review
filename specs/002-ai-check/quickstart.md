# Quickstart: validate the meaning check

Needs Claude Code, signed in. Steps 1 and 4 work without it.

1. **Tests**: `scripts/check.sh` passes with no call to a model, and `evaluate` prints the same as before.
2. **Evaluation**: `uv run translation-review evaluate --ai`. Compare with SC-001 and SC-002, and copy the
   numbers to the README.
3. **Store**: `uv run --env-file .env translation-review ai-check`, then again: the second run makes 0 calls.
   Start `serve --ai`: the item with swapped materials has a high warning marked "AI check".
4. **Demo**: `uv run translation-review demo` shows the recorded results with their date, without a network.
5. **One item**: use "Check with Claude". The result appears within 60 seconds, and another tab works in the
   meantime.
6. **Many**: use "Check all", confirm, approve an item in another tab, then stop. The finished results are
   kept, and "Check all" counts only the rest.
7. **Failure**: start `serve --ai` with `claude` not on the path. "Check with Claude" says "AI check not run"
   and why, and decisions still work.
