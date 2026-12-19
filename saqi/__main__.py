import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path
from threading import Thread
from urllib.request import urlopen

from .api import Bridge, start_server
from .config import ROOT, load_config, number, validated_inputs
from .runtime import PortablePlant, Runtime, atomic_json, new_run, open_dashboard
from .settings import settings_path


def find_webots():
    if os.environ.get("WEBOTS_HOME"):
        root = Path(os.environ["WEBOTS_HOME"])
        for candidate in (root / "msys64/mingw64/bin/webots.exe", root / "webots.exe"):
            if candidate.is_file():
                return candidate
    for name in ("webots.exe", "webots"):
        if found := shutil.which(name):
            return Path(found)
    for var, subdir in (("ProgramFiles", ""), ("ProgramFiles", "Cyberbotics"),
                        ("ProgramFiles(x86)", ""), ("LOCALAPPDATA", "Programs")):
        if os.environ.get(var):
            candidate = Path(os.environ[var]) / subdir / "Webots/msys64/mingw64/bin/webots.exe"
            if candidate.is_file():
                return candidate
    # The Desktop known folder can be redirected to OneDrive.
    query = r"""
$desktopPaths = @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:USERPROFILE 'Desktop'))
Get-ChildItem Env:OneDrive* | ForEach-Object { $desktopPaths += (Join-Path $_.Value 'Desktop') }
$shell = New-Object -ComObject WScript.Shell
$desktopPaths | Select-Object -Unique | ForEach-Object {
  $link = Join-Path $_ 'Webots.lnk'
  if (Test-Path -LiteralPath $link) { $shell.CreateShortcut($link).TargetPath }
}
"""
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query],
                                capture_output=True, text=True, timeout=12, check=False)
        for line in result.stdout.splitlines():
            target = Path(line.strip())
            console = target.with_name("webots.exe")
            if console.is_file():
                return console
            if target.name.lower() in ("webotsw.exe", "webots.exe") and target.is_file():
                return target
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


