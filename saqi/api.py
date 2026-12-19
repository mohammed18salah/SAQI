import json
import re
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import isfinite
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit

from .config import ROOT, fields, number
from .runtime import encode


IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{8,80}\Z")


def identifier(value):
    if not isinstance(value, str) or IDENTIFIER.fullmatch(value) is None:
        raise ValueError("expected an 8–80 character requestId or clientId")
    return value


class Bridge:
    def __init__(self, cfg, path):
        self.path = path
        self.server = cfg["server"]
        self.lock = Lock()
        self.snapshot = None
        self.camera = None
        self.camera_info = None
        self.frame_sequence = 0
        self.events = deque(maxlen=1024)
        self.event_count = 0
        self.receipts = {}
        self.commands = deque()
        self.owner = None
        self.epoch = 0
        self.deadline = 0
        self.lost = False

    def publish(self, snapshot):
        data = encode(snapshot)
        with self.lock:
            self.snapshot = data

    def publish_camera(self, data, snapshot):
        with self.lock:
            self.camera = data
            self.frame_sequence += 1
            x, z = snapshot.position.x, snapshot.position.z
            self.camera_info = {"sequence": self.frame_sequence, "capturedAt": time.time(),
                                "timeS": snapshot.time, "xM": x if isfinite(x) else None,
                                "zDownM": z if isfinite(z) else None, "active": snapshot.active or snapshot.inspection_plot}

    def rotate(self, path):
        with self.lock:
            self.path = path
            self.epoch += 1
            self.camera = self.camera_info = None
            self.snapshot = None
            self.events.clear()
            self.event_count = 0

    def record(self, event):
        with self.lock:
            self.event_count += 1
            self.events.append({"sequence": self.event_count, **event})

    def history(self, after):
        with self.lock:
            first = self.events[0]["sequence"] if self.events else 1
            return {"events": [event for event in self.events if event["sequence"] > after],
                    "firstAvailable": first, "lastSequence": self.event_count}

    def expire(self, now):
        if self.owner is not None and now >= self.deadline:
            self.owner = None
            self.epoch += 1
            self.lost = True

    def lease(self, body):
        fields(body, ("clientId", "runId"))
        client = identifier(body["clientId"])
        with self.lock:
            if body["runId"] != self.path.name:
                raise ValueError("runId does not match the current run")
            now = time.monotonic()
            self.expire(now)
            if self.owner is not None and self.owner != client:
                raise ValueError("operator lease is already held")
            if self.owner is None:
                self.epoch += 1
            self.owner, self.deadline = client, now + self.server["leaseS"]
        return {"status": "leased", "leaseS": self.server["leaseS"]}

    def submit(self, body):
        fields(body, ("apiVersion", "runId", "requestId", "clientId", "issuedAt", "action", "args", "confirm"))
        request_id = identifier(body["requestId"])
        identifier(body["clientId"])
        if type(body["apiVersion"]) is not int or body["apiVersion"] != 1:
            raise ValueError("apiVersion mismatch")
        if type(body["confirm"]) is not bool:
            raise ValueError("confirm must be a boolean")
        if not isinstance(body["action"], str) or not isinstance(body["args"], dict):
            raise ValueError("action must be a string and args must be an object")
        issued = number(body["issuedAt"], 0, 10_000_000_000, "issuedAt")
        signature = json.dumps(body, allow_nan=False, sort_keys=True, separators=(",", ":"))
        with self.lock:
            existing = self.receipts.get(request_id)
            if existing:
                previous, receipt = existing
                if previous != signature:
                    raise ValueError("requestId is already used by a different command")
                return receipt.copy()
            if body["runId"] != self.path.name:
                raise ValueError("runId does not match the current run")
            ttl = self.server["commandTtlS"]
            if not -ttl <= time.time() - issued <= ttl:
                raise ValueError("stale command timestamp")
            if not body["confirm"]:
                return {"requestId": request_id, "status": "confirmation_required"}
            now = time.monotonic()
            self.expire(now)
            if body["action"] != "emergency_stop" and self.owner != body["clientId"]:
                raise ValueError("an active operator lease is required")
            if len(self.commands) >= 64:
                raise ValueError("command queue is full")
            receipt = {"requestId": request_id, "status": "queued"}
            self.receipts[request_id] = signature, receipt
            self.commands.append({**body, "epoch": self.epoch, "received": now})
            return receipt.copy()

    def drain(self):
        with self.lock:
            self.expire(time.monotonic())
            lost, self.lost = self.lost, False
            commands = list(self.commands)
            self.commands.clear()
            return lost, commands

    def check_current(self, command):
        with self.lock:
            now = time.monotonic()
            self.expire(now)
            if command["runId"] != self.path.name:
                raise ValueError("command discarded after run reset")
            if now - command["received"] > self.server["commandTtlS"] or (
                time.time() - command["issuedAt"] > self.server["commandTtlS"]
            ):
                raise ValueError("stale command discarded")
            if command["action"] != "emergency_stop" and (
                self.owner != command["clientId"] or self.epoch != command["epoch"]
            ):
                raise ValueError("command discarded after lease loss")

    def receipt(self, request_id):
        with self.lock:
            existing = self.receipts.get(request_id)
            return existing[1].copy() if existing else None

    def finish(self, request_id, status, tick, error=None):
        with self.lock:
            _, receipt = self.receipts[request_id]
            receipt.update(status=status, appliedTick=tick)
            if error:
                receipt["error"] = error


