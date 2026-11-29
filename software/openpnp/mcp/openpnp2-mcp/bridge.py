# PlaceStation MCP bridge for OpenPnP (Jython 2.7, runs on OpenPnP startup).
#
# Starts a small HTTP server on 127.0.0.1 only, so the openpnp_mcp.py MCP server
# (and through it, Claude) can read machine state, grab camera images and, when
# ARMED from the OpenPnP Scripts menu, run code that moves the machine.
#
# Safety:
#   - Listens on localhost only and needs the token in ~/.openpnp2/mcp/token.
#   - Read-only endpoints always work.
#   - /exec (anything that can move the machine) only works while armed.
#     Arm/disarm: Scripts > MCP > "Arm MCP (30 min)" / "Disarm MCP".
#     Nothing in this bridge can arm it; only a person clicking the menu can.

import sys, os, json, traceback, time
from java.lang import System, Thread, Runnable
from java.lang import String as JString
from java.lang import Throwable
from java.net import InetSocketAddress
from java.util.concurrent import Executors, Callable
from java.io import ByteArrayOutputStream, File
from java.security import SecureRandom
from javax.imageio import ImageIO
from com.sun.net.httpserver import HttpServer, HttpHandler, HttpExchange, Headers
from java.io import InputStream, OutputStream
# Java 17: the objects behind these interfaces live in jdk.httpserver's internal package,
# which Jython may not call reflectively. Always call through the public types,
# e.g. HttpExchange.getRequestURI(ex) instead of ex.getRequestURI().
from org.openpnp.model import Configuration
from org.pmw.tinylog import Logger

PORT = 8765
ARM_PROPERTY = "placestation.mcp.armedUntil"
SERVER_PROPERTY = "placestation.mcp.running"

cfg_dir = Configuration.get().getConfigurationDirectory()
mcp_dir = File(cfg_dir, "mcp")
mcp_dir.mkdirs()
token_file = File(mcp_dir, "token")

def _load_or_create_token():
    path = token_file.getAbsolutePath()
    if token_file.exists():
        with open(path) as f:
            t = f.read().strip()
            if len(t) >= 32:
                return t
    rnd = SecureRandom()
    t = "".join("%02x" % (rnd.nextInt(256)) for _ in range(24))
    with open(path, "w") as f:
        f.write(t)
    try:
        os.chmod(path, 0600)
    except Exception:
        pass
    return t

TOKEN = _load_or_create_token()

def armed_seconds_left():
    until = System.getProperty(ARM_PROPERTY)
    if not until:
        return 0
    left = (long(until) - System.currentTimeMillis()) / 1000.0
    return max(0, left)

def _loc(l):
    if l is None:
        return None
    return {"x": l.getX(), "y": l.getY(), "z": l.getZ(), "rotation": l.getRotation(),
            "units": str(l.getUnits())}

def status():
    m = Configuration.get().getMachine()
    out = {
        "enabled": m.isEnabled(),
        "homed": m.isHomed(),
        "busy": m.isBusy(),
        "armed_seconds_left": armed_seconds_left(),
        "heads": [],
        "cameras": [c.getName() for c in m.getAllCameras()],
        "drivers": [{"name": d.getName(), "class": d.getClass().getSimpleName()} for d in m.getDrivers()],
        "motion_planner": m.getMotionPlanner().getClass().getSimpleName(),
    }
    for h in m.getHeads():
        hd = {"name": h.getName(), "nozzles": [], "cameras": []}
        for n in h.getNozzles():
            part = n.getPart()
            hd["nozzles"].append({
                "name": n.getName(),
                "location": _loc(n.getLocation()),
                "part": part.getId() if part is not None else None,
                "nozzle_tip": n.getNozzleTip().getName() if n.getNozzleTip() is not None else None,
            })
        for c in h.getCameras():
            hd["cameras"].append({"name": c.getName(), "location": _loc(c.getLocation())})
        out["heads"].append(hd)
    return out

def find_camera(name):
    m = Configuration.get().getMachine()
    for c in m.getAllCameras():
        if c.getName() == name:
            return c
    raise Exception("No camera named %s" % name)

def gcode(cmd, timeout_ms=10000, driver_name=None):
    """Send raw G-code the way OpenPnP's G-code console does; returns the response lines.
    Waits for still-stand first so it never interleaves with planned motion."""
    from org.openpnp.spi import MotionPlanner
    m = Configuration.get().getMachine()
    drv = None
    for d in m.getDrivers():
        if driver_name is None or d.getName() == driver_name:
            drv = d
            break
    m.getMotionPlanner().waitForCompletion(None, MotionPlanner.CompletionType.WaitForStillstand)
    lines = [l.getLine() for l in drv.receiveResponses()]
    drv.sendCommand(cmd, long(timeout_ms))
    from org.openpnp.machine.reference.driver.GcodeDriver import CommandType
    regex = drv.getCommand(None, CommandType.COMMAND_CONFIRM_REGEX)
    for l in drv.receiveResponses(regex, long(timeout_ms), lambda r: r):
        lines.append(l.getLine())
    return lines

