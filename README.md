# AVEVA MES MCP Server

An [MCP](https://modelcontextprotocol.io) server that exposes the **AVEVA MES Web API V3**
(a REST/JSON API) as tools an LLM can call: browse the ~260 available operations, look up
the exact parameters and request/response schema for one, then call it against a live
MES instance.

## Why the Web API, not the Stateless/Stateful API

AVEVA MES ships three APIs. The Stateless and Stateful APIs are .NET class libraries
(`aaMES.dll`, `Fact.Common.dll`) that must be registered in the GAC and run on a machine
with the MES Client Framework installed and a Middleware Proxy configured locally — not
something an MCP server can call over the network. The **Web API V3** is a proper
REST/JSON HTTP API served directly by the MES middleware, reachable from anywhere with
network access and a set of AIM (AVEVA Identity Manager) credentials. That's what this
server wraps.

## How it works

Rather than hand-writing ~260 individual tool schemas (one per Web API operation), the
server exposes 5 generic tools backed by a local reference dataset parsed from AVEVA's
own `MES Web API V3 Reference.chm`:

- `list_resources` — the resource groups (Entity, Jobs, Production, Sample, ...)
- `list_endpoints` — search/filter the ~260 operations by name, method, or resource
- `describe_endpoint` — full docs for one operation: method, URL, parameters, and the
  field-level schema of its request/response body
- `describe_model` — look up a named request/response model's fields directly
- `call_endpoint` — actually call the operation against your live MES instance

This lets an LLM discover and call any MES Web API V3 operation without the server
needing a hardcoded tool per endpoint.

## Setup

### 1. Generate the local API reference

That CHM file is AVEVA's copyrighted documentation, so it isn't included in this repo.
It ships in the `Docs` folder of any MES installation image (inside
`MES Web API V1 - V3 Reference.zip`). Point the extraction script at your own copy
(Windows only, uses the built-in `hh.exe` HTML Help decompiler):

```powershell
cd server
python scripts/extract_webapi_reference.py "C:\path\to\MES Web API V3 Reference.chm"
```

This writes `server/src/mes_mcp/reference_data/mes_webapi_v3_reference.json`, which the
server reads at runtime. `hh.exe -decompile` is known to be flaky (it reports no errors
back to the caller) — the script retries automatically, but if it still fails, decompile
manually and point the script at the result instead:

```powershell
hh.exe -decompile out_folder "C:\path\to\MES Web API V3 Reference.chm"
python scripts/extract_webapi_reference.py --extracted-dir out_folder
```

### 2. Install the server

```powershell
cd server
python -m venv .venv
.venv\Scripts\pip install -e .
```

### 3. Configure your MES connection

```powershell
copy .env.example .env
```

Fill in `server/.env`:

| Variable | Description |
|---|---|
| `MES_BASE_URL` | e.g. `https://your-mes-server/mesmw` (no `/api/v3` suffix) |
| `MES_AIM_SERVER` | hostname of the System Management Server running AIM |
| `MES_CLIENT_ID` / `MES_CLIENT_SECRET` | from `RegisterAIMServiceClient.ps1` (in `\InstallFiles\CD-MES\AIMRegistration` on the SMS node) |
| `MES_VERIFY_SSL` | `false` to skip TLS verification for self-signed certs |
| `MES_DEFAULT_TZ_ID` | optional default Microsoft time zone ID for datetime params |

### 4. Run it

```powershell
.venv\Scripts\mes-mcp
```

Or point an MCP client (Claude Desktop, Claude Code, etc.) at it directly, e.g. in
`claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "aveva-mes": {
      "command": "C:\\path\\to\\server\\.venv\\Scripts\\mes-mcp.exe"
    }
  }
}
```

## Repository layout

```
server/
  scripts/extract_webapi_reference.py   # CHM -> JSON reference generator (run once)
  src/mes_mcp/
    server.py       # MCP tool definitions
    auth.py          # AIM OAuth2 client_credentials token client
    client.py        # authenticated HTTP client for the Web API
    reference.py      # loads/searches the generated reference JSON
    config.py         # env var loading
    reference_data/   # generated JSON lives here (gitignored)
```
