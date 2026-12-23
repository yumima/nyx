# Connectors

A connector reads a source or carries out an effect that Nyx has no connector for. It is one program in
this folder, named in `app.toml` as `./connectors/<file>`.

Nyx takes it from the main branch and runs it sealed: no home folder, an empty environment, one folder to
write in (`/tmp`), and no network. When its `location` is an `https://` address, it can reach that one host and
no other, through the proxy named in `HTTPS_PROXY`. A file ending in `.py` is run with Python. It gets the one secret its source or output names, in the variable
`NYX_SECRET`, and nothing else.

It reads one JSON object from standard input and writes one to standard output:

| Request | Answer |
|---|---|
| `{"do": "read", "location": "...", "since": "<cursor or null>"}` | `{"items": [{"id": "...", "text": "...", "at": "..."}], "cursor": "..."}` |
| `{"do": "act", "location": "...", "id": "<action id>", "content": {...}}` | `{"done": true, "ref": "<where it is>", "undo": {...}}` |
| `{"do": "find", "location": "...", "id": "<action id>", "content": {...}, "since": <when it was started>}` | `{"found": true, "ref": "..."}` or `{"found": false}` |
| `{"do": "undo", "location": "...", "undo": {...}}` | `{"done": true}` |

- `act` must put the action id where `find` can see it later, so an action sent twice happens once.
- `act` may answer `{"done": false, "why": "..."}` when it sent nothing and is certain of it; the item is then refused with that reason.
- Any other answer, a non-zero exit or a timeout counts as unknown. Nyx never repeats an unknown action.
- Everything a connector returns counts as a stranger's text and as private data, whatever it says.