class _Exec(Callable):
    def __init__(self, code):
        self.code = code
        self.out = []
    def call(self):
        env = {
            "machine": Configuration.get().getMachine(),
            "config": Configuration.get(),
            "result": None,
            "log": self.out.append,
            "gcode": gcode,
            "find_camera": find_camera,
        }
        exec(self.code, env)
        return env.get("result")

def run_exec(code, in_machine_task, timeout_ms=300000):
    task = _Exec(code)
    if in_machine_task:
        # busy timeout 10 s, execute timeout so a stuck task never hangs the bridge
        res = Configuration.get().getMachine().execute(task, False, long(10000), long(timeout_ms))
    else:
        res = task.call()
    try:
        json.dumps(res)
    except Exception:
        res = str(res)
    return {"result": res, "log": [str(x) for x in task.out]}


import base64

def _png_bytes(bimg):
    bos = ByteArrayOutputStream()
    ImageIO.write(bimg, "png", bos)
    return bos.toByteArray()

def _model_to_json(model, depth=0):
    """Best-effort JSON view of a pipeline stage model (lists of shapes, results, numbers)."""
    if model is None or isinstance(model, (bool, int, long, float, str, unicode)):
        return model
    if depth > 3:
        return str(model)
    try:
        from java.util import List as JList, Map as JMap
        if isinstance(model, JList) or isinstance(model, list):
            items = list(model)
            return {"count": len(items), "items": [_model_to_json(x, depth + 1) for x in items[:50]]}
        if isinstance(model, JMap):
            return dict((str(k), _model_to_json(model.get(k), depth + 1)) for k in list(model.keySet())[:50])
    except Exception:
        pass
    return str(model)

def run_pipeline(req):
    from org.openpnp.vision.pipeline import CvPipeline
    from org.openpnp.util import OpenCvUtils
    cam = find_camera(req.get("camera", "Top"))
    want_images = set(req.get("images", []))  # stage names to return images for; "*" = all
    pipeline = CvPipeline(req["pipeline_xml"])
    try:
        pipeline.setProperty("camera", cam)
        t0 = System.nanoTime()
        pipeline.process()
        total_ms = (System.nanoTime() - t0) / 1e6
        stages = []
        for st in pipeline.getStages():
            r = pipeline.getResult(st)
            entry = {"name": st.getName(), "class": st.getClass().getSimpleName(), "enabled": st.isEnabled()}
            if r is not None:
                try:
                    entry["ms"] = r.processingTimeNs / 1e6
                except Exception:
                    pass
                entry["model"] = _model_to_json(r.model)
                if r.image is not None and ("*" in want_images or st.getName() in want_images):
                    entry["image_png_b64"] = base64.b64encode(str(bytearray(_png_bytes(OpenCvUtils.toBufferedImage(r.image)))))
            stages.append(entry)
        return {"total_ms": total_ms, "stages": stages}
    finally:
        pipeline.close()


# ---------------------------------------------------------------- job timing
# Records every job-processor status message with a timestamp, so cycle time can be
# broken down per phase (feed / pick / align / place) after or during a job.
import collections, threading
from org.openpnp.spi.JobProcessor import TextStatusListener

_events = collections.deque(maxlen=50000)
_events_lock = threading.Lock()

class _StatusRecorder(TextStatusListener):
    def textStatus(self, text):
        with _events_lock:
            _events.append((System.currentTimeMillis(), unicode(text)))

def _phase(text):
    for key, name in (("Feed ", "feed"), ("Pick ", "pick"), ("Aligning ", "align"), ("Placing ", "place"),
                      ("Checking ", "fiducials"), ("Change nozzle tip", "nozzle_tip_change"),
                      ("Calibrate nozzle tip", "nozzle_tip_calibration"), ("Planning", "planning"),
                      ("Preparing", "preparing"), ("Park", "park"), ("Cleaning", "cleanup")):
        if text.startswith(key):
            return name
    return "other"

