#!/usr/bin/env python3
"""PlaceStation OpenPnP MCP server (stdio, Python 3 standard library only).

Talks to the bridge that ~/.openpnp2/scripts/Events/Startup.py starts inside
OpenPnP (127.0.0.1:8765), and reads OpenPnP's config/log files directly.

Read-only tools always work. openpnp_exec / openpnp_gcode can move the machine
and only work while a person has armed the bridge in OpenPnP
(Scripts > MCP > Arm MCP (30 min)).
"""
import base64, json, os, re, sys, urllib.parse, urllib.request, urllib.error

HOME = os.path.expanduser("~")
CFG = os.path.join(HOME, ".openpnp2")
BRIDGE = os.environ.get("OPENPNP_BRIDGE", "http://127.0.0.1:8765")
PROTOCOL = "2025-06-18"


def token():
    with open(os.path.join(CFG, "mcp", "token")) as f:
        return f.read().strip()


def call_bridge(path, payload=None, timeout=120, raw=False):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BRIDGE + path, data=data, method="POST" if data is not None else "GET",
                                 headers={"X-Token": token(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return body if raw else json.loads(body)
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error")
        except Exception:
            msg = str(e)
        raise RuntimeError("OpenPnP bridge %s: %s" % (e.code, msg))
    except urllib.error.URLError as e:
        raise RuntimeError("OpenPnP bridge not reachable (is OpenPnP running with the MCP Startup script?): %s" % e)


def safe_path(p):
    """Files under ~/.openpnp2 or the OpenPnP source tree only."""
    full = os.path.realpath(os.path.join(CFG, p) if not os.path.isabs(p) else p)
    roots = [os.path.realpath(CFG), os.path.realpath(os.path.join(HOME, "openpnp"))]
    if not any(full == r or full.startswith(r + os.sep) for r in roots):
        raise RuntimeError("path must be inside ~/.openpnp2 or ~/openpnp")
    return full


def text(s):
    return {"type": "text", "text": s if isinstance(s, str) else json.dumps(s, indent=1)}


def image(png_bytes):
    return {"type": "image", "data": base64.b64encode(png_bytes).decode(), "mimeType": "image/png"}


# ---------------------------------------------------------------- tools
def t_status(a):
    return [text(call_bridge("/status"))]


def t_camera_image(a):
    q = "/camera?name=%s&settle=%s" % (urllib.parse.quote(a.get("camera", "Top")), "1" if a.get("settle") else "0")
    return [image(call_bridge(q, raw=True))]


def t_run_pipeline(a):
    xml = a.get("pipeline_xml")
    if not xml and a.get("pipeline_file"):
        with open(safe_path(a["pipeline_file"])) as f:
            xml = f.read()
    res = call_bridge("/pipeline", {"camera": a.get("camera", "Top"), "pipeline_xml": xml,
                                    "images": a.get("images", [])})
    out = []
    for st in res["stages"]:
        b64 = st.pop("image_png_b64", None)
        if b64:
            out.append(text("stage image: " + st["name"]))
            out.append(image(base64.b64decode(b64)))
    out.insert(0, text(res))
    return out


def t_exec(a):
    return [text(call_bridge("/exec", {"code": a["code"], "machine_task": a.get("machine_task", True)},
                             timeout=a.get("timeout_s", 300)))]


def t_gcode(a):
    code = "result = gcode(%r, %d)" % (a["command"], int(a.get("timeout_ms", 10000)))
    return [text(call_bridge("/exec", {"code": code, "machine_task": True}))]


def t_job_timing(a):
    if a.get("clear"):
        return [text(call_bridge("/timing?clear=1"))]
    return [text(call_bridge("/timing?since=%d" % int(a.get("since_ms", 0))))]


def t_save_config(a):
    return [text(call_bridge("/save", {}))]


def t_read_file(a):
    p = safe_path(a["path"])
    with open(p, errors="replace") as f:
        data = f.read()
    if a.get("grep"):
        rx = re.compile(a["grep"])
        lines = data.splitlines()
        ctx = int(a.get("context", 0))
        keep = set()
        for i, l in enumerate(lines):
            if rx.search(l):
                keep.update(range(max(0, i - ctx), min(len(lines), i + ctx + 1)))
        data = "\n".join("%d: %s" % (i + 1, lines[i]) for i in sorted(keep))
    off, n = int(a.get("offset", 0)), int(a.get("max_chars", 40000))
    chunk = data[off:off + n]
    more = "" if off + n >= len(data) else "\n[... %d more chars, use offset=%d]" % (len(data) - off - n, off + n)
    return [text(chunk + more)]


def t_list_files(a):
    p = safe_path(a.get("path", "."))
    out = []
    for root, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if d not in ("backups", ".git", "target", "node_modules")]
        depth = root[len(p):].count(os.sep)
        if depth > int(a.get("depth", 2)):
            continue
        for fn in sorted(files):
            fp = os.path.join(root, fn)
            out.append("%9d  %s" % (os.path.getsize(fp), os.path.relpath(fp, p)))
    return [text("\n".join(out[:2000]))]


def t_log(a):
    logp = os.path.join(CFG, "log", "OpenPnP.log")
    with open(logp, errors="replace") as f:
        lines = f.read().splitlines()
    if a.get("grep"):
        rx = re.compile(a["grep"])
        lines = [l for l in lines if rx.search(l)]
    return [text("\n".join(lines[-int(a.get("lines", 200)):]))]


TOOLS = {
    "openpnp_status": (t_status, "Machine state: enabled, homed, busy, armed time left, heads, nozzle positions and parts, cameras, driver and motion planner.", {}),
    "openpnp_camera_image": (t_camera_image, "Grab a frame from an OpenPnP camera (e.g. 'Top', 'Bottom'). settle=true waits for the camera settle first. No motion.",
                             {"camera": {"type": "string"}, "settle": {"type": "boolean"}}),
    "openpnp_run_pipeline": (t_run_pipeline, "Run a vision pipeline (CvPipeline XML, or a file under ~/.openpnp2) on the current camera image. Returns per-stage timing and model results, plus images for the stage names listed in 'images' (or ['*']). No motion.",
                             {"camera": {"type": "string"}, "pipeline_xml": {"type": "string"}, "pipeline_file": {"type": "string"},
                              "images": {"type": "array", "items": {"type": "string"}}}),
    "openpnp_exec": (t_exec, "Run Jython 2.7 code inside OpenPnP with full access to the Java API. Globals: machine, config, log(msg), gcode(cmd, timeout_ms), find_camera(name); set 'result' to return a value. Runs as a machine task by default. Can move the machine: only works while armed in OpenPnP (Scripts > MCP > Arm MCP).",
                     {"code": {"type": "string"}, "machine_task": {"type": "boolean"}, "timeout_s": {"type": "integer"}}),
    "openpnp_gcode": (t_gcode, "Send raw G-code to the controller (like OpenPnP's G-code console) after the machine is still; returns the controller's reply lines. Needs the bridge armed.",
                      {"command": {"type": "string"}, "timeout_ms": {"type": "integer"}}),
    "openpnp_job_timing": (t_job_timing, "Per-phase job timing from OpenPnP's job status messages: count, mean, p50, p90 and total time for feed, pick, align, place, fiducials, nozzle tip changes, plus the last 'Job finished ... CPH' line. clear=true resets the recording; since_ms limits to events after that epoch time.",
                           {"clear": {"type": "boolean"}, "since_ms": {"type": "integer"}}),
    "openpnp_save_config": (t_save_config, "Write OpenPnP's in-memory configuration to machine.xml, parts.xml, packages.xml etc., so openpnp_read_file sees current values.", {}),
    "openpnp_read_file": (t_read_file, "Read a file under ~/.openpnp2 (relative path, e.g. machine.xml, vision-settings.xml, log/OpenPnP.log) or ~/openpnp (source). Optional grep regex with context lines; offset/max_chars to page.",
                          {"path": {"type": "string"}, "grep": {"type": "string"}, "context": {"type": "integer"},
                           "offset": {"type": "integer"}, "max_chars": {"type": "integer"}}),
    "openpnp_list_files": (t_list_files, "List files under ~/.openpnp2 (or a subfolder / ~/openpnp path) with sizes.",
                           {"path": {"type": "string"}, "depth": {"type": "integer"}}),
    "openpnp_log": (t_log, "Tail OpenPnP.log, optionally filtered by a regex.", {"lines": {"type": "integer"}, "grep": {"type": "string"}}),
}
REQUIRED = {"openpnp_exec": ["code"], "openpnp_gcode": ["command"], "openpnp_read_file": ["path"]}


def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        return {"protocolVersion": msg.get("params", {}).get("protocolVersion", PROTOCOL),
                "capabilities": {"tools": {}}, "serverInfo": {"name": "openpnp", "version": "0.1.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": n, "description": d,
                           "inputSchema": {"type": "object", "properties": props, "required": REQUIRED.get(n, [])}}
                          for n, (_, d, props) in TOOLS.items()]}
    if method == "tools/call":
        p = msg.get("params", {})
        fn = TOOLS.get(p.get("name"), (None,))[0]
        if fn is None:
            return {"content": [text("unknown tool")], "isError": True}
        try:
            return {"content": fn(p.get("arguments") or {})}
        except Exception as e:
            return {"content": [text("%s: %s" % (type(e).__name__, e))], "isError": True}
    if mid is not None:
        raise LookupError("method not found: %s" % method)
    return None


def main():
    import urllib.parse  # noqa: F401 (used in t_camera_image)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if "id" not in msg:  # notification
            continue
        try:
            resp = {"jsonrpc": "2.0", "id": msg["id"], "result": handle(msg)}
        except LookupError as e:
            resp = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": str(e)}}
        except Exception as e:
            resp = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32603, "message": str(e)}}
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
