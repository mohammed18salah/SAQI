import csv
import json
import os
import time
import webbrowser
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread
from uuid import uuid4

from . import MODEL_VERSION, WEBOTS_SEED

from .config import ROOT, boolean, fields
from .control import Control, Position, clamp
from .settings import defaults, load_saved, validate


def encode(data):
    return json.dumps(data, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def atomic_json(path, data):
    temporary = path.with_name(f".{path.name}.{uuid4().hex[:8]}.tmp")
    temporary.write_bytes(encode(data) + b"\n")
    temporary.replace(path)


def open_dashboard(url):
    Thread(target=webbrowser.open, args=(url,), daemon=True, name="SAQI browser").start()


def new_run(kind):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = ROOT / "runs" / f"{stamp}-{kind}-{uuid4().hex[:8]}"
    path.mkdir(parents=True)
    return path


class Archive:
    columns = (
        "tick", "timeS", "day", "id", "crop", "moisturePct", "demand", "probeOk", "isolated",
        "requestedLps", "measuredLps", "aperturePct", "dailyL", "sessionL", "targetL",
        "storageL", "returnedL", "batteryWh", "balanceErrorL", "cleanerPhase", "job",
        "startPct", "stopPct", "sharePct", "effectiveSharePct", "limitPct",
        "waterState", "inflowLps", "headerMaxLps", "sunRatio", "solarW", "loadW",
        "robotXM", "robotZDownM", "screenOcclusion", "screenDeltaM", "generatedWh",
        "servedLoadWh", "curtailedWh", "unservedLoadWh", "overrideNetWh", "balanceErrorWh",
    )

    def __init__(self, path, manifest):
        self.path = Path(path)
        self.manifest = manifest
        self.events = (self.path / "events.jsonl").open("wb")
        self.telemetry = (self.path / "telemetry.csv").open("w", encoding="utf-8", newline="")
        self.writer = csv.DictWriter(self.telemetry, fieldnames=self.columns)
        self.writer.writeheader()
        self.telemetry.flush()
        atomic_json(self.path / "run.json", manifest)

    def event(self, event):
        self.events.write(encode(event) + b"\n")
        self.events.flush()

    def sample(self, snapshot):
        for plot in snapshot["plots"]:
            row = {key: plot.get(key) for key in self.columns}
            for key in ("generatedWh", "servedLoadWh", "curtailedWh", "unservedLoadWh", "overrideNetWh", "balanceErrorWh"):
                row[key] = snapshot["power"][key]
            row.update(tick=snapshot["tick"], timeS=snapshot["timeS"], day=snapshot["day"],
                       cleanerPhase=snapshot["cleaner"]["phase"], job=plot["screen"]["job"],
                       batteryWh=snapshot["power"]["batteryWh"],
                       balanceErrorL=snapshot["water"]["balanceErrorL"],
                       storageL=snapshot["water"]["storageL"], returnedL=snapshot["water"]["returnedL"],
                       waterState=snapshot["water"]["state"], inflowLps=snapshot["water"]["inflowLps"],
                       headerMaxLps=snapshot["water"]["limitLps"], sunRatio=snapshot["power"]["sunRatio"],
                       solarW=snapshot["power"]["solarW"], loadW=snapshot["power"]["loadW"],
                       robotXM=snapshot["cleaner"]["xM"], robotZDownM=snapshot["cleaner"]["zDownM"],
                       screenOcclusion=plot["screen"]["occlusion"], screenDeltaM=plot["screen"]["deltaM"])
            self.writer.writerow(row)
        self.telemetry.flush()
        atomic_json(self.path / "snapshot.json", snapshot)

    def close(self, reason):
        self.events.close()
        self.telemetry.close()
        atomic_json(self.path / "run.json", {**self.manifest, "endReason": reason})


class PortablePlant:
    """Deterministic acceleration-limited actuator emulator with measured feedback."""

    def __init__(self, cfg):
        self.m = cfg["motion"]
        self.dt = cfg["clock"]["stepMs"] / 1000
        self.position = Position({plot["id"]: 0.0 for plot in cfg["plots"]}, self.m["homeX"], 0.0)
        self.speed = dict.fromkeys([*self.position.gates, "x", "z"], 0.0)

    def move(self, key, actual, target, axis, low, high):
        m = self.m
        error = target - actual
        goal = clamp(m["positionKpPerS"] * error, -m[axis + "Mps"], m[axis + "Mps"])
        delta_speed = m[axis + "AccelMps2"] * self.dt
        speed = clamp(goal, self.speed[key] - delta_speed, self.speed[key] + delta_speed)
        self.speed[key] = speed
        position = clamp(actual + speed * self.dt, low, high)
        if position in (low, high):
            self.speed[key] = 0.0
        return position

    def apply(self, target):
        m, p = self.m, self.position
        x_target = p.x if target.hold_gantry else target.x
        z_target = p.z if target.hold_gantry else target.z
        self.position = Position({
            key: self.move(key, value, target.gates[key], "gate", 0, m["gateStrokeM"])
            for key, value in p.gates.items()
        }, self.move("x", p.x, x_target, "x", m["homeX"], m["maxX"]),
            self.move("z", p.z, z_target, "z", 0, m["maxZ"]))


class Runtime:
    def __init__(self, cfg, kind, archive_path, overrides, bridge, extra=None):
        self.kind, self.bridge, self.cfg = kind, bridge, cfg
        self.extra = extra or {}
        self.settings_file = None
        self.settings = defaults(cfg)
        self.speed = 1
        self.paused = False
        self.reset_pending = False
        self.demo_request = None
        self.demo = None
        self.new_session(archive_path, overrides)

    def new_session(self, path, overrides=None, previous=None, position=None):
        self.archive = Archive(path, {
            "apiVersion": 1, "runId": path.name, "engine": self.kind, "configuration": self.cfg,
            "overrides": overrides or {}, "python": os.sys.version.split()[0],
            "previousRunId": previous, "initialSettings": self.settings, "modelVersion": MODEL_VERSION,
            "clock": {"measurement": "simulation tick multiplied by stepMs", "transport": "wall-clock monotonic",
                      "captures": "Unix UTC epoch seconds", "stepMs": self.cfg["clock"]["stepMs"]},
            "webotsSeed": WEBOTS_SEED if self.kind == "webots" else None, **self.extra,
        })
        self.last_sample = -1
        self.last_sample_tick = None
        self.archived_settings = None
        self.next_publish = 0.0
        self.control = Control(self.cfg, overrides, self.record)
        if position:
            self.control.position = position
        self.apply_settings(self.settings)
        self.publish()

    def use_saved_settings(self, path):
        self.settings_file = path
        try:
            self.apply_settings(load_saved(self.cfg, path))
        except (OSError, ValueError, TypeError, KeyError) as error:
            self.control.event("operator", "settings_load_rejected", detail=str(error))
        self.archive.manifest["initialSettings"] = self.settings
        atomic_json(self.archive.path / "run.json", self.archive.manifest)
        self.publish()

    def apply_settings(self, settings, persist=False):
        settings = deepcopy(validate(self.cfg, settings))
        if persist and self.settings_file:
            atomic_json(self.settings_file, {"schemaVersion": 1, "settings": settings})
        c = self.control
        c.source.update(settings["source"])
        c.power.update(settings["power"])
        for key, p in c.plots.items():
            p.spec.update(settings["plots"][key])
            c.update_demand(key, p)
        c.command("cleaning_mode", {"mode": settings["cleaningMode"]})
        c.update_source()
        c.update_power_state()
        self.settings = settings

    def dispatch(self, action, args):
        c = self.control
        if self.reset_pending and action not in ("emergency_stop", "resume"):
            raise ValueError("reset is waiting for measured gate closure")
        if self.demo and self.demo["phase"] in ("irrigate", "detect", "clean", "reopen"):
            if action not in ("set_transport", "emergency_stop", "close_all", "ack_alarm"):
                raise ValueError("irrigation demonstration is active")
        if action == "apply_settings":
            self.apply_settings(args, persist=True)
            c.event("operator", "settings_applied", settings=self.settings)
        elif action == "restore_defaults":
            fields(args)
            self.apply_settings(defaults(self.cfg), persist=True)
            c.event("operator", "settings_restored", settings=self.settings)
        elif action == "set_transport":
            fields(args, optional=("paused", "speed"))
            if not args:
                raise ValueError("provide a pause or speed setting")
            paused = boolean(args.get("paused", self.paused), "paused")
            speed = args.get("speed", self.speed)
            if type(speed) not in (int, float) or speed not in (.5, 1, 2, 4):
                raise ValueError("speed must be 0.5, 1, 2 or 4")
            if paused and c.hold:
                raise ValueError("safety recovery must continue")
            self.paused, self.speed = paused, speed
        elif action in ("reset_run", "start_demo"):
            fields(args, ("plot",) if action == "start_demo" else ())
            if c.phase != "idle" or c.hold or c.active or c.cargo or not c.axes_valid():
                raise ValueError("cleaner must be idle and healthy before resetting")
            if abs(c.position.x - c.motion["homeX"]) > c.motion["xToleranceM"] or c.position.z > c.motion["zToleranceM"]:
                raise ValueError("send the robot home before resetting")
            if action == "start_demo":
                key = args["plot"]
                if not isinstance(key, str) or key not in c.plots:
                    raise ValueError("unknown plot")
                p = c.plots[key]
                head = self.cfg["source"]["fullHeadM"]
                if not p.spec["limitPct"] or not p.spec["sharePct"] or not c.source["headerMaxLps"]:
                    raise ValueError("demo gate has no aperture, share or outlet capacity")
                if head < c.clean["minHeadM"] or head * .94 < c.clean["blockedDeltaM"]:
                    raise ValueError("demo water head cannot confirm screen blockage")
                self.demo_request = key
            self.paused, self.reset_pending = False, True
            c.command("close_all", {})
        elif action == "scenario":
            self.scenario(args)
        elif action == "cleaning_mode":
            fields(args, ("mode",))
            self.apply_settings({**self.settings, "cleaningMode": args["mode"]}, persist=True)
        else:
            c.command(action, args)
            if action == "emergency_stop":
                self.paused, self.reset_pending = False, False
                self.demo_request = None
            if action in ("emergency_stop", "close_all") and self.demo:
                if self.demo["phase"] in ("irrigate", "detect", "clean", "reopen"):
                    self.finish_demo("interrupted")
            if action in ("set_shares", "set_thresholds", "set_limit"):
                for key, p in c.plots.items():
                    for field in self.settings["plots"][key]:
                        self.settings["plots"][key][field] = p.spec[field]

    def scenario(self, args):
        fields(args, ("name",))
        c = self.control
        source, power = self.cfg["source"], self.cfg["power"]
        name = args["name"]
        if name == "normal":
            c.command("inject_inputs", {"sourceInflowLps": source["inflowLps"],
                      "storageL": max(source["initialL"], c.source["recoverL"]),
                      "batteryWh": max(power["initialWh"], c.power["restartWh"]),
                      "sunRatio": power["sunRatio"]})
        elif name == "low_water":
            c.command("inject_inputs", {"sourceInflowLps": 0, "storageL": c.source["cutoffL"] * .55})
        elif name == "low_battery":
            c.command("inject_inputs", {"sunRatio": 0, "batteryWh": c.power["reserveWh"] * .65})
        elif name == "double_blockage":
            keys = list(c.plots)
            for key in (keys[1], keys[3]):
                c.command("inject_debris", {"plot": key, "occlusion": .94, "persistent": False})
        else:
            raise ValueError("unknown simulation scenario")
        c.event("injection", "scenario_loaded", scenario=name)

    def demo_phase(self, phase):
        self.demo.update(phase=phase, phaseAtS=self.control.time)
        self.control.event("injection", "demo_phase", plot=self.demo["plot"], demoPhase=phase)

    def finish_demo(self, phase):
        self.control.command("cleaning_mode", {"mode": self.settings["cleaningMode"]})
        self.demo_phase(phase)

    def advance_demo(self):
        if not self.demo or self.demo["phase"] not in ("irrigate", "detect", "clean", "reopen"):
            return
        c = self.control
        key, phase = self.demo["plot"], self.demo["phase"]
        plot = c.plots[key]
        age = c.time - self.demo["phaseAtS"]
        if c.hold:
            self.finish_demo("interrupted")
        elif plot.motion_fault or plot.job == "retry_required" or c.time > 65:
            self.finish_demo("failed")
        elif phase == "irrigate" and plot.flow > .045 and age >= 3:
            c.command("inject_debris", {"plot": key, "occlusion": .94, "persistent": False})
            self.demo_phase("detect")
        elif phase == "detect" and plot.obstructed:
            self.demo_phase("clean")
        elif phase == "clean" and c.bin_count and not plot.obstructed:
            self.demo_phase("reopen")
        elif phase == "reopen" and (plot.flow > .045 or not plot.demand or age >= 4):
            self.finish_demo("complete")
        elif phase in ("irrigate", "detect") and age >= 10:
            self.finish_demo("failed")

    def record(self, event):
        self.archive.event(event)
        if self.bridge:
            self.bridge.record(event)

    def process_commands(self):
        if not self.bridge:
            return False
        lost, commands = self.bridge.drain()
        if lost:
            self.paused, self.reset_pending = False, False
            self.demo_request = None
            self.control.trip("operator_link_lost")
        for command in commands:
            request_id = command["requestId"]
            try:
                self.bridge.check_current(command)
                self.dispatch(command["action"], command["args"])
            except (ValueError, OSError) as exc:
                self.bridge.finish(request_id, "rejected", self.control.tick, str(exc))
                result = "rejected"
            else:
                self.bridge.finish(request_id, "applied", self.control.tick)
                result = "applied"
            self.control.event("operator", "command", requestId=request_id, action=command["action"],
                               args=command["args"], result=result)
        return lost or bool(commands)

    def pump(self):
        """Process control traffic without advancing the paused simulation clock."""
        changed = self.process_commands()
        if changed or self.paused and time.monotonic() >= self.next_wall_publish:
            self.publish()

    def publish(self):
        snapshot = self.control.snapshot()
        snapshot.update(
            apiVersion=1, runId=self.archive.path.name, engine=self.kind, publishedAt=time.time(),
            cameraAvailable=self.bridge is not None and self.bridge.camera is not None,
            cameraFrame=self.bridge.camera_info if self.bridge else None,
            transport={"paused": self.paused, "speed": self.speed, "resetting": self.reset_pending},
            settings=self.settings, demonstration=self.demo, limits={"maxInflowLps": self.cfg["source"]["maxInflowLps"],
                                           "homeXM": self.cfg["motion"]["homeX"], "maxXM": self.cfg["motion"]["maxX"],
                                           "maxDepthM": self.cfg["motion"]["maxZ"]},
        )
        if self.bridge:
            self.bridge.publish(snapshot)
        if self.settings != self.archived_settings:
            atomic_json(self.archive.path / "settings.json", {
                "schemaVersion": 1, "runId": self.archive.path.name, "settings": self.settings,
            })
            self.archived_settings = deepcopy(self.settings)
        if int(self.control.time) != self.last_sample:
            self.archive.sample(snapshot)
            self.last_sample = int(self.control.time)
            self.last_sample_tick = self.control.tick
        self.next_publish = self.control.time + 1 / self.cfg["server"]["snapshotHz"]
        self.next_wall_publish = time.monotonic() + 1 / self.cfg["server"]["snapshotHz"]
        return snapshot

    def step(self, position):
        self.control.position = position
        changed = self.process_commands()
        if self.paused:
            if changed:
                self.publish()
            return self.control.target
        target = self.control.step(position)
        self.advance_demo()
        if self.reset_pending:
            if self.control.hold:
                self.reset_pending = False
                self.demo_request = None
            elif all(self.control.gate_closed(key) for key in self.control.plots):
                path = new_run(self.kind)
                old = self.archive.path.name
                self.control.event("operator", "run_reset", nextRunId=path.name)
                self.close("operator_reset")
                self.bridge.rotate(path)
                self.reset_pending, self.speed = False, 1
                demo_key, self.demo_request = self.demo_request, None
                self.demo = None
                if demo_key:
                    overrides = {
                        "storageL": self.cfg["source"]["capacityL"],
                        "sourceInflowLps": min(18, self.cfg["source"]["maxInflowLps"]),
                        "initialChargeWh": self.cfg["power"]["capacityWh"],
                        "sunRatio": .8,
                        "moisturePct": {key: max(0, p["startPct"] - 20) if key == demo_key else 100
                                        for key, p in self.settings["plots"].items()},
                    }
                    self.new_session(path, overrides, previous=old, position=position)
                    self.control.command("cleaning_mode", {"mode": "automatic"})
                    self.demo = {"plot": demo_key}
                    self.demo_phase("irrigate")
                    self.publish()
                else:
                    self.new_session(path, previous=old, position=position)
                return self.control.target
        if changed or self.control.time >= self.next_publish:
            self.publish()
        return target

    def close(self, reason):
        snapshot = self.publish()
        if self.last_sample_tick != self.control.tick:
            self.archive.sample(snapshot)
        self.archive.close(reason)