def run_webots(cfg, args, overrides):
    scripted = args.smoke or args.lab is not None
    executable = find_webots()
    if executable is None:
        raise ValueError("Webots was not found. Standalone is available with python -m saqi standalone")
    env = os.environ.copy()
    env.update(PYTHONUNBUFFERED="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
    binary_dir = executable.parent
    if binary_dir.name == "bin" and binary_dir.parent.name == "mingw64":
        env["WEBOTS_HOME"] = str(binary_dir.parents[2])
    version = subprocess.run([str(executable), "--version"], cwd=binary_dir, env=env,
                             capture_output=True, text=True, timeout=15, check=False)
    banner = next((line.strip() for line in version.stdout.splitlines() if "Webots version:" in line), "")
    if not banner:
        banner = "Webots version: unavailable from launcher"
    world = ROOT / "worlds" / "saqi.wbt"
    if scripted:
        from tools.build_world import build
        if world.read_text(encoding="utf-8") != build(cfg):
            raise ValueError("Generated world is stale. Run python tools/build_world.py")
    label = f"webots-lab-{args.lab}" if args.lab else "webots-acceptance" if args.smoke else "webots"
    run = new_run(label)
    run_world = run / "worlds" / world.name
    run_world.parent.mkdir()
    shutil.copy2(world, run_world)
    controller = cfg["identity"]["controller"]
    shutil.copytree(ROOT / "controllers" / controller, run / "controllers" / controller,
                    ignore=shutil.ignore_patterns("__pycache__"))
    env.update(SAQI_RUN_DIR=str(run), SAQI_PORT=str(args.port), SAQI_OVERRIDES=json.dumps(overrides),
               SAQI_PROJECT_ROOT=str(ROOT), SAQI_WEBOTS_VERSION=banner.removeprefix("Webots version: "),
               SAQI_WEBOTS_SMOKE=str(int(args.smoke)), SAQI_SECONDS=str(args.seconds or ""),
               SAQI_LAB_CASE=args.lab or "", SAQI_WORLD_SHA256=sha256(world.read_bytes()).hexdigest())
    mode = "fast"
    cmd = [str(executable), f"--mode={mode}", "--stdout", "--stderr"]
    if not args.window:
        cmd.extend(("--batch", "--minimize", "--no-rendering"))
    cmd.append(str(run_world))
    print(f"{banner} | launcher Python {sys.version.split()[0]}", flush=True)
    print(f"Archive {run.relative_to(ROOT)}", flush=True)
    if not scripted:
        print("Waiting for the Webots controller and dashboard...", flush=True)
    log = run / "console.log"
    with log.open("wb") as output:
        output.write(f"{banner}\n".encode())
        output.flush()
        with subprocess.Popen(cmd, cwd=binary_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
            def record_console():
                for line in proc.stdout:
                    output.write(line)
                    output.flush()

            reader = Thread(target=record_console, name="Webots console", daemon=True)
            reader.start()
            try:
                if not scripted:
                    endpoint = run / "endpoint.json"
                    deadline = time.monotonic() + 45
                    while proc.poll() is None and time.monotonic() < deadline:
                        if endpoint.is_file():
                            url = json.loads(endpoint.read_bytes())["url"]
                            try:
                                with urlopen(url + "/api/v1/snapshot", timeout=1) as response:
                                    ready = json.load(response)["runId"] == run.name
                            except (OSError, ValueError, KeyError):
                                ready = False
                            if ready:
                                print(f"Dashboard {url}/", flush=True)
                                if args.open_browser:
                                    open_dashboard(url)
                                break
                        time.sleep(.2)
                    else:
                        if proc.poll() is None:
                            proc.terminate()
                        raise ValueError(f"Webots did not start the dashboard. See {log}")
                returncode = proc.wait(timeout=240 if scripted else None)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                proc.terminate()
                raise
            finally:
                reader.join(timeout=3)
    if args.lab:
        report = run / "lab-results.json"
        if report.is_file():
            data = json.loads(report.read_bytes())
            print(f"{data['status']} {data['case']} | {run.name}", flush=True)
            if data["status"] != "PASS":
                print(data.get("error", "see controller-error.log"), flush=True)
                return returncode or 1
        else:
            print("Missing Webots lab report. See console.log.", flush=True)
            return returncode or 1
    if args.smoke:
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.startswith(("Warning: setGeometry", "OpenGL error:")):
                print(line)
        report = run / "acceptance.json"
        if not report.is_file() or any(r["status"] == "FAIL" for r in json.loads(report.read_bytes())["results"]):
            return returncode or 1
    return returncode


def run_standalone(cfg, args, overrides):
    run = new_run("standalone-acceptance" if args.smoke else "standalone")
    bridge = Bridge(cfg, run)
    runtime = Runtime(cfg, "standalone", run, overrides, bridge)
    plant = PortablePlant(cfg)
    reason, server = "error", None

    def step():
        plant.apply(runtime.step(plant.position))
        return True

    try:
        print(f"SAQI standalone simulator | Python {sys.version.split()[0]} | {run.relative_to(ROOT)}", flush=True)
        if args.smoke:
            from tests.acceptance import run_acceptance
            run_acceptance(runtime, step)
            reason = "acceptance_passed"
        else:
            runtime.use_saved_settings(settings_path())
            server = start_server(bridge, args.port)
            url = f"http://127.0.0.1:{server.server_port}"
            print(f"Dashboard {url}", flush=True)
            atomic_json(run / "endpoint.json", {"url": url})
            if args.open_browser:
                open_dashboard(url)
            deadline = time.monotonic()
            while args.seconds is None or runtime.control.time < args.seconds:
                runtime.pump()
                if runtime.paused:
                    deadline = time.monotonic()
                    time.sleep(.025)
                    continue
                step()
                deadline = max(deadline, time.monotonic() - runtime.control.dt) + runtime.control.dt / runtime.speed
                time.sleep(max(0.0, deadline - time.monotonic()))
            reason = "duration_complete"
    except KeyboardInterrupt:
        reason = "operator_shutdown"
    finally:
        if server:
            server.shutdown()
            server.server_close()
        runtime.close(reason)
    return 0


def main():
    cfg = load_config()
    parser = argparse.ArgumentParser(description="SAQI irrigation robotics laboratory")
    parser.add_argument("engine", choices=("webots", "standalone"))
    parser.add_argument("--port", type=int, default=cfg["server"]["port"])
    parser.add_argument("--overrides-file", type=Path, help="Validated JSON startup inputs")
    parser.add_argument("--smoke", action="store_true", help="Run milestone acceptance and exit")
    parser.add_argument("--lab", choices=("checks", "mixed-auto", "mixed-manual", "limited-auto", "limited-manual"),
                        help="Run one fixed-tick Webots course experiment")
    parser.add_argument("--window", action="store_true", help="Show the interactive Webots 3D view")
    parser.add_argument("--open-browser", action="store_true", help="Open the dashboard when it is ready")
    parser.add_argument("--seconds", type=float, help="Exit an interactive run after this much simulation time")
    args = parser.parse_args()
    try:
        number(args.port, 0, 65535, "port")
        if args.lab and (args.engine != "webots" or args.smoke or args.window or args.seconds is not None
                         or args.overrides_file):
            raise ValueError("--lab uses a fresh scripted Webots run and its recorded fixture")
        if args.window and (args.engine != "webots" or args.smoke):
            raise ValueError("--window is for interactive Webots runs")
        if args.seconds is not None:
            number(args.seconds, cfg["clock"]["stepMs"] / 1000, 86400, "seconds")
            if args.smoke:
                raise ValueError("--seconds is for interactive runs")
        overrides = validated_inputs(
            cfg, json.loads(args.overrides_file.read_text(encoding="utf-8-sig")) if args.overrides_file else {},
            startup=True,
        )
        if args.smoke and overrides:
            raise ValueError("acceptance requires the recorded configuration defaults")
        start = run_webots if args.engine == "webots" else run_standalone
        return start(cfg, args, overrides)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"SAQI: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
