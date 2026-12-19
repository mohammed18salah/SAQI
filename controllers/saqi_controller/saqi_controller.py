import json
import os
import struct
import sys
import time
import traceback
import zlib
from math import isfinite
from pathlib import Path

from controller import Supervisor

sys.path.insert(0, os.environ.get("SAQI_PROJECT_ROOT", str(Path(__file__).resolve().parents[2])))
from saqi.api import Bridge, start_server
from saqi.config import load_config, validated_inputs
from saqi.control import Position, clamp
from saqi.runtime import Runtime, atomic_json, new_run
from saqi.settings import settings_path


def png_from_bgra(pixels, width, height):
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    rgb = bytearray(3 * width * height)
    rgb[0::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[0::4]
    stride = 3 * width
    scanlines = b"".join(b"\0" + rgb[i:i + stride] for i in range(0, len(rgb), stride))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(scanlines, level=1)) + chunk(b"IEND", b""))


class WebotsPlant:
    def __init__(self, robot, cfg):
        self.robot, self.cfg = robot, cfg
        self.step_ms = cfg["clock"]["stepMs"]
        if robot.getBasicTimeStep() != self.step_ms:
            raise RuntimeError("basicTimeStep differs from saqi.config.json")
        self.ids = [p["id"] for p in cfg["plots"]]
        self.motor = {}
        self.sensor = {}
        for axis, name, section, low, high in [
            ("x", "carriage x", "x", cfg["motion"]["homeX"], cfg["motion"]["maxX"]),
            ("z", "rake z", "z", 0, cfg["motion"]["maxZ"]),
            *((key, f"gate {key}", "gate", 0, cfg["motion"]["gateStrokeM"]) for key in self.ids),
        ]:
            motor, sensor = robot.getDevice(name + " motor"), robot.getDevice(name + " position")
            if abs(motor.getMinPosition() - low) > 1e-6 or abs(motor.getMaxPosition() - high) > 1e-6:
                raise RuntimeError(f"{name} travel differs from saqi.config.json")
            m = cfg["motion"]
            motor.setVelocity(m[section + "Mps"])
            motor.setAcceleration(m[section + "AccelMps2"])
            motor.setAvailableForce(m[section + "ForceN"])
            motor.setControlPID(m["positionKpPerS"], 0, 0)
            motor.setPosition(low)
            sensor.enable(self.step_ms)
            self.motor[axis], self.sensor[axis] = motor, sensor
        self.camera = robot.getDevice(cfg["identity"]["camera"])
        camera_config = cfg["camera"]
        if (self.camera.getWidth(), self.camera.getHeight()) != (camera_config["width"], camera_config["height"]):
            raise RuntimeError("camera resolution differs from saqi.config.json")
        self.camera.enable(self.step_ms * max(1, round(1000 / self.step_ms / cfg["server"]["cameraHz"])))
        self.header = self.translation("HEADER_WATER")
        self.bin = self.translation("BIN_DEBRIS")
        self.debris = {key: self.translation(f"DEBRIS_{key}") for key in self.ids}
        self.branch = {key: self.translation(f"BRANCH_{key}") for key in self.ids}
        self.markers = {key: [self.translation(f"FLOW_{key}_{lane}") for lane in range(3)] for key in self.ids}
        self.view = robot.getFromDef("OVERVIEW")
        self.overview = (self.view.getField("position").getSFVec3f(), self.view.getField("orientation").getSFRotation())
        self.home = robot.getFromDef("HOME_PRESET")

    def translation(self, name):
        field = self.robot.getFromDef(name).getField("translation")
        if field is None:
            raise RuntimeError(f"missing translation for {name}")
        return field

    def feedback(self):
        return Position({key: self.sensor[key].getValue() for key in self.ids},
                        self.sensor["x"].getValue(), self.sensor["z"].getValue())

    def apply(self, target):
        for key, value in {**target.gates, "x": target.x, "z": target.z}.items():
            if isfinite(value):
                self.motor[key].setPosition(value)
            else:
                self.motor[key].setVelocity(0)
        for key in ("x", "z"):
            velocity = 0 if target.hold_gantry else self.cfg["motion"][key + "Mps"]
            self.motor[key].setVelocity(velocity if isfinite(getattr(target, key)) else 0)

    def capture(self, camera):
        raw = camera.getImage()
        if raw and len(set(raw[::256])) > 4:
            return png_from_bgra(raw, camera.getWidth(), camera.getHeight())
        return None

    def decorate(self, control):
        self.header.setSFVec3f([6.34, -1.47, .106 + control.head * .90])
        for key, plot in control.plots.items():
            translation = self.debris[key]
            x = plot.spec["xM"]
            if control.cargo == key:
                translation.setSFVec3f([control.position.x, -.20, 1.47 - control.position.z])
            else:
                translation.setSFVec3f([x, -.20, .15 + .18 * plot.debris if plot.debris > 0 else -10])
            wet = clamp(plot.flow / plot.spec["capacityLps"], 0, 1)
            surface = .101 + .17 * wet
            self.branch[key].setSFVec3f([x, 2.93, surface])
            for lane, marker in enumerate(self.markers[key]):
                y = .91 + (control.time * (.45 + 1.3 * wet) + lane * 1.31) % 4.02
                marker.setSFVec3f([x + (lane - 1) * .29, y, surface + .013 if wet > .005 else -10])
        self.bin.setSFVec3f([0, -.09, .31 if control.bin_count else -10])
        if control.phase in ("lower", "rake", "verify") and control.active:
            title = f"Gate {control.active}  |  {control.phase}"
        else:
            title = f"SAQI  |  {control.phase}"
        self.robot.setLabel(0, title, .015, .025, .064, 0x183239, 0, "Arial")
        self.robot.setLabel(1, "1 Overview   2 Home", .015, .092, .038, 0x183239, 0, "Arial")

    def keyboard(self, code):
        if code not in (ord("1"), ord("2")):
            return
        if code == ord("1"):
            position, rotation = self.overview
        else:
            position = self.home.getField("translation").getSFVec3f()
            rotation = self.home.getField("rotation").getSFRotation()
        self.view.getField("position").setSFVec3f(position)
        self.view.getField("orientation").setSFRotation(rotation)


