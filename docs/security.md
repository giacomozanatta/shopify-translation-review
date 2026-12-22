# Security

[Back to the README](../README.md)

The review page is for local use only. It has no login, so anyone using this computer can open it
and make decisions.

- Other computers cannot reach it: the server listens only on 127.0.0.1 and refuses requests for
  any host name except 127.0.0.1 and localhost.
- Other websites cannot make decisions through the browser: every form carries a token that changes
  each time the tool starts.
- Product texts cannot run code: their formatting is rebuilt from a fixed list of the page's own
  elements, without links, images or attributes, and their HTML is shown only as plain text. The
  content security policy blocks all scripts and external resources.
- Decisions are written to a store only with `serve --write`. Otherwise they stay on this computer.
  Every decision stays in a local log whose entries are never changed or deleted.
- Product texts leave this computer only when the AI check is run, which sends them to Anthropic. The model gets
  no tools and no store credentials, and its answers can only become warnings, or
  drafts that a person has to approve.
- Only one store can be changed, by the commands that need `--write`. The access token is kept in
  memory, and neither it nor the client secret appears in errors or logs.
