# Lancet design

A local API client for macOS, written in Blood.
No account, no cloud, no telemetry.

This is how version 0.1.0 is built and why. The [README](README.md) covers using it.

## Decisions

| Area | Decision |
|---|---|
| Interface | Native macOS app (`pkg/ui`) plus a `lancet` command over the same core |
| HTTP engine | Pure Blood: our own HTTP/1.1 exchange over `http.Tls`, behind our own `Engine` service |
| Storage | One SQLite database, through `pkg/sql` and `sql.sqlite` |
| Protocols | HTTP, GraphQL, WebSocket, server-sent events (SSE) |
| TLS limits | Accept them, support custom certificate authorities, explain failures clearly |
| Audience | Personal daily driver on macOS arm64 |
| Import | Paste cURL, copy as cURL |
| Automation | Environments, variables and request chaining. No scripts. |

### Not in this version

gRPC, scripts, assertions, OpenAPI/Postman/Hoppscotch import, sync, HTTP/2, proxies,
Linux, a signing identity, installer, updater.

### Defaults

- `lancet run` exits 0 on any HTTP response, and with `--fail` exits 22 on 400 or more, like cURL.
- History keeps the last 50 responses per request, and up to 10 MB per body.
- Requests autosave. There is no save button.
- Private and plain `http://` addresses are allowed, since local development is the main use.

## What Blood 0.0.23 shapes

| Constraint | What we do |
|---|---|
| TLS 1.3 only, and unaudited | Accept. Name the cause in the error. |
| No skip-verify or client certificates | Custom authorities through our own `std.sys.TlsRoots` layer, `net.ExtraRoots` |
| No CONNECT tunnel | No proxy support |
| The pooled client is HTTP/1.1 only | HTTP/1.1 only. HTTP/2 exists as a separate socket API. |
| `HttpStream` always writes its own `Host`, knows only fixed methods and gives no timings | Dial, handshake and speak HTTP/1.1 ourselves |
| Request bodies are held in memory, and there is no multipart encoder | Our own encoder in `core` |
| The multi-line text editor has no syntax highlighting | One text area of our own (`gui/code.blood`) for requests and responses, with colours, undo and search |
| Right-clicks never reach the app | No context menus. Use "..." menus and shortcuts. |
| `http.Tls` can't be shared between workers | Each send gets its own |
| The Keychain can't be read from worker threads | The window's thread reads secrets and hands them over with each job (`app.HeldSecrets`) |
| Pre-alpha and changing quickly | Pin the toolchain in `workspace.blood`. Upgrade on purpose, never by accident. |

## Architecture

```text
   gui (window)          cli (lancet)
        \                   /
         +------ app ------+      use cases: prepare, send, chain, mask, save
              /   |   \
          core   net   store
        (pure) (Engine) (SQL)
```

| Package | Holds | Host access |
|---|---|---|
| `core` | Request model, templates, JSON path, cURL parse/print, GraphQL, multipart | none (`caps: []`) |
| `net` | `Engine` service: HTTP, SSE, WebSocket, redirects, timings, custom authorities | network, clock, random, CA files |
| `store` | Schema, migrations and queries, as functions over `sql.Db` | database file |
| `app` | Use cases that join the three, plus secrets | what `net` and `store` need, and the Keychain |
| `gui`, `cli` | Presentation and wiring | provide the live layers |

Rules:

- `core` never does I/O, so most logic is tested without mocks.
- Every request is resolved by `app.prepare`, so variables, chaining and masking work the same everywhere.
- `gui` and `cli` read and write saved items through `store` directly. There is no layer in between to keep in step.
- `net.Engine` is a service, so tests can swap in one that never touches the network.
  The database needs no such wrapper, since `sql.Db` already is a service.

### Sending a request

1. Load the request, its folders and the environment from `store`.
2. `core` resolves templates into a final request, or lists every missing variable.
3. `net` resolves DNS, dials, handshakes, sends and reads the response.
4. Each redirect is its own step, so the UI can show the whole chain.
5. `app` saves the exchange to history with secrets masked.

### Keeping the window responsive

- Sends, streams and the layout of big bodies run on 16 worker tasks.
- Small database reads and writes happen on the window's thread. They take well under a frame.
- Workers put news on a channel, then signal a file descriptor that the window
  loop watches (`Shell.fd`). No polling.
- Every job has a ticket and a cancel token. News for a ticket no tab is waiting on is dropped.

Scrolling a 5 MB response (500,000 lines) takes about 0.5 ms a frame before the GPU,
measured on an M-series Mac in a build without optimisation.

### Data model

| Table | Notes |
|---|---|
| `workspace`, `folder`, `request` | Tree with sort order. Folders can hold shared headers, auth and variables. |
| `environment`, `variable` | Secret variables hold a Keychain account name, never the value |
| `exchange` | Status, timing, size, any error, and the resolved request with secrets masked |
| `body` | Response bytes, capped per response |
| `cookie`, `setting` | Cookie jar per workspace, app preferences |

- Location: `~/Library/Application Support/lancet/lancet.db`, overridable with `--db`.
- Added certificate authorities sit next to it, in `lancet.db.ca.pem`.
- WAL mode with short transactions, so the app and command can be open together.
- The file is copied to `lancet.db.backup` before a migration changes it.
- Event stream and WebSocket messages aren't stored. They last as long as the tab.

### Templates and chaining

- `{{base_url}}` reads a variable. Order: request, folders (nearest first), environment, workspace.
- `{{response("Login", "$.token")}}` reads the last successful response of another request.
- An optional third argument sends that request first: `"if_missing"` or `"always"`.
- Circular chains are refused, with the loop shown in the error.
- A preview shows the resolved request before sending, with secrets masked.

### Secrets

Values live in the macOS Keychain through `ui.desktop`. History and "copy as cURL"
mask them unless you ask otherwise. A secret echoed in a response body is
still saved with that response, so history can be turned off per request.

## Testing

- `core`: unit and property tests. cURL print then parse must return the same request.
- `net`: servers on localhost cover slow, truncated, redirecting, oversized and TLS replies.
- `store`: a database per test. Each new schema version should add a fixture of the one before it.
- `gui`: scene tests without a window for the main flows, plus `gui.rehearsal`, which drives
  the whole app off screen and saves pictures to look at.
- A small set of real internet hosts, run by hand and never as a gate.

### Not checked yet

- VoiceOver. Controls have labels, but nobody has listened to them.
- Whether macOS asks for permission when the app reads a secret the command saved, or after a rebuild.
- File dialogs, which need someone to click them.

## Risks

| Risk | Response |
|---|---|
| Blood changes under us | Pinned version, thin wrappers around `pkg/*`, one upgrade commit at a time |
| An API you need is TLS 1.2 only | `Engine` can take a second implementation, such as libcurl, without touching the rest |
| The database is corrupted or refused | Standard SQLite format, backups before migrations, checks with the `sqlite3` tool |
| Keychain prompts after each rebuild, since builds are only signed ad hoc | A stable local signing identity is the likely fix |