def timing_summary(since_ms=0):
    with _events_lock:
        ev = [e for e in _events if e[0] >= since_ms]
    phases = {}
    for i in range(len(ev) - 1):
        t, text = ev[i]
        dt = ev[i + 1][0] - t
        name = _phase(text)
        if name == "other":
            continue
        phases.setdefault(name, []).append(dt)
    out = {"events": len(ev), "phases": {}}
    for name, d in phases.items():
        d = sorted(d)
        out["phases"][name] = {"count": len(d), "total_s": sum(d) / 1000.0, "mean_ms": sum(d) / float(len(d)),
                               "p50_ms": d[len(d) // 2], "p90_ms": d[int(len(d) * 0.9)], "max_ms": d[-1]}
    finished = [e for e in ev if "Job finished" in e[1]]
    if finished:
        out["last_job_result"] = finished[-1][1]
    if ev:
        out["first_event_ms"], out["last_event_ms"] = ev[0][0], ev[-1][0]
        out["last_events"] = [{"t": t, "text": x} for t, x in ev[-40:]]
    return out

try:
    Configuration.get().getMachine().getPnpJobProcessor().addTextStatusListener(_StatusRecorder())
except (Exception, Throwable) as _e:
    Logger.warn("PlaceStation MCP bridge: job timing recorder not attached: " + str(_e))

class Handler(HttpHandler):
    def handle(self, ex):
        code = 200
        ctype = "application/json"
        body = None
        try:
            if Headers.getFirst(HttpExchange.getRequestHeaders(ex), "X-Token") != TOKEN:
                code, body = 401, json.dumps({"error": "bad token"})
            else:
                uri = HttpExchange.getRequestURI(ex)
                path = uri.getPath()
                query = uri.getQuery() or ""
                params = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
                raw = InputStream.readAllBytes(HttpExchange.getRequestBody(ex)) if HttpExchange.getRequestMethod(ex) == "POST" else None
                req = json.loads(unicode(JString(raw, "UTF-8"))) if raw else {}
                if path == "/status":
                    body = json.dumps(status())
                elif path == "/camera":
                    cam = find_camera(params.get("name", "Top"))
                    img = cam.settleAndCapture() if params.get("settle", "0") == "1" else cam.capture()
                    bos = ByteArrayOutputStream()
                    ImageIO.write(img, "png", bos)
                    ctype, body = "image/png", bos.toByteArray()
                elif path == "/exec":
                    if armed_seconds_left() <= 0:
                        code, body = 403, json.dumps({"error": "not armed: in OpenPnP use Scripts > MCP > Arm MCP (30 min)"})
                    else:
                        body = json.dumps(run_exec(req.get("code", ""), req.get("machine_task", True), req.get("timeout_ms", 300000)))
                elif path == "/pipeline":
                    # Runs a vision pipeline on the current camera image. Captures only, no motion.
                    body = json.dumps(run_pipeline(req))
                elif path == "/save":
                    # Flushes the in-memory configuration to the XML files so they can be read.
                    Configuration.get().save()
                    body = json.dumps({"saved": True})
                elif path == "/timing":
                    if params.get("clear") == "1":
                        with _events_lock:
                            _events.clear()
                        body = json.dumps({"cleared": True})
                    else:
                        body = json.dumps(timing_summary(long(params.get("since", "0"))))
                elif path == "/ping":
                    body = json.dumps({"ok": True, "armed_seconds_left": armed_seconds_left()})
                else:
                    code, body = 404, json.dumps({"error": "unknown path " + path})
        except (Exception, Throwable) as e:
            # Java exceptions are not Python Exceptions in Jython, so catch both,
            # otherwise the request would hang without a reply.
            code = 500
            body = json.dumps({"error": "%s: %s" % (type(e).__name__, e), "trace": traceback.format_exc()[-3000:]})
        if isinstance(body, unicode) or isinstance(body, str):
            body = JString(body).getBytes("UTF-8")
        try:
            Headers.set(HttpExchange.getResponseHeaders(ex), "Content-Type", ctype)
            HttpExchange.sendResponseHeaders(ex, code, len(body))
            os_ = HttpExchange.getResponseBody(ex)
            OutputStream.write(os_, body)
            OutputStream.close(os_)
        finally:
            HttpExchange.close(ex)

if System.getProperty(SERVER_PROPERTY) is None:
    try:
        server = HttpServer.create(InetSocketAddress("127.0.0.1", PORT), 0)
        HttpServer.createContext(server, "/", Handler())
        HttpServer.setExecutor(server, Executors.newCachedThreadPool())
        HttpServer.start(server)
        System.setProperty(SERVER_PROPERTY, "1")
        System.clearProperty(ARM_PROPERTY)
        Logger.info("PlaceStation MCP bridge listening on 127.0.0.1:%d" % PORT)
    except (Exception, Throwable) as e:
        Logger.error("PlaceStation MCP bridge failed to start: " + str(e))
