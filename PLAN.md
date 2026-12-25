# Lancet plan

> **Status, 2026-12-25:** the first version (0.1.0) is built. [What changed](#what-changed-while-building)
> lists where it differs from this plan.

A local API client in the spirit of Hoppscotch and Yaak, written in Blood.
No account, no cloud, no telemetry.

## Decisions

| Area | Decision |
|---|---|
| Interface | Native macOS app (`pkg/ui`) plus a `lancet` CLI over the same core |
| HTTP engine | Pure Blood (`pkg/http`, `pkg/tls`), behind our own `Engine` service |
| Storage | One SQLite database, through `pkg/bsqlite` |
| Protocols | HTTP, GraphQL, WebSocket, SSE |
| TLS limits | Accept them, support custom CAs, explain failures clearly |
| Audience | Personal daily driver on macOS arm64 |
| Import | Paste cURL, copy as cURL |
| Automation | Environments, variables and request chaining. No scripts. |

### Not in the first release

gRPC, scripts, assertions, OpenAPI/Postman/Hoppscotch import, sync, HTTP/2,
Linux, signing, installer, updater.

## What we know about Blood 0.0.23

A throwaway probe using `http.Client.Reactor` was run on 2026-12-25.

| Target | Result |
|---|---|
| localhost over IPv4 and IPv6 | Works |
| GitHub, Google, Stripe, npm, httpbin, graphql.org, example.com | Works |
| `tls-v1-2.badssl.com:1012` | Fails: the server rejects the TLS 1.3-only handshake |
| `self-signed.badssl.com` | Fails the same way, so it says nothing about certificate handling |

The rest comes from reading the docs and source, and shapes the design:

| Constraint | What we do |
|---|---|
| TLS 1.3 only, and unaudited | Accept. Name the cause in the error. |
| No skip-verify or client certificates | Custom CAs through our own `std.sys.TlsRoots` layer |
| No CONNECT tunnel | No proxy support in the first release |
| The pooled client is HTTP/1.1 only | HTTP/1.1 first. HTTP/2 exists as a separate socket API. |
| Request bodies are held in memory, and there is no multipart encoder | Write the encoder. Cap file uploads. |
| No timing breakdown in responses | Dial and handshake ourselves, then use `HttpStream.open_fd` / `open_tls` |
| The text editor has no syntax highlighting | We drew our own (see the end) |
| Right-clicks never reach the app | No context menus. Use "..." menus and shortcuts. |
| `bsqlite`'s clock is stopped until set, and foreign keys are off by default | Set both in the one function that opens the database |
| Pre-alpha, with four releases in three days | Pin the toolchain. Upgrade on purpose, never by accident. |

## Architecture

```text
   gui (window)            cli (lancet run)
        \                      /
         +------ app ---------+      use cases: send, resolve, save, history
              /   |   \
          core   net   store
        (pure) (Engine) (Repo)
```

| Package | Holds | Host access |
|---|---|---|
| `core` | Request model, templates, JSON path, cURL parse/print, GraphQL, multipart | none (`caps: []`) |
| `net` | `Engine` service: HTTP, SSE, WebSocket, cookies, redirects, timings | network, clock, random, CA files |
| `store` | `Repo` service: schema, migrations, queries | database file |
| `app` | Use cases that join the three | only through services |
| `gui`, `cli` | Presentation and wiring | provides the live layers |

Rules:

- `core` never does I/O, so most logic is tested without mocks.
- `gui` and `cli` never call `net` or `store` directly.
- `Engine` and `Repo` each get a live layer and an in-memory one for tests.

### Sending a request

1. Load the request, environment and folder defaults from `store`.
2. `core` resolves templates into a final request, or lists every missing variable.
3. `net` resolves DNS, dials, handshakes, sends and streams the response back.
4. Each redirect is its own step, so the UI can show the whole chain.
5. `app` saves the exchange to history with secrets masked.

### Keeping the window responsive

- The UI thread only draws and updates state. Network and database work runs on worker tasks.
- Workers put events on a channel, then signal a file descriptor that the window
  loop watches (`Shell.fd`). No polling.
- Every send has an ID and a cancel token. Late events from a cancelled send are dropped.

### Data model

| Table | Notes |
|---|---|
| `workspace`, `folder`, `request` | Tree with sort order. Folders can hold shared headers and auth. |
| `environment`, `variable` | Secret variables hold a Keychain reference, never the value |
| `exchange` | Resolved request, status, headers, timings, error |
| `body` | Response bytes, capped per response |
| `stream_event` | WebSocket and SSE messages |
| `cookie`, `setting` | Cookie jar per workspace, app preferences |

- Location: `~/Library/Application Support/lancet/lancet.db`, overridable with `--db`.
- WAL mode with short transactions, so the app and CLI can be open together.
- Back up the file before every migration.

### Templates and chaining

- `{{base_url}}` reads a variable. Order: request, folder, environment, workspace.
- `{{response("Login", "$.token")}}` reads the last response of another request.
- An optional third argument sends that request first: `"if_missing"` or `"always"`.
- Circular chains are refused, with the loop shown in the error.
- A preview shows the resolved request before sending, with secrets masked.

### Secrets

Values live in the macOS Keychain through `ui.desktop`. History, logs and "copy as
cURL" mask them unless you ask otherwise. A secret echoed in a response body is
still saved with that response, so history can be turned off per request.

## Milestones

Each one ends with something usable and `blood check`, `blood lint` and `blood test` passing.

### 0. Prove the risky parts

Set up the repo, workspace, pinned toolchain and four small spikes:

- [x] Our own dial gives DNS, connect, TLS and first-byte timings, and a custom CA works against a local TLS 1.3 server
- [x] We control the exact headers sent, including `Host`, `User-Agent` and duplicates
- [x] A 5 MB JSON response scrolls smoothly with highlighting, and a worker can wake and cancel through the window loop
- [x] The app and CLI can both write to one database without lost writes

**Stop and rethink if** the large response view or the timings spike fails.

### 1. Core and CLI

- [x] Request model, variables, templates, cURL parse and print
- [x] `store` with migrations, `net` with HTTP, redirects, cookies and decompression
- [x] Bodies: JSON, text, form, multipart, file
- [x] Auth: none, basic, bearer, API key
- [x] `lancet curl '<command>'` saves a request, `lancet run <request> -e <env>` sends it

**Done when** a pasted cURL command can be saved, run and found in history from the terminal.

### 2. The app

- [x] Sidebar tree, request tabs, URL bar, params/headers/body/auth editors
- [x] Response view: highlighted body, raw, headers, timings, redirects, search, save to file
- [x] Send, cancel, autosave, history
- [x] Shortcuts and a command palette (`pkg/fuzzy`)

**Done when** you can do a normal day's HTTP work without opening another client.

### 3. Environments and chaining

- [x] Environment switcher and editor, with secrets in the Keychain
- [x] `response(...)` in the app and CLI, with loop detection
- [x] Resolved preview, copy as cURL, cookie manager, custom CA setting

**Done when** a login request feeds its token to others with no copying.

### 4. GraphQL and streams

- [x] GraphQL: query and variables editors, introspection, schema browser
- [x] SSE: live event list, reconnect
- [x] WebSocket: connect, send text and binary, message log, close codes

**Done when** all three work against local test servers and one public endpoint each.

### 5. Daily-driver polish

- [x] Clear messages for DNS, refused, timeout, TLS version and certificate failures
- [x] History limits and cleanup, database backup before migrations
- [x] Light and dark themes, keyboard-only use, VoiceOver labels

## Testing

- `core`: unit and property tests. cURL print then parse must return the same request.
- `net`: Blood's own HTTP server on localhost covers slow, chunked, truncated, redirecting and oversized replies.
- `store`: temporary databases, plus a fixture for every past schema version.
- `gui`: headless scene tests (`ui.FakeShell`) for the main flows.
- A small set of real internet hosts, run by hand and never as a gate.

## Risks

| Risk | Response |
|---|---|
| Blood changes under us | Pinned version, thin wrappers around `pkg/*`, one upgrade commit at a time |
| An API you need is TLS 1.2 only | `Engine` can take a second implementation, such as libcurl, without touching the rest |
| `bsqlite` corrupts or refuses a file | Standard SQLite format, backups before migrations, checks with the `sqlite3` tool |
| Keychain prompts after each rebuild of an unsigned binary | Test in milestone 3. A stable local signing identity is the likely fix. |

## Defaults I chose

Say so if you disagree. All are cheap to change before milestone 1.

- `lancet run` exits 0 on any HTTP response, and non-zero on 4xx/5xx only with `--fail`, like cURL.
- History keeps the last 50 responses per request, and 10 MB per body.
- Requests autosave. There is no save button.
- Private and plain `http://` addresses are allowed, since local development is the main use.

## What changed while building

| Planned | Built | Why |
|---|---|---|
| Plain request editor, colours only in responses | One text area of our own (`gui/code.blood`) with colours, undo and search for both | `ui` hands over raw key, pointer and text events, so this was simpler than its multi-line editor |
| `HttpStream` over our own dial | Our own HTTP/1.1 exchange over `http.Tls` | `HttpStream` always writes its own `Host` and knows only fixed methods |
| A `Repo` service with an in-memory layer | Functions over `sql.Db` | `sql.sqlite.Memory` already is that layer |
| No database work on the window's thread | Small reads and writes happen there | They take well under a frame. Sending, layout of big bodies and streams stay on workers. |
| `stream_event` table | Not built | Event stream and WebSocket logs live only as long as the tab |
| A fixture per old schema version | A backup test | There is only one version so far |

Measured on an M-series Mac: scrolling a 5 MB response (500,000 lines) takes about 0.5 ms a frame
before the GPU, in a build without optimisation.

### Not checked

- The app in daily use by hand. It was driven by tests, off screen, and in a real window that was never shown.
- VoiceOver. Controls have labels, but nobody has listened to them.
- Whether macOS asks for permission when the app reads a secret the command saved, or after a rebuild.
- File dialogs, which need someone to click them.
