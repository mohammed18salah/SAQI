"""Create and validate the portable Windows course bundle."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT/"course"
ARCHIVE = ROOT/"SAQI-offline-course.zip"
BUNDLE = "SAQI Robotics Lab"
FILES = ("README.md","LICENSE","START-HERE.md","ASSET-NOTICES.md","Start-Webots.cmd","Start-Independent.cmd","saqi.config.json",
         "saqi.schema.json","saqi.lab.json","worlds/saqi.wbt")
DIRS = ("saqi","controllers","tests","tools","course","docs")
PRIVATE_FILES = {ROOT/"saqi"/"ui"/"scene.js"}


def pack():
    """Include selected project files and only the new course evidence."""
    all_files = [ROOT/name for name in FILES]
    all_files.extend(path for folder in DIRS for path in (ROOT/folder).rglob("*")
                     if path.is_file() and path not in PRIVATE_FILES
                     and "__pycache__" not in path.parts and not path.name.startswith("."))
    for f in ("SAQI-Lab-Guide.ar.pdf","SAQI-Technical-Report.en.pdf","SAQI-Robotics-Lab.en.pptx",
              "observations.json","paired-results.csv"):
        if not (COURSE/f).is_file():
            raise FileNotFoundError(COURSE/f)
    temporary = ARCHIVE.with_suffix(".tmp")
    with ZipFile(temporary,"w",ZIP_DEFLATED,compresslevel=7) as archive:
        for path in sorted(all_files):
            archive.write(path, BUNDLE+"/"+path.relative_to(ROOT).as_posix())
    with ZipFile(temporary) as archive:
        assert archive.testzip() is None
        count = len(archive.namelist())
    temporary.replace(ARCHIVE)
    print(f"{ARCHIVE.name}: {count} files, {ARCHIVE.stat().st_size:,} bytes")


def wait_endpoint(folder, engine, process):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline and process.poll() is None:
        for run in (folder/"runs").glob(f"*-{engine}-*"):
            endpoint = run/"endpoint.json"
            if endpoint.exists():
                url = json.loads(endpoint.read_bytes())["url"]
                try:
                    with urlopen(url+"/api/v1/snapshot",timeout=2) as response:
                        state = json.load(response)
                    with urlopen(url+"/",timeout=2) as response:
                        assert b"locale.js" in response.read()
                    if engine == "webots":
                        with urlopen(url+"/api/v1/camera.png",timeout=2) as response:
                            frame = response.read()
                            assert frame[:8] == bytes.fromhex("89504e470d0a1a0a")
                            assert float(response.headers["X-SAQI-Captured"]) > 0
                    else:
                        assert state["cameraAvailable"] is False
                    assert state["engine"] == engine
                    return {"runId":state["runId"],"engine":engine,"tick":state["tick"],
                            "camera":state["cameraAvailable"]}
                except (OSError, URLError):
                    continue
        time.sleep(.25)
    raise RuntimeError(f"{engine} did not serve the extracted dashboard")


def verify():
    stage = ROOT/"runs"/f"Extracted Course Test {uuid4().hex[:8]}"
    stage.mkdir(parents=True)
    with ZipFile(ARCHIVE) as archive:
        archive.extractall(stage)
    folder = stage/BUNDLE
    assert " " in folder.name and " " in stage.name
    env = os.environ.copy()
    env.pop("SAQI_SETTINGS_FILE",None)
    env.update(SAQI_NO_BROWSER="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    checks=[]
    for name, engine in (("Start-Independent.cmd","standalone"),("Start-Webots.cmd","webots")):
        log = stage/(engine+"-launch.log")
        with log.open("wb") as output:
            with subprocess.Popen(["cmd.exe","/d","/c",name,"--seconds","7"],cwd=folder,env=env,
                                  stdout=output,stderr=subprocess.STDOUT) as process:
                try:
                    check=wait_endpoint(folder,engine,process)
                    assert process.wait(timeout=25)==0
                except Exception:
                    if process.poll() is None:
                        process.terminate()
                    raise
        checks.append(check)
        print(f"PASS {name} from an extracted directory with spaces · {check['runId']}",flush=True)
    result=subprocess.run(["cmd.exe","/d","/c","Start-Webots.cmd","--lab","checks"],
                          cwd=folder,env=env,capture_output=True,timeout=100,check=True)
    (stage/"extracted-webots-checks.log").write_bytes(result.stdout+result.stderr)
    run=max((folder/"runs").glob("*-webots-lab-checks-*"))
    check=json.loads((run/"lab-results.json").read_bytes())
    assert check["status"]=="PASS" and check["engine"]=="webots"
    manifest={"archive":ARCHIVE.name,"testedArchiveSha256":sha256(ARCHIVE.read_bytes()).hexdigest(),
              "extractedIn":str(stage.relative_to(ROOT)).replace("\\","/"),"launches":checks,
              "webotsLab":{"runId":run.name,"ticks":check["checkedTicks"],
                           "maxWaterResidualL":check["maxWaterResidualL"],"maxEnergyResidualWh":check["maxEnergyResidualWh"]}}
    (COURSE/"extraction-verification.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print(f"PASS extracted fixed-tick Webots lab · {run.name}",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    pack()
    if args.verify:
        verify()
        pack()

