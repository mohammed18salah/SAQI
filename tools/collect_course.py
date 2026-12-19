"""Collect audited Webots runs and build the offline evidence index and plots."""

import argparse
import csv
import json
from pathlib import Path
from shutil import copy2
import sys
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / "course"
EVIDENCE = COURSE / "evidence"
SCENARIOS = ("checks", "mixed-auto", "mixed-manual", "limited-auto", "limited-manual")


def read(path):
    return json.loads(path.read_bytes())


def choose(case):
    for run in sorted((ROOT / "runs").glob(f"*-webots-lab-{case}-*"), reverse=True):
        report = run / "lab-results.json"
        if report.is_file():
            data = read(report)
            if data["status"] == "PASS" and data["engine"] == "webots" and data["case"] == case:
                return run, data
    raise FileNotFoundError(f"no passing new Webots run for {case}")


def copy_lab(run, report):
    dest = EVIDENCE / run.name
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("run.json", "settings.json", "snapshot.json", "events.jsonl", "telemetry.csv",
                 "motion-and-balance.csv", "console.log", "lab-results.json"):
        copy2(run / name, dest / name)
    if report["case"] == "checks":
        for name in ("overview.png", "B-rake-webots.png", "D-rake-webots.png"):
            copy2(run / name, dest / name)
        for frame in (report["results"]["cleaning"]["approvedB"]["frame"],
                      report["results"]["cleaning"]["secondCamera"]):
            assert sha256((dest/frame["file"]).read_bytes()).hexdigest() == frame["sha256"]


def copy_browser(source, run):
    frames = EVIDENCE / "browser"
    frames.mkdir(exist_ok=True)
    for name in ("browser.log", "01-3d-webots-data.png", "02-overhead-webots-data.png", "03-live-camera-B.png",
                 "03-live-camera-D.png", "04-approval.png", "05-low-water.png", "06-cleaning-verified.png",
                 "07-english.png", "camera-B-raw.png", "camera-D-raw.png", "mobile-390x844.png"):
        copy2(source / name, frames / name)
    for name in ("run.json", "events.jsonl", "telemetry.csv", "console.log", "snapshot.json"):
        copy2(run / name, frames / name)
    reset = next((json.loads(line)["nextRunId"] for line in (run/"events.jsonl").read_text(encoding="utf-8").splitlines()
                  if json.loads(line)["event"] == "run_reset"), None)
    if reset:
        after = frames / "after-reset"
        after.mkdir(exist_ok=True)
        for name in ("run.json", "snapshot.json", "settings.json", "events.jsonl"):
            copy2(ROOT / "runs" / reset / name, after / name)
    return {"runId":run.name,"resetRunId":reset,"log":"evidence/browser/browser.log"}


def figure(data):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.spines.top":False,
                         "axes.spines.right":False,"axes.labelcolor":"#254646","text.color":"#142424"})
    path = COURSE / "figures"
    path.mkdir(exist_ok=True)
    check = data["checks"]
    rows = check["results"]["hysteresis"]
    marks = ["Dry","Rising","Wet","Falling","Edited"]
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(9,4.45), layout="constrained")
    axes[0].plot(marks, [r["moisturePct"] for r in rows], 'o-', color="#067a78", linewidth=2.6)
    axes[0].axhspan(34,63,color="#d4eee8", alpha=.55)
    axes[0].set_ylabel("Moisture (%)")
    axes[0].set_title("Plot A demand retained the previous state inside the 34–63% band", loc="left",weight="bold")
    axes[1].plot(marks, [100*r["gateM"]/.65 for r in rows], 'o-', color="#9a5219",linewidth=2.6)
    axes[1].set_ylabel("Gate feedback (% stroke)")
    axes[1].set_xlabel("Recorded checkpoints in simulation order")
    fig.savefig(path/"hysteresis.png",dpi=150)
    plt.close(fig)

    rows = data["comparison"]
    fig, ax = plt.subplots(figsize=(8.6,3.7),layout="constrained")
    for i, condition in enumerate(("mixed","limited")):
        for j, policy in enumerate(("automatic","manual")):
            row = next(r for r in rows if r["condition"] == condition and r["policy"] == policy)
            x = i + (j-.5)*.29
            volume = sum(p["deliveredL"] for p in row["plots"].values())
            ax.bar(x,volume,.26,color=("#147e73","#ae652d")[j],label=policy.capitalize() if i == 0 else None)
            ax.text(x,volume+13,f"{volume:.0f}",ha="center",weight="bold")
    ax.set_xticks((0,1),("Mixed moisture","Limited source"))
    ax.set_ylabel("Delivered volume in 60 s (L)")
    ax.set_ylim(0,860)
    ax.legend(loc="upper center",ncol=2,frameon=False)
    ax.set_title("Delivered volume by starting condition",loc="left",weight="bold")
    fig.savefig(path/"paired-delivery.png",dpi=150)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--browser-run", required=True)
    p.add_argument("--browser-evidence", required=True, type=Path)
    args = p.parse_args()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    bundle = {"comparison": []}
    for case in SCENARIOS:
        run, data = choose(case)
        copy_lab(run, data)
        if case == "checks":
            bundle["checks"] = data
        else:
            comparison = data["results"]["comparison"]
            bundle["comparison"].append({"runId":run.name, **comparison,
                                         "policy": "automatic" if comparison["policy"] == "auto" else "manual"})
    bundle["browser"] = copy_browser(args.browser_evidence, ROOT/"runs"/args.browser_run)
    (COURSE/"observations.json").write_text(json.dumps(bundle, indent=2, ensure_ascii=False)+"\n",encoding="utf-8")
    with (COURSE/"paired-results.csv").open("w",newline="",encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(("runId","condition","policy","plot","deliveredL","targetL","deficitL","endMoisturePct",
                         "overflowL","generatedWh","servedLoadWh","approvalDelayS","disposedS","outcome","clearS"))
        for r in bundle["comparison"]:
            for key, plot in r["plots"].items():
                writer.writerow([r["runId"],r["condition"],r["policy"],key,*plot.values(),r["water"]["returnedL"],
                                 r["power"]["generatedWh"],r["power"]["servedLoadWh"],r["approvalDelayS"],
                                 r["alarmToDisposalS"],r["verificationOutcome"],r["alarmToClearS"]])
    figure(bundle)
    for r in bundle["comparison"]:
        print(r["runId"], round(r["water"]["deliveredL"],2), round(r["power"]["servedLoadWh"],4),r["verificationOutcome"])


if __name__ == "__main__":
    main()

