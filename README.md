# Lancet

A local API client in the spirit of Hoppscotch and Yaak: a native macOS app and a
command, written in [Blood](https://github.com/anomalyco/blood). No account, no
cloud, no telemetry. Everything is in one SQLite file on your Mac.

![Lancet showing a GitHub API request and its JSON response](docs/screenshot.png)

## Build and run

Needs Blood 0.0.23 and Xcode's command line tools.

```sh
tools/build.sh
open build/Lancet.app
build/lancet --help
```

## What it does

- HTTP, GraphQL (with a schema browser), server-sent events and WebSockets
- Paste a `curl` command into the address bar to import it; copy any request back as `curl`
- Environments and variables, with secrets in the macOS Keychain
- Request chaining: use one response in another request
- Folders that share headers, auth and variables
- History with timings, redirects and exactly what was sent
- Cookies, custom certificate authorities, light and dark themes

The app saves as you type. There is no save button.

## Variables and chaining

| Write | To get |
|---|---|
| `{{base_url}}` | A variable: the request's own, then its folders', the environment's, the workspace's |
| `{{response("Login", "$.token")}}` | A value from the last successful response of the request called Login |
| `{{response("Login", "$.token", "if_missing")}}` | The same, sending Login first if it has no response yet |
| `{{response("Login", "$.token", "always")}}` | The same, sending Login every time |

The second part can also be `header.<name>`, `status` or `body`. Write `\{{` for a literal `{{`.

## The command

```sh
lancet curl "curl -X POST '{{base}}/login' -d 'user=ada'" -n Login
lancet set base http://localhost:3000 -e Local
echo "$TOKEN" | lancet set token - --secret
lancet run Login -e Local
lancet show Login            # as curl, secrets hidden
lancet history
```

`run` prints the body and exits 0 on any answer. With `--fail` it exits 22 on a status of 400
or more, like curl. The app and the command share one database and can run at the same time.

## Shortcuts

| Keys | Do |
|---|---|
| ⌘↩ | Send, or stop |
| ⌘K | Find a request or command |
| ⌘N, ⌘W | New request, close tab |
| ⌘L, ⌘F | Go to the address, search the response |
| ⌘E, ⌘, | Environments, settings |
| ⌘P, ⇧⌘C, ⇧⌘V | Preview, copy as curl, paste curl |
| ⌘1 to ⌘9, ⌃⇥ | Switch tabs |

## Limits

- TLS 1.3 only, through Blood's own TLS, which is new and unaudited. Servers limited to
  TLS 1.2 can't be reached.
- HTTP/1.1 only. No proxies, client certificates or way to skip certificate checks.
- Request bodies and uploads are held in memory. Responses are kept up to 10 MB.
- Event stream and WebSocket logs aren't saved to history.
- A secret a server echoes back is saved with that response. Turn off history for such a
  request in its Options.

## Working on it

```sh
blood test                          # everything
python3 tools/testserver.py         # a local server with every kind of reply
blood run gui.rehearsal.main -- <empty folder>   # drives the app off screen, saves pictures
```

| Package | Holds |
|---|---|
| `core` | Requests, templates, curl, JSON paths, GraphQL. No I/O. |
| `net` | The HTTP, event stream and WebSocket engine |
| `store` | The database |
| `app` | Sending, chaining, secrets: what both front ends share |
| `cli`, `gui` | The command and the app |

[PLAN.md](PLAN.md) has the reasons behind the design.