def main():
    robot = Supervisor()
    cfg = load_config()
    run = Path(os.environ["SAQI_RUN_DIR"]) if "SAQI_RUN_DIR" in os.environ else new_run("webots")
    overrides = validated_inputs(cfg, json.loads(os.environ.get("SAQI_OVERRIDES", "{}")), startup=True)
    lab_case = os.environ.get("SAQI_LAB_CASE")
    details = {"webotsVersion": os.environ.get("SAQI_WEBOTS_VERSION", "R2025a world target"),
               "worldSha256": os.environ.get("SAQI_WORLD_SHA256")}
    if lab_case:
        from tests.course_lab import load_case
        plan, overrides = load_case(lab_case)
        overrides = validated_inputs(cfg, overrides, startup=True)
        details.update(labCase=lab_case, labPlan=plan)
    port = int(os.environ.get("SAQI_PORT", cfg["server"]["port"]))
    bridge = Bridge(cfg, run)
    runtime = Runtime(cfg, "webots", run, overrides, bridge, details)
    server = None
    reason = "controller_error"
    smoke = os.environ.get("SAQI_WEBOTS_SMOKE") == "1"
    try:
        plant = WebotsPlant(robot, cfg)
        if not (smoke or lab_case):
            runtime.use_saved_settings(settings_path())
            server = start_server(bridge, port)
        keyboard = robot.getKeyboard()
        keyboard.enable(plant.step_ms)
        print(f"SAQI Webots controller | Python {sys.version.split()[0]} | {run.name}", flush=True)
        if server:
            url = f"http://127.0.0.1:{server.server_port}"
            print(f"Dashboard {url}", flush=True)
            atomic_json(run / "endpoint.json", {"url": url})
        next_visual = 0.0
        last_frame = None
        visual_run = run.name
        overview_camera = robot.getDevice(cfg["identity"]["overviewCamera"]) if smoke or lab_case == "checks" else None
        if overview_camera:
            overview_camera.enable(plant.step_ms)

        def step():
            nonlocal next_visual, last_frame, overview_camera, visual_run
            if robot.step(plant.step_ms) == -1:
                return False
            plant.apply(runtime.step(plant.feedback()))
            if runtime.archive.path.name != visual_run:
                visual_run = runtime.archive.path.name
                next_visual = 0.0
                if server:
                    atomic_json(runtime.archive.path / "endpoint.json", {"url": url})
            if runtime.control.time >= next_visual:
                plant.decorate(runtime.control)
                frame = plant.capture(plant.camera)
                if frame is not None:
                    last_frame = frame
                    bridge.publish_camera(frame, runtime.control)
                next_visual = runtime.control.time + 1 / cfg["server"]["cameraHz"]
            if overview_camera and runtime.control.time > .15:
                frame = plant.capture(overview_camera)
                if frame is not None:
                    (run / "overview.png").write_bytes(frame)
                    overview_camera.disable()
                    overview_camera = None
            plant.keyboard(keyboard.getKey())
            return True

        if lab_case:
            from tests.course_lab import execute
            execute(runtime, step, plant, lab_case, plan)
            reason = "lab_passed"
        elif smoke:
            from tests.acceptance import run_acceptance
            run_acceptance(runtime, step, frame=lambda: last_frame)
            if not (run / "overview.png").exists():
                raise RuntimeError("Webots overview frame unavailable")
            reason = "acceptance_passed"
        else:
            duration = float(os.environ["SAQI_SECONDS"]) if os.environ.get("SAQI_SECONDS") else None
            deadline = time.monotonic()
            while duration is None or runtime.control.time < duration:
                runtime.pump()
                if runtime.paused:
                    deadline = time.monotonic()
                    time.sleep(.025)
                    continue
                if not step():
                    break
                deadline = max(deadline, time.monotonic() - runtime.control.dt) + runtime.control.dt / runtime.speed
                time.sleep(max(0, deadline - time.monotonic()))
            reason = "controller_stopped"
    except Exception:
        traceback.print_exc()
        (run / "controller-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        if smoke or "SAQI_RUN_DIR" in os.environ:
            runtime.close(reason)
            robot.simulationQuit(1)
            return
        raise
    finally:
        if not runtime.archive.events.closed:
            runtime.close(reason)
        if server:
            server.shutdown()
            server.server_close()
    if smoke or lab_case or os.environ.get("SAQI_SECONDS"):
        robot.simulationQuit(0)


if __name__ == "__main__":
    main()
