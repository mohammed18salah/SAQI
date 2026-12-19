import hashlib

from saqi.control import allocate
from saqi.runtime import atomic_json


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run_acceptance(runtime, step, frame=None):
    c = runtime.control
    events, results = [], []
    archive = runtime.archive.path
    original = c.emit

    def record(event):
        events.append(event)
        original(event)

    c.emit = record

    def advance():
        require(step(), "simulation ended early")
        s = c.snapshot()
        require(abs(s["water"]["balanceErrorL"]) < 1e-6, "water balance diverged")
        require(0 <= c.storage <= c.source["capacityL"], "storage outside bounds")
        require(c.power_low is False or not any(p.flow for p in c.plots.values()), "flow on low power")
        require(all(p.daily <= p.spec["targetL"] + 1e-7 for p in c.plots.values()), "daily target exceeded")
        require(sum(p.flow for p in c.plots.values()) <= c.supply + 1e-7, "available discharge exceeded")
        require(all(p.flow == 0 for p in c.plots.values() if p.isolated), "isolated plot has flow")
        require(c.phase not in ("lower", "rake") or (
            c.active and c.gate_closed(c.active) and c.plots[c.active].flow <= c.clean["quietLps"]
            and abs(c.position.x - c.plots[c.active].spec["xM"]) <= c.motion["xToleranceM"]
        ), "cleaning interlock broken")

    def until(test, seconds, description):
        for _ in range(round(seconds / c.dt) + 1):
            if test():
                return
            advance()
        raise AssertionError(f"{description} timed out; phase={c.phase}, active={c.active}, "
                             f"x={c.position.x:.4f}, z={c.position.z:.4f}, "
                             f"gates={c.position.gates}, jobs={[p.job for p in c.plots.values()]}")

    def wait(seconds):
        for _ in range(round(seconds / c.dt)):
            advance()

    def command(action, **args):
        c.event("test", "scenario_command", action=action, args=args)
        c.command(action, args)

    def debris(plot, persistent=False):
        command("inject_debris", plot=plot, occlusion=.93, persistent=persistent)

    def case(name, body):
        try:
            detail = body() or {}
        except Exception as exc:
            results.append({"test": name, "status": "FAIL", "detail": str(exc)})
            print(f"FAIL {name}: {exc}", flush=True)
            raise
        else:
            results.append({"test": name, "status": "PASS", "detail": detail})
            print(f"PASS {name}" + (f" {detail}" if detail else ""), flush=True)

    def clean_start():
        until(lambda: c.plots["A"].flow > 1 and c.plots["B"].flow > 1, 5, "initial delivery")
        require(c.plots["C"].flow == c.plots["D"].flow == 0, "unexpected wet branch demand")
        gate_m = c.position.gates["A"]
        require(.02 < gate_m < c.motion["gateStrokeM"], "gate feedback did not move")
        require(not any(p.obstructed for p in c.plots.values()), "false clean-water alarm")
        if frame:
            until(lambda: frame() is not None, 3, "camera image")
            (archive / "camera-home.png").write_bytes(frame())
        return {"gateAM": round(gate_m, 5), "AFlowLps": round(c.plots["A"].flow, 3)}

    def transfer():
        command("inject_inputs", moisturePct={"A": 24, "B": 25, "C": 20, "D": 20})
        wait(.4)
        before = c.plots["B"].requested
        command("set_limit", plot="A", limitPct=5)
        wait(.4)
        after = c.plots["B"].requested
        require(after > before, "available flow did not transfer after A clamp")
        require(allocate(12, {"A": 2, "B": 9, "C": 20}, {"A": 50, "B": 30, "C": 20})
                == {"A": 2, "B": 6, "C": 4}, "weighted cap redistribution is incorrect")
        old = [p.spec["sharePct"] for p in c.plots.values()]
        try:
            command("set_shares", sharePct={"A": 45, "B": 20, "C": 20, "D": 20})
        except ValueError:
            require(old == [p.spec["sharePct"] for p in c.plots.values()], "invalid shares mutated plots")
        else:
            raise AssertionError("invalid share sum was accepted")
        command("set_limit", plot="A", limitPct=92)
        command("set_thresholds", plot="A", startPct=8, stopPct=22)
        require(not c.plots["A"].demand, "threshold change did not end demand")
        command("set_thresholds", plot="A", startPct=34, stopPct=63)
        require(c.plots["A"].demand, "threshold change did not start demand")
        return {"BRequestedBeforeLps": round(before, 3), "BRequestedAfterLps": round(after, 3)}

    def double_fault():
        first_event = len(events)
        debris("B")
        debris("D")
        until(lambda: c.plots["B"].obstructed and c.plots["D"].obstructed, 5, "double latch")
        require(c.active == "B" and c.plots["D"].job == "queued", "FIFO order or uniqueness violated")
        require(c.plots["B"].flow == c.plots["D"].flow == 0, "blocked intake delivered water")
        until(lambda: c.phase == "rake" and c.position.z >= 1.15, 25, "measured rake extension")
        x, z = c.position.x, c.position.z
        if frame:
            wait(.30)
            pixels = frame()
            require(pixels is not None and pixels != (archive / "camera-home.png").read_bytes(),
                    "camera image did not change with carriage motion")
            (archive / "camera-screen-B.png").write_bytes(pixels)
        until(lambda: c.bin_count == 2 and c.phase == "idle", 85, "two cleaning jobs")
        verified = [e["plot"] for e in events[first_event:] if e["event"] == "screen_verified"]
        require(verified == ["B", "D"], f"expected exactly two FIFO verifications, got {verified}")
        details = {"screenXM": round(x, 4), "rakeZM": round(z, 4), "verified": verified, "binCount": c.bin_count}
        if frame:
            details["cameraScreenSha256"] = hashlib.sha256(pixels).hexdigest()
        return details

    def approval():
        command("cleaning_mode", mode="approval")
        debris("A")
        until(lambda: c.plots["A"].job == "waiting_approval", 5, "operator request")
        until(lambda: c.gate_closed("A"), 4, "isolated gate closure")
        wait(1.0)
        require(c.active is None and c.gate_closed("A"), "approval job did not wait safely")
        command("defer", plot="A")
        wait(1.2)
        require(c.plots["A"].job == "deferred" and c.active is None, "defer lost an isolated job")
        command("approve", plot="A")
        until(lambda: not c.plots["A"].obstructed, 40, "approved cleaning")

    def persistent():
        command("cleaning_mode", mode="automatic")
        debris("C", persistent=True)
        until(lambda: c.plots["C"].job == "retry_required", 55, "persistent fault terminal state")
        first = c.job_serial
        wait(5.5)
        require(c.job_serial == first and c.active is None and c.plots["C"].isolated, "automatic retry loop")
        debris("C", persistent=False)
        command("retry", plot="C")
        until(lambda: not c.plots["C"].obstructed, 50, "supervised retry")

    def source_cycle():
        command("inject_inputs", sourceInflowLps=0, storageL=120)
        until(lambda: c.source_state == "warning", 2, "source warning")
        command("inject_inputs", storageL=62, moisturePct={"A": 22})
        wait(2.1)
        require(c.source_state == "cutoff" and not any(p.flow for p in c.plots.values()), "cutoff leaked")
        command("inject_inputs", storageL=170)
        wait(.25)
        require(c.source_state == "cutoff", "cutoff recovered early")
        require(not any(p.obstructed for p in c.plots.values()), "dry source triggered a cleaning job")
        command("inject_inputs", storageL=360, sourceInflowLps=9)
        until(lambda: c.source_state == "normal" and c.plots["A"].flow > 0, 4, "source recovery")

    def battery():
        debris("A")
        until(lambda: c.phase == "lower" and c.position.z > .34, 16, "rake in motion")
        command("inject_inputs", sunRatio=0, batteryWh=7)
        wait(.8)
        stopped_z = c.position.z
        require(c.power_low and c.hold == "low_power" and c.plots["A"].job == "retry_required",
                "reserve did not interrupt cleaning")
        require(c.gate_closed("A") and not any(p.flow for p in c.plots.values()), "reserve failed closed")
        wait(.8)
        require(abs(c.position.z - stopped_z) < .04, "rake dropped while held")
        command("inject_inputs", sunRatio=1, batteryWh=11)
        wait(.8)
        require(c.power_low, "battery recovered below restart threshold")
        command("inject_inputs", batteryWh=15)
        wait(.3)
        require(not c.power_low and c.hold == "low_power", "battery recovery restarted cleaner")
        command("resume")
        until(lambda: c.phase == "idle", 20, "raise and return after power hold")
        require(c.plots["A"].job == "retry_required", "interrupted job was redispatched")
        command("retry", plot="A")
        until(lambda: not c.plots["A"].obstructed, 30, "interrupted job recovery")
        return {"heldRakeM": round(stopped_z, 4)}

    def sensor():
        command("inject_inputs", moisturePct={"B": 15})
        until(lambda: c.plots["B"].flow > .5, 4, "B delivery")
        command("inject_probe", plot="B", failed=True)
        until(lambda: c.gate_closed("B"), 4, "failed-probe gate closure")
        require(not c.plots["B"].demand and c.plots["B"].flow == 0, "sensor failure left an active plot")
        require(c.snapshot()["plots"][1]["moisturePct"] is None, "failed probe exposed a valid reading")
        command("inject_probe", plot="B", failed=False)
        until(lambda: c.plots["B"].flow > .5, 4, "probe recovery")

    def cancel_and_safety():
        debris("D")
        until(lambda: c.phase == "travel" and c.position.x > 1, 10, "pre-cancel travel")
        command("cancel", plot="D")
        until(lambda: c.phase == "idle", 20, "cancelled return")
        require(c.plots["D"].job == "retry_required" and c.plots["D"].isolated, "cancelled gate reopened")
        command("retry", plot="D")
        until(lambda: c.phase == "travel" and c.position.x > 1, 10, "pre-emergency travel")
        command("emergency_stop")
        wait(1)
        require(c.hold == "emergency" and c.phase == "held", "emergency did not latch")
        x = c.position.x
        wait(.6)
        require(abs(c.position.x - x) < .04, "carriage moved after emergency hold")
        command("resume")
        until(lambda: c.phase == "idle", 20, "emergency recovery")
        client = "acceptance-client"
        lease = {"clientId": client, "runId": archive.name}
        runtime.bridge.lease(lease)
        with runtime.bridge.lock:
            runtime.bridge.deadline = 0
        advance()
        runtime.bridge.lease(lease)
        wait(.3)
        require(c.hold == "operator_link_lost", "reconnection released link-loss hold")
        command("resume")
        until(lambda: c.phase == "idle", 20, "link-loss recovery")
        require(c.plots["D"].job == "retry_required", "recovery silently restarted cancelled job")

    try:
        case("clean irrigation and gate feedback", clean_start)
        case("capacity transfer, share validation, hysteresis edits", transfer)
        case("two blocked intakes, FIFO, lift and disposal", double_fault)
        case("manual request, defer and approval", approval)
        case("persistent jam and supervised retry", persistent)
        case("source warning, cutoff and recovery", source_cycle)
        case("battery reserve, rake hold and restart", battery)
        case("moisture probe failure and recovery", sensor)
        case("cancel, emergency stop and link loss", cancel_and_safety)
        if frame is None:
            results.append({"test": "Webots camera and motor feedback", "status": "SKIP",
                            "detail": "standalone has simulated actuator feedback and no camera"})
            print("SKIP physical Webots feedback and camera in standalone", flush=True)
        error = c.snapshot()["water"]["balanceErrorL"]
        print(f"{runtime.kind} acceptance complete | t={c.time:.2f} s | balance error={error:.3g} L", flush=True)
    finally:
        atomic_json(archive / "acceptance.json", {"engine": runtime.kind, "results": results})
