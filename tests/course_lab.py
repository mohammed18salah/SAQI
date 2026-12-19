"""Fixed-tick experiments using the actual Webots plant and archived commands."""

import csv
from copy import deepcopy
from hashlib import sha256
import json
from math import isclose

from saqi.config import ROOT
from saqi.runtime import atomic_json


def load_case(case):
    plan = json.loads((ROOT / "saqi.lab.json").read_bytes())
    if case == "checks":
        return plan, plan["checks"]["initial"]
    condition, _ = case.split("-")
    return plan, plan["comparison"]["conditions"][condition]


def require(ok, message):
    if not ok:
        raise AssertionError(message)


class Experiment:
    def __init__(self, runtime, step, plant, trace, plan):
        self.runtime, self.step, self.plant, self.trace, self.plan = runtime, step, plant, trace, plan
        self.c = runtime.control
        self.run = runtime.archive.path
        self.results, self.events = {}, []
        self.max_water = self.max_energy = 0.0
        self.start_emit = self.c.emit
        self.c.emit = self.record

    def record(self, event):
        self.events.append(event)
        self.start_emit(event)

    def emit(self, event, **details):
        self.c.event("course_lab", event, **details)

    def advance(self, count=1):
        for _ in range(count):
            require(self.step(), "Webots finished before the experiment")
            c = self.c
            s = c.snapshot()
            w, p, bot = s["water"], s["power"], s["cleaner"]
            water_error, energy_error = abs(w["balanceErrorL"]), abs(p["balanceErrorWh"])
            self.max_water, self.max_energy = max(self.max_water, water_error), max(self.max_energy, energy_error)
            require(water_error <= self.plan["checks"]["waterToleranceL"], "water ledger diverged")
            require(energy_error <= self.plan["checks"]["energyToleranceWh"], "energy ledger diverged")
            require(0 <= w["storageL"] <= w["capacityL"] and 0 <= p["batteryWh"] <= p["capacityWh"],
                    "negative or excessive stored resource")
            if bot["phase"] in ("lower", "rake"):
                branch = c.plots[c.active]
                require(c.gate_closed(c.active) and branch.flow <= c.clean["quietLps"], "rake interlock failed")
                require(abs(c.position.x - branch.spec["xM"]) <= c.motion["xToleranceM"], "rake misaligned")
            self.trace.writerow([s["tick"], s["timeS"], self.plant.robot.getTime(),
                                 bot["phase"], bot["active"], bot["xM"], bot["zDownM"], w["state"], w["storageL"],
                                 w["inletL"], w["overrideNetL"], w["deliveredL"], w["returnedL"], w["balanceErrorL"],
                                 p["batteryWh"], p["generatedWh"], p["servedLoadWh"], p["curtailedWh"],
                                 p["overrideNetWh"], p["balanceErrorWh"],
                                 *[v for plot in s["plots"] for v in (
                                     plot["gateM"], plot["moisturePct"], plot["requestedLps"], plot["measuredLps"],
                                     plot["screen"]["occlusion"], plot["screen"]["deltaM"], plot["demand"],
                                     plot["screen"]["job"], plot["motionFault"])]])
    
    def dwell(self, seconds):
        self.advance(round(seconds / self.c.dt))

    def until(self, test, seconds, label):
        if test():
            return
        for _ in range(round(seconds / self.c.dt)):
            self.advance()
            if test():
                return
        raise AssertionError(f"{label} at tick {self.c.tick}, phase {self.c.phase}, x={self.c.position.x:.3f}, "
                             f"z={self.c.position.z:.3f}, water={self.c.storage:.3f}, gates={self.c.position.gates}, "
                             f"jobs={[(k,p.job) for k,p in self.c.plots.items()]}")

    def command(self, action, reject=False, **args):
        self.emit("command", action=action, args=args)
        try:
            self.runtime.dispatch(action, args)
        except ValueError as error:
            self.emit("command_rejected", action=action, reason=str(error))
            if not reject:
                raise
        else:
            require(not reject, f"invalid {action} was accepted")

    def reading(self, key):
        c = self.c
        p = c.plots[key]
        return {"tick": c.tick, "timeS": c.time, "gateM": c.position.gates[key],
                "moisturePct": p.moisture, "demand": p.demand, "requestedLps": p.requested,
                "deliveredLps": p.flow, "headM": c.head, "availableLps": c.supply}

    def capture(self, name, predicate):
        bridge = self.runtime.bridge
        previous = bridge.camera_info["sequence"] if bridge.camera_info else 0
        self.until(lambda: bridge.camera_info and bridge.camera_info["sequence"] > previous
                   and predicate(bridge.camera_info), 1.3, f"camera frame {name}")
        path = self.run / f"{name}.png"
        path.write_bytes(bridge.camera)
        evidence = {"file": path.name, "sha256": sha256(bridge.camera).hexdigest(), **bridge.camera_info}
        self.emit("camera_saved", **evidence)
        return evidence

    def blockage(self, key, stuck=False):
        self.command("inject_debris", plot=key, occlusion=.93, persistent=stuck)

    def wet(self, *plots):
        self.command("inject_inputs", moisturePct=dict.fromkeys(plots, 78))

    def reopen(self, key):
        self.command("inject_inputs", moisturePct={key: 24})

    def results_checks(self):
        c, plan = self.c, self.plan["checks"]
        A, B, C, D = c.plots.values()
        opened = lambda key: c.position.gates[key] > .045
        idle = lambda: c.phase == "idle" and c.active is None
        all_closed = lambda: all(c.gate_closed(key) for key in c.plots)
        self.until(lambda: opened("A"), 5, "dry gate A never opened")
        require(all(c.gate_closed(k) for k in "BCD"), "wet gate opened")
        hysteresis = [self.reading("A")]
        self.command("inject_inputs", moisturePct={"A": 48})
        self.dwell(.5)
        hysteresis.append(self.reading("A"))
        require(A.demand and opened("A"), "rising deadband dropped demand")
        self.wet("A")
        self.until(all_closed, 5, "wet gate closure")
        hysteresis.append(self.reading("A"))
        self.command("inject_inputs", moisturePct={"A": 48})
        self.dwell(.5)
        hysteresis.append(self.reading("A"))
        require(not A.demand and c.gate_closed("A"), "falling deadband restored demand")
        settings = deepcopy(self.runtime.settings)
        settings["plots"]["A"].update(startPct=50, stopPct=70)
        settings["source"]["headerMaxLps"] = plan["ratioTestOutletLps"]
        for key, share in plan["shares"].items():
            settings["plots"][key]["sharePct"] = share
        self.command("apply_settings", **settings)
        self.until(lambda: A.demand and opened("A"), 5, "live threshold edit")
        hysteresis.append(self.reading("A"))
        before = deepcopy(self.runtime.settings)
        invalid = deepcopy(before)
        invalid["plots"]["A"]["startPct"] = 75
        invalid["plots"]["B"]["limitPct"] = 12
        self.command("apply_settings", reject=True, **invalid)
        invalid = deepcopy(before)
        invalid["plots"]["C"]["sharePct"] = 21
        invalid["plots"]["B"]["limitPct"] = 12
        self.command("apply_settings", reject=True, **invalid)
        require(self.runtime.settings == before and B.spec["limitPct"] == before["plots"]["B"]["limitPct"],
                "rejected settings were partially committed")
        self.results["hysteresis"] = hysteresis

        self.reopen("C")
        self.dwell(2.4)
        weights = {key: c.plots[key].requested / c.supply for key in "AC"}
        require(isclose(weights["A"], 35/55, abs_tol=1e-8) and isclose(weights["C"], 20/55, abs_tol=1e-8),
                "unconstrained active weights were not normalized")
        require(isclose(A.flow/(A.flow+C.flow), 35/55, abs_tol=.01), "measured opening did not follow ratio")
        weighted = {key: self.reading(key) for key in "AC"}
        self.wet("A")
        self.until(lambda: c.gate_closed("A"), 4, "A did not close during transfer")
        transferred = self.reading("C")
        require(transferred["requestedLps"] > weighted["C"]["requestedLps"], "remaining branch got no transfer")
        self.command("set_limit", plot="C", limitPct=20)
        self.until(lambda: abs(c.position.gates["C"] / c.motion["gateStrokeM"] - .20) < .002, 5, "C aperture cap")
        capped = self.reading("C")
        self.command("set_shares", sharePct={"A":55,"B":30,"C":0,"D":15})
        self.advance()
        require(C.flow == C.requested == 0, "zero share still delivered")
        self.command("irrigation_mode", mode="manual")
        self.command("manual_gate", plot="C", openingPct=14)
        self.until(lambda: C.flow > .3 and abs(c.position.gates["C"] / c.motion["gateStrokeM"] - .14) < .002,
                   4, "supervised override on zero share")
        manual = self.reading("C")
        self.wet(*"ABCD")
        self.until(all_closed, 5, "all-wet closure")
        require(sum(p.flow for p in c.plots.values()) == 0, "wet branches drew flow")
        self.command("apply_settings", **before)
        self.command("irrigation_mode", mode="automatic")
        self.results["allocation"] = {"normalized": weights, "weighted": weighted, "transferredC": transferred,
                                      "cappedC": capped, "manualC": manual, "allWetLps":0}

        for inlet in (6, 3, 1, 0):
            self.command("inject_inputs", sourceInflowLps=inlet)
            self.dwell(1)
        self.command("inject_inputs", storageL=118, moisturePct=dict.fromkeys(c.plots, 23))
        self.until(lambda: c.source_state == "cutoff", 22, "storage did not naturally cross cutoff")
        depleted = c.snapshot()["water"]
        self.dwell(.8)
        require(not any(p.flow or p.obstructed for p in c.plots.values()), "dry intake produced flow or blockage alarm")
        self.command("inject_inputs", storageL=219)
        self.dwell(.5)
        require(c.source_state == "cutoff", "cutoff released below restart threshold")
        self.command("inject_inputs", storageL=220)
        self.until(lambda: c.source_state == "normal" and A.flow > .1, 4, "source did not resume")
        recovered = c.snapshot()["water"]
        self.wet(*"ABCD")
        self.command("inject_inputs", storageL=800, sourceInflowLps=14)
        self.dwell(2)
        overflow = c.snapshot()["water"]
        require(overflow["returnedL"] > 25, "overflow ledger remained zero")
        self.command("inject_inputs", storageL=550, sourceInflowLps=9)
        self.results["water"] = {"cutoff":depleted,"restart":recovered,"overflow":overflow}

        self.command("cleaning_mode", mode="approval")
        self.blockage("B")
        self.until(lambda: B.job == "waiting_approval", 5, "B did not request approval")
        alarm = c.tick
        self.command("ack_alarm", plot="B")
        self.advance(plan["approvalDelayTicks"])
        require(idle() and c.position.x < .04 and B.obstructed and B.alarm_acknowledged and B.job == "waiting_approval",
                "acknowledgement dispatched or cleared the alarm")
        self.command("approve", plot="B")
        self.command("approve", plot="B", reject=True)
        self.until(lambda: c.phase == "rake", 25, "approved B did not reach rake phase")
        depth = {"xM":c.position.x,"zDownM":c.position.z,"gateM":c.position.gates["B"],
                 "flowLps":B.flow, "occlusion":B.occlusion, "differentialM":B.delta}
        frame = self.capture("B-rake-webots", lambda f: f["active"] == "B" and f["zDownM"] > 1.1)
        self.until(lambda: idle() and not B.obstructed, 28, "B did not clear and finish")
        first = {"scriptedApprovalS":plan["approvalDelayTicks"]*c.dt, "alarmTick":alarm,
                 "verifiedTick":c.tick, "depth":depth, "frame":frame, "binCount":c.bin_count,
                 "postOcclusion":B.occlusion,"postDifferentialM":B.delta}
        require(c.bin_count == 1 and c.position.x < .04 and c.position.z < .02, "B did not unload at home")
        self.command("cleaning_mode", mode="automatic")
        mark = len(self.events)
        self.blockage("B")
        self.blockage("D")
        self.until(lambda: c.active == "B" and D.job == "queued", 5, "automatic B and D were not queued FIFO")
        self.until(lambda: c.active == "D" and c.phase == "rake", 45, "D did not follow B")
        second_frame = self.capture("D-rake-webots", lambda f: f["active"] == "D" and f["zDownM"] > 1.1)
        self.until(lambda: idle() and not D.obstructed, 38, "D did not clear")
        queue = self.events[mark:]
        work = [event["plot"] for event in queue if event["event"] == "screen_verified"]
        require(work == ["B", "D"] and c.bin_count == 3, "duplicate or out-of-order completion")
        require(frame["sha256"] != second_frame["sha256"], "distinct stations produced the same camera frame")
        self.blockage("B", stuck=True)
        self.until(lambda: B.job == "retry_required", 46, "persistent screen had no retry latch")
        self.command("ack_alarm", plot="B")
        self.dwell(2)
        require(idle() and B.obstructed and B.isolated, "acknowledging a persistent screen released isolation")
        self.command("inject_debris", plot="B", occlusion=.93, persistent=False)
        self.command("retry", plot="B")
        self.until(lambda: idle() and not B.obstructed, 38, "acknowledged persistent screen retry failed")
        self.results["cleaning"] = {"approvedB":first, "automaticFIFO":work, "secondCamera":second_frame,
                                    "stuckAcknowledgedThenVerified":True,"binCount":c.bin_count}

        self.reopen("C")
        self.until(lambda: opened("C"), 5, "probe test requires moving C")
        self.command("inject_probe", plot="C", failed=True)
        self.until(lambda: c.gate_closed("C"), 5, "failed probe did not close the gate")
        require(C.flow == 0 and not C.probe_ok, "failed probe admitted irrigation")
        self.command("ack_alarm", plot="C")
        self.command("inject_probe", plot="C", failed=False)
        self.reopen("C")
        self.until(lambda: opened("C"), 5, "probe recovery")
        self.wet(*"ABCD")
        self.until(all_closed, 5, "stall test needs closed A")
        self.plant.motor["A"].setVelocity(0)
        stall_start = c.tick
        self.emit("native_motor_stall_injected", plot="A", velocityCapMps=0)
        self.reopen("A")
        self.until(lambda: A.motion_fault, 5, "stalled Webots actuator did not latch")
        stalled = self.reading("A")
        require(c.gate_closed("A") and A.isolated and A.flow == 0, "stalled branch was not isolated")
        self.command("ack_alarm", plot="A")
        self.plant.motor["A"].setVelocity(c.motion["gateMps"])
        self.emit("native_motor_stall_removed", plot="A", velocityCapMps=c.motion["gateMps"])
        self.dwell(.4)
        require(A.motion_fault and A.alarm_acknowledged, "alarm acknowledgement silently released motor fault")
        self.command("resume")
        self.until(lambda: opened("A") and not A.motion_fault, 5, "gate did not recover after reset")
        self.results["actuator"] = {"stall":stalled,"afterExplicitReset":self.reading("A"),"failedProbeClosed":True,
                                    "stallDetectionS":(stalled["tick"]-stall_start)*c.dt}

        self.wet(*"ABCD")
        self.command("inject_inputs", sunRatio=0, batteryWh=8.02)
        self.until(lambda: c.power_low, 10, "night idle draw did not reach reserve")
        night = c.snapshot()["power"]
        require(night["solarW"] == 0 and night["servedLoadWh"] > 0 and night["batteryWh"] <= 8, "night energy")
        self.command("inject_inputs", sunRatio=1, batteryWh=12.95)
        self.until(lambda: not c.power_low, 10, "solar did not recharge through threshold")
        recharged = c.snapshot()["power"]
        self.command("inject_inputs", batteryWh=79.995)
        self.dwell(1.5)
        full = c.snapshot()["power"]
        require(full["batteryWh"] == 80 and full["curtailedWh"] > 0, "full battery did not curtail")
        self.results["energy"] = {"night":night,"solarRestart":recharged,"full":full}

        safety = []
        for phase in ("travel", "rake"):
            self.blockage("B")
            if phase == "travel":
                self.blockage("D")
            self.until(lambda: c.phase == phase and (c.position.x > .4 if phase == "travel" else c.position.z > 1.1),
                       25, f"emergency test phase {phase}")
            before_stop = (c.position.x,c.position.z)
            self.command("emergency_stop")
            self.dwell(.8)
            held = (c.position.x,c.position.z)
            self.dwell(.8)
            require(c.hold == "emergency" and all_closed(), "emergency did not close gates")
            stable = (c.position.x,c.position.z)
            require(max(abs(a-b) for a,b in zip(held,stable)) < .01, "mechanism moved under hold")
            allowances = [c.motion[axis+"Mps"]**2/(2*c.motion[axis+"AccelMps2"])+2*c.dt*c.motion[axis+"Mps"]
                          for axis in "xz"]
            require(all(abs(a-b) <= allowance for a,b,allowance in zip(before_stop, held, allowances)),
                    "emergency drift exceeded configured deceleration allowance")
            self.command("retry", plot="B", reject=True)
            self.command("resume")
            self.until(idle, 25, "explicit stow did not return home")
            self.dwell(.8)
            if phase == "travel":
                require(D.job == "waiting_approval", "queued job unexpectedly restarted after hold")
                self.command("cancel", plot="D")
            require(B.job == "retry_required" and c.position.x < .04 and c.position.z < .02,
                    "interrupted job moved without fresh authorization")
            self.command("retry", plot="B")
            self.until(lambda: idle() and not B.obstructed, 38, "freshly authorized retry failed")
            safety.append({"phase":phase,"positionAtStop":before_stop,"settledHold":held,"heldAfterMoreTime":stable,
                           "decelerationEnvelopeM":allowances})
        self.results["estop"] = safety

    def comparison(self, case):
        c, plan = self.c, self.plan["comparison"]
        policy = case.split("-")[1]
        self.command("set_shares", sharePct=plan["shares"])
        self.command("cleaning_mode", mode="approval")
        if policy == "manual":
            self.command("irrigation_mode", mode="manual")
            for key, plot in c.plots.items():
                if plot.moisture < plot.spec["stopPct"]:
                    self.command("manual_gate", plot=key, openingPct=plan["manualOpeningPct"])
            self.emit("comparison_manual_rule", openingPct=plan["manualOpeningPct"],
                      policy="one equal setpoint, wet branches continue to respect stop threshold")
        self.advance(plan["dirtTick"])
        self.command("inject_debris", plot=plan["dirtPlot"], occlusion=plan["occlusion"], persistent=False)
        p = c.plots[plan["dirtPlot"]]
        self.until(lambda: p.job == "waiting_approval", 9, "comparison blockage did not latch")
        alarm = c.tick
        self.advance(plan["approvalDelayTicks"])
        approved = c.tick
        self.command("approve", plot=plan["dirtPlot"])
        reissue_tick = None
        for _ in range(plan["durationTicks"] - c.tick):
            self.advance()
            if policy == "manual" and reissue_tick is None and not p.obstructed and p.job is None:
                if not c.guarded(p) and not c.manual_guard(p):
                    self.command("manual_gate", plot=plan["dirtPlot"], openingPct=plan["manualOpeningPct"])
                    reissue_tick = c.tick
                else:
                    self.emit("manual_reissue_guarded", plot=plan["dirtPlot"])
                    reissue_tick = c.tick
        verified = next((e["tick"] for e in self.events if e["event"] == "screen_verified"), None)
        denied = next((e for e in self.events if e["event"] == "screen_verification_failed"), None)
        require(verified is not None or denied and p.job == "retry_required",
                "comparison ended without a recorded screen outcome")
        disposed = next((e["tick"] for e in self.events if e["event"] == "debris_disposed"), None)
        snapshot = c.snapshot()
        self.results["comparison"] = {
            "policy": policy, "condition": case.split("-")[0], "durationS": c.time,
            "plots": {key: {"deliveredL":plot.session,"targetL":plot.spec["targetL"],
                            "deficitL":max(0,plot.spec["targetL"]-plot.session),"endMoisturePct":plot.moisture}
                      for key,plot in c.plots.items()},
            "water":snapshot["water"],"power":snapshot["power"],
            "approvalDelayS":(approved-alarm)*c.dt,
            "alarmToClearS":(verified-alarm)*c.dt if verified is not None else None,
            "approvalToClearS":(verified-approved)*c.dt if verified is not None else None,
            "alarmToDisposalS":(disposed-alarm)*c.dt if disposed is not None else None,
            "verificationOutcome":"cleared" if verified is not None else denied["reason"],
            "alarmToOutcomeS":((verified if verified is not None else denied["tick"])-alarm)*c.dt,
            "cleaningCount":c.bin_count,
            "manualReissueTick":reissue_tick,
        }


def execute(runtime, step, plant, case, plan):
    path = runtime.archive.path
    with (path / "motion-and-balance.csv").open("w", newline="", encoding="utf-8") as log:
        columns = ("tick timeS webotsTimeS phase active xM zDownM waterState storageL inletL overrideNetL "
                   "deliveredL returnedL balanceErrorL batteryWh generatedWh servedLoadWh curtailedWh "
                   "overrideNetWh balanceErrorWh").split()
        columns.extend(f"{key}_{item}" for key in "ABCD" for item in
                       ("gateM","moisturePct","requestedLps","deliveredLps","occlusion","deltaM","demand","job","motionFault"))
        trace = csv.writer(log)
        trace.writerow(columns)
        test = Experiment(runtime, step, plant, trace, plan)
        report = {"case":case,"engine":"webots","runId":path.name,"status":"FAIL"}
        try:
            test.results_checks() if case == "checks" else test.comparison(case)
            report["status"] = "PASS"
        except Exception as error:
            report["error"] = str(error)
            raise
        finally:
            report.update(results=test.results, checkedTicks=runtime.control.tick,
                          maxWaterResidualL=test.max_water, maxEnergyResidualWh=test.max_energy)
            atomic_json(path / "lab-results.json", report)