def start_server(bridge, port):
    assets = {
        "/": ("text/html; charset=utf-8", "index.html"),
        "/app.js": ("application/javascript; charset=utf-8", "app.js"),
        "/locale.js": ("application/javascript; charset=utf-8", "locale.js"),
        "/style.css": ("text/css; charset=utf-8", "style.css"),
        "/scene.js": ("application/javascript; charset=utf-8", "station-scene.js"),
        "/saqi-ar.woff": ("font/woff", "saqi-ar.woff"),
        "/saqi-ar-bold.woff": ("font/woff", "saqi-ar-bold.woff"),
    }

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(3)
            super().setup()

        def log_message(self, *args):
            pass

        def send_bytes(self, code, media, data, filename=None, headers=()):
            self.send_response(code)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            for name, value in headers:
                self.send_header(name, str(value))
            self.end_headers()
            self.wfile.write(data)

        def result(self, code, body):
            self.send_bytes(code, "application/json", encode(body))

        def host_allowed(self):
            allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            host = self.headers.get("Host")
            origin = self.headers.get("Origin")
            if host not in allowed or (origin and origin != f"http://{host}"):
                self.result(403, {"error": "loopback host and matching origin required"})
                return False
            return True

        def do_GET(self):
            if not self.host_allowed():
                return
            url = urlsplit(self.path)
            path = url.path
            with bridge.lock:
                archive = bridge.path
            if path in assets:
                media, name = assets[path]
                self.send_bytes(200, media, (ROOT / "saqi" / "ui" / name).read_bytes())
            elif path == "/favicon.ico":
                self.send_bytes(204, "image/x-icon", b"")
            elif path in ("/api/v1/snapshot", "/api/v1/export.json"):
                with bridge.lock:
                    snapshot = bridge.snapshot
                if snapshot is None:
                    self.result(503, {"error": "waiting for controller"})
                else:
                    self.send_bytes(200, "application/json", snapshot,
                                    "snapshot.json" if path.endswith(".json") else None)
            elif path == "/api/v1/camera.png":
                with bridge.lock:
                    camera, frame = bridge.camera, bridge.camera_info
                if camera is None:
                    self.result(404, {"error": "no camera frame available"})
                else:
                    self.send_bytes(200, "image/png", camera, headers=(
                        ("X-SAQI-Frame", frame["sequence"]), ("X-SAQI-Captured", frame["capturedAt"]),
                        ("X-SAQI-Simulation-Time", frame["timeS"]),
                    ))
            elif path == "/api/v1/events":
                try:
                    after = int(parse_qs(url.query).get("after", ["0"])[0])
                    if after < 0:
                        raise ValueError()
                except ValueError:
                    self.result(400, {"error": "after must be a nonnegative sequence number"})
                else:
                    self.result(200, bridge.history(after))
            elif path.startswith("/api/v1/commands/"):
                receipt = bridge.receipt(path.rsplit("/", 1)[-1])
                self.result(200 if receipt else 404, receipt or {"error": "unknown requestId"})
            elif path == "/api/v1/export.csv":
                data = (archive / "telemetry.csv").read_bytes()
                self.send_bytes(200, "text/csv; charset=utf-8", data.rpartition(b"\n")[0] + b"\n", "telemetry.csv")
            elif path in ("/api/v1/export.events.jsonl", "/api/v1/export.run.json", "/api/v1/export.settings.json"):
                filename = {"/api/v1/export.events.jsonl": "events.jsonl", "/api/v1/export.run.json": "run.json",
                            "/api/v1/export.settings.json": "settings.json"}[path]
                media = "application/x-ndjson; charset=utf-8" if filename.endswith(".jsonl") else "application/json"
                self.send_bytes(200, media, (archive / filename).read_bytes(), filename)
            else:
                self.result(404, {"error": "unknown endpoint"})

        def do_POST(self):
            if not self.host_allowed():
                return
            try:
                if self.headers.get_content_type() != "application/json":
                    raise ValueError("Content-Type must be application/json")
                count = int(self.headers.get("Content-Length", "0"))
                if not 0 < count <= 8192:
                    raise ValueError("JSON command must be 1–8192 bytes")
                body = json.loads(self.rfile.read(count))
                encode(body)
                if self.path == "/api/v1/lease":
                    self.result(200, bridge.lease(body))
                elif self.path == "/api/v1/commands":
                    receipt = bridge.submit(body)
                    self.result(202 if receipt["status"] == "queued" else 200, receipt)
                else:
                    self.result(404, {"error": "unknown endpoint"})
            except (ValueError, RecursionError) as exc:
                self.result(400, {"error": str(exc)})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    Thread(target=server.serve_forever, name="SAQI HTTP", daemon=True).start()
    return server
