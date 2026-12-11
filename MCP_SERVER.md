# openSDV MCP server

`opensdv/mcp_server.py` exposes a set of openSDV platform actions as [Model Context Protocol](https://modelcontextprotocol.io)
tools, so an AI client (Claude Desktop, Claude Code, or any MCP-compatible client) can drive the platform from natural-language requests.

It is a separate process and a plain HTTP client of the running platform REST API, the same way `opensdv/testkit.py` is.
It does not import the Flask app. Start the platform first (`python3 -m opensdv serve`), then the MCP client starts the server.

## Transport

stdio. The MCP client spawns `python3 -m opensdv.mcp_server` as a subprocess and talks JSON-RPC over its stdin/stdout.
This is how the `mcp` SDK's `FastMCP.run(transport="stdio")` works, and it fits a tool the client launches locally.
There is no network listener. HTTP/SSE transport is not implemented.

## Requirements

- `pip install -r requirements-opensdv.txt` (includes `mcp>=1.30,<2`). The server uses the v1 `FastMCP` API.
- A running openSDV platform, reachable at `OPENSDV_URL` (default `http://127.0.0.1:9000`).

## Configuration

| Variable | Meaning |
|---|---|
| `OPENSDV_URL` | Base URL of the running platform. Default `http://127.0.0.1:9000`. |
| `OPENSDV_MCP_TOKEN` | Bearer token of an openSDV user, sent as `Authorization: Bearer ...` on every request. Get one with `POST /api/v1/login`. |

Roles: most write tools need the `tester` role; `save_project` and `load_saved_project` need `admin`. Read tools are open
on the platform as it stands. A missing or wrong token gives a 401 or 403 error that the client shows as a tool error.

## Claude Desktop configuration

Add this to `claude_desktop_config.json` (adjust the paths and the token):

```json
{
  "mcpServers": {
    "opensdv": {
      "command": "python3",
      "args": ["-m", "opensdv.mcp_server"],
      "env": {
        "PYTHONPATH": "/media/anand/WD BLACK/projects2/openSDV",
        "OPENSDV_URL": "http://127.0.0.1:9000",
        "OPENSDV_MCP_TOKEN": "<token from POST /api/v1/login>"
      }
    }
  }
}
```

`python3` must be an interpreter that has the `mcp` package and the openSDV dependencies installed.
`PYTHONPATH` must point at the repository root.

## Tools

| Tool | What it does | REST call(s) |
|---|---|---|
| `list_vecus` | List vECUs with id, platform, binary and state | `GET /api/v1/vecu` |
| `list_binaries` | List uploaded firmware binaries (ids for `create_vecu`) | `GET /api/v1/binaries` |
| `create_vecu` | Create a vECU from a binary (MCU or MPU). Does not start it | `POST /api/v1/vecu` |
| `start_vecu` | Start a vECU by id (boots the simulated firmware) | `POST /api/v1/vecu/<id>/start` |
| `stop_vecu` | Stop a vECU by id | `POST /api/v1/vecu/<id>/stop` |
| `list_can_nodes` | List simulated CAN nodes with id, channel, role and status | `GET /api/v1/can/nodes` |
| `create_can_node` | Create a CAN node on a channel (default `vcan0`) | `POST /api/v1/can/nodes` |
| `start_can_node` | Start a CAN node by id | `POST /api/v1/can/nodes/<id>/start` |
| `stop_can_node` | Stop a CAN node by id | `POST /api/v1/can/nodes/<id>/stop` |
| `send_can_frame` | Send one raw CAN or CAN FD frame (id, hex data, channel) | `POST /api/v1/can/send` |
| `read_can_trace` | Most recent frames on a channel, optional trace filter, at most 200 | `GET /api/v1/can/trace` |
| `read_can_signals` | Current decoded DBC signal values, optional name substring, at most 200 rows | `GET /api/v1/can/signals` |
| `list_test_scripts` | List stored test-unit and event scripts with ids | `GET /api/v1/scripts` |
| `run_test_unit` | Run a test unit and return its verdict and failing checks (blocks until done) | `POST /api/v1/testunits/<id>/run` |
| `list_test_unit_runs` | Recent test-unit runs with verdicts (in memory, reset on restart) | `GET /api/v1/testunits/runs` |
| `list_saved_projects` | List projects saved on the platform | `GET /api/v1/project/saved` |
| `save_project` | Save the current configuration as a named project (admin) | `POST /api/v1/project/save` |
| `load_saved_project` | Load a saved project, replacing or merging (admin) | `POST /api/v1/project/saved/<file>/load` |

Tool outputs are short text summaries, not raw JSON, so they fit an AI client's context.

## Not covered (by design)

The platform has about 150 REST routes. This server wraps the 18 above, the set an AI client needs for everyday
natural-language workflows. The rest are deliberately not exposed, including: DBC/ARXML/FIBEX/ODX upload and export,
ASC/BLF/MF4/CSV trace export, UDS and diagnostics, protocol-specific routes (LIN, FlexRay, I2C, SPI and others),
UART I/O, replay, the pipeline runner (`/api/v1/pipeline/run`), background jobs, FMU export, system variables, and
the auth user-management routes. There are no MCP resources or prompts, and no HTTP transport.
Adding a tool means adding a function in `opensdv/mcp_server.py` and a test in `opensdv/tests/test_mcp_server.py`.

## Tests

`python3 -m pytest opensdv/tests/test_mcp_server.py` starts a real REST server in-process, issues real tokens, and
checks that a frame sent through `send_can_frame` appears in the platform trace on `vcan0`. The vCAN test is skipped
when `vcan0` is absent.
