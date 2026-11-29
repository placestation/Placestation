# PlaceStation OpenPnP MCP

Lets Claude read and drive OpenPnP: machine state, camera frames, vision
pipelines, config files, logs, raw G-code, and full Jython access to the
OpenPnP Java API.

## Parts

- `openpnp2-mcp/bridge.py` (loaded by `openpnp2-scripts/Events/Startup.py`) - runs inside OpenPnP and
  serves a small HTTP API on 127.0.0.1:8765 (token in `~/.openpnp2/mcp/token`).
- `openpnp2-scripts/MCP/Arm MCP (30 min).py`, `Disarm MCP.py` - Scripts menu
  entries. Only a person can arm; while disarmed Claude can read but not move.
- `openpnp_mcp.py` - the MCP server (stdio, Python 3 standard library only).

## Install (Mac)

1. Copy `openpnp2-scripts/*` into `~/.openpnp2/scripts/` and `openpnp2-mcp/bridge.py` into `~/.openpnp2/mcp/`.
2. Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "openpnp": {
      "command": "/usr/bin/python3",
      "args": ["/Users/<you>/openpnp/tools/openpnp-mcp/openpnp_mcp.py"]
    }
  }
}
```

3. Restart OpenPnP (log shows "PlaceStation MCP bridge listening") and the Claude app.

## Tools

| Tool | Moves machine? |
|---|---|
| openpnp_status, openpnp_camera_image, openpnp_run_pipeline | no |
| openpnp_read_file, openpnp_list_files, openpnp_log, openpnp_save_config | no |
| openpnp_exec (Jython), openpnp_gcode | yes, needs Arm |
