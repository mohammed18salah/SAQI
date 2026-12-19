from dataclasses import dataclass
from math import exp, isfinite, sqrt

from .config import boolean, fields, number, shares, threshold_pair, validated_inputs


def clamp(value, low, high):
    return min(max(value, low), high)


@dataclass
class Position:
    gates: dict
    x: float
    z: float
    hold_gantry: bool = False


@dataclass
class Plot:
    spec: dict
    moisture: float
    demand: bool = False
    probe_ok: bool = True
    flow: float = 0.0
    requested: float = 0.0
    daily: float = 0.0
    session: float = 0.0
    manual: float | None = None
    operator_isolated: bool = False
    motion_fault: bool = False
    alarm_acknowledged: bool = False
    gate_progress: float = 0.0
    gate_stalled_s: float = 0.0
    debris: float = 0.0
    persistent: bool = False
    occlusion: float = 0.0
    delta: float = 0.0
    blocked_s: float = 0.0
    obstructed: bool = False
    job: str | None = None
    queue_order: int = 0

    @property
    def isolated(self):
        return self.operator_isolated or self.motion_fault or self.obstructed or not self.probe_ok


def allocate(budget, caps, weights):
    """Weighted water filling with redistribution after each cap is reached."""
    result = dict.fromkeys(caps, 0.0)
    pending = {key: cap for key, cap in caps.items() if cap > 0 and weights[key] > 0}
    if not pending or budget <= 0:
        return result
    remaining_weight = sum(weights[key] for key in pending)
    for key in sorted(pending, key=lambda key: pending[key] / weights[key]):
        share = budget * weights[key] / remaining_weight
        if share <= pending[key]:
            for other in pending:
                result[other] = budget * weights[other] / remaining_weight
            break
        result[key] = pending.pop(key)
        budget -= result[key]
        remaining_weight -= weights[key]
    return result


class Control:
    def __init__(self, cfg, overrides=None, emit=None):
        self.cfg = cfg
        self.dt = cfg["clock"]["stepMs"] / 1000
        self.steps_per_day = cfg["clock"]["dayS"] * 1000 // cfg["clock"]["stepMs"]
        self.tick = 0
        self.source, self.power, self.motion, self.clean = (
            dict(cfg[key]) for key in ("source", "power", "motion", "cleaning")
        )
        self.plots = {p["id"]: Plot(dict(p), p["initialPct"]) for p in cfg["plots"]}
        self.position = Position(dict.fromkeys(self.plots, 0.0), self.motion["homeX"], 0.0)
        self.target = Position(dict(self.position.gates), self.position.x, self.position.z)
        self.storage = self.source["initialL"]
        self.inflow = self.source["inflowLps"]
        self.battery = self.power["initialWh"]
        self.sun = self.power["sunRatio"]
        self.total_in = self.total_returned = self.adjustment = 0.0
        self.generated_wh = self.served_wh = self.curtailed_wh = self.unserved_wh = self.adjustment_wh = 0.0
        self.head = self.storage * self.source["fullHeadM"] / self.source["capacityL"]
        self.solar_w = self.load_w = self.supply = 0.0
        self.source_state = "normal"
        self.power_low = False
        self.mode = self.clean["defaultMode"]
        self.irrigation_mode = "automatic"
        self.inspection_plot = None
        self.hold = None
        self.hold_tick = -1
        self.active = self.cargo = None
        self.phase = "idle"
        self.phase_at = self.good = self.quiet = 0.0
        self.phase_x = self.position.x
        self.job_serial = 0
        self.bin_count = 0
        self.emit = emit or (lambda event: None)
        if overrides is not None:
            self.apply_inputs(validated_inputs(cfg, overrides, startup=True), startup=True)
        self.initial_storage = self.storage
        self.initial_battery = self.battery
        self.update_source()
        self.power_low = self.battery <= self.power["reserveWh"]
        for key, plot in self.plots.items():
            self.update_demand(key, plot)
        self.event("control", "started", cleaningMode=self.mode)

    @property
    def time(self):
        return self.tick * self.dt

    def event(self, category, name, **detail):
        self.emit({"tick": self.tick, "timeS": self.time, "category": category, "event": name, **detail})

    def apply_inputs(self, values, *, startup=False):
        self.sun = values.get("sunRatio", self.sun)
        self.inflow = values.get("sourceInflowLps", self.inflow)
        battery = values.get("initialChargeWh" if startup else "batteryWh", self.battery)
        storage = values.get("storageL", self.storage)
        if not startup:
            self.adjustment += storage - self.storage
            self.adjustment_wh += battery - self.battery
        self.battery = battery
        self.storage = storage
        for key, pct in values.get("moisturePct", {}).items():
            self.plots[key].moisture = pct
        if startup:
            for key, fraction in values.get("initialScreenOcclusion", {}).items():
                self.plots[key].debris = fraction
        self.event("injection", "startup_overrides" if startup else "inputs_overridden", values=values)
        for key in values.get("moisturePct", {}):
            self.update_demand(key, self.plots[key])

    def update_demand(self, key, plot):
        previous = plot.demand
        if not plot.probe_ok or plot.moisture >= plot.spec["stopPct"]:
            plot.demand = False
        elif plot.moisture <= plot.spec["startPct"]:
            plot.demand = True
        if previous != plot.demand:
            self.event("control", "demand_changed", plot=key, demand=plot.demand)

    def set_phase(self, phase):
        self.phase, self.phase_at = phase, self.time
        self.phase_x = self.position.x
        self.event("cleaning", "phase", phase=phase, plot=self.active)

    def enqueue(self, key, state):
        plot = self.plots[key]
        self.job_serial += 1
        plot.queue_order = self.job_serial
        plot.job = state
        self.event("cleaning", "job_created", plot=key, job=state, order=plot.queue_order)

    def abort_active(self, reason):
        if self.active is not None:
            self.plots[self.active].job = "retry_required"
            self.event("cleaning", "job_interrupted", plot=self.active, reason=reason)
            self.active = None
        self.set_phase("held")

    def trip(self, reason):
        if self.hold is not None and reason != "emergency":
            return
        self.hold = reason
        self.hold_tick = self.tick
        self.abort_active(reason)
        for plot in self.plots.values():
            plot.manual = None
            if plot.job in ("approved", "queued"):
                plot.job = "waiting_approval"
        self.event("safety", "hold", reason=reason)

    def command(self, action, args):
        if action == "irrigation_mode":
            fields(args, ("mode",))
            if args["mode"] not in ("automatic", "manual"):
                raise ValueError("mode must be automatic or manual")
            if self.hold and args["mode"] == "automatic":
                raise ValueError("resolve system hold before returning to automatic")
            self.irrigation_mode = args["mode"]
            for p in self.plots.values():
                p.manual = None
            return
        if action == "close_all":
            fields(args)
            self.irrigation_mode = "manual"
            for p in self.plots.values():
                p.manual = None
            return
        if action in ("inspect", "go_home"):
            fields(args, ("plot",) if action == "inspect" else ())
            if self.hold or self.power_low:
                raise ValueError("resolve system hold or battery reserve before moving")
            if self.phase != "idle":
                raise ValueError("cleaner is busy")
            if action == "inspect":
                key = args["plot"]
                if not isinstance(key, str) or key not in self.plots:
                    raise ValueError("unknown plot")
                self.inspection_plot = key
                self.set_phase("inspect_raise")
            else:
                self.inspection_plot = None
                self.set_phase("recover_raise")
            return
        if action == "inject_inputs":
            validated_inputs(self.cfg, args)
            if not args:
                raise ValueError("provide at least one override")
            self.apply_inputs(args)
            return
        if action == "set_shares":
            fields(args, ("sharePct",))
            for key, value in shares(args["sharePct"], self.plots).items():
                self.plots[key].spec["sharePct"] = value
            return
        if action == "cleaning_mode":
            fields(args, ("mode",))
            mode = args["mode"]
            if mode not in ("approval", "automatic"):
                raise ValueError("mode must be automatic or approval")
            if self.hold and mode == "automatic" and self.mode != mode:
                raise ValueError("resolve system hold before enabling automatic dispatch")
            if mode != self.mode:
                self.mode = mode
                for plot in self.plots.values():
                    if mode == "approval" and plot.job == "queued":
                        plot.job = "waiting_approval"
                    elif mode == "automatic" and plot.job == "waiting_approval":
                        plot.job = "queued"
            return
        if action in ("emergency_stop", "resume"):
            fields(args)
            if action == "emergency_stop":
                self.trip("emergency")
            else:
                if self.hold is None and not any(p.motion_fault for p in self.plots.values()):
                    raise ValueError("no hold or motor fault to reset")
                if self.battery < self.power["restartWh"] or not self.axes_valid():
                    raise ValueError("restart requires battery reserve and valid gantry positions")
                if self.hold is not None and (
                    self.tick <= self.hold_tick or not all(self.gate_closed(key) for key in self.plots)
                ):
                    raise ValueError("wait for measured closure of all gates before resuming")
                for key, p in self.plots.items():
                    if p.motion_fault and not self.gate_closed(key):
                        raise ValueError(f"gate {key} must report closed to reset its motion fault")
                for p in self.plots.values():
                    p.motion_fault = False
                was_held = self.hold is not None
                self.hold = None
                if was_held:
                    self.set_phase("recover_raise")
                self.event("safety", "resumed")
            return

        layouts = {
            "set_thresholds": ("startPct", "stopPct"),
            "set_limit": ("limitPct",),
            "manual_gate": ("openingPct",),
            "isolate": ("isolated",),
            "inject_debris": ("occlusion", "persistent"),
            "inject_probe": ("failed",),
            "approve": (), "defer": (), "cancel": (), "retry": (), "ack_alarm": (),
        }
        if action not in layouts:
            raise ValueError("unknown action")
        fields(args, ("plot", *layouts[action]))
        key = args["plot"]
        if not isinstance(key, str) or key not in self.plots:
            raise ValueError("unknown plot")
        p = self.plots[key]
        if action == "set_thresholds":
            threshold_pair(args["startPct"], args["stopPct"])
            p.spec.update(startPct=args["startPct"], stopPct=args["stopPct"])
            self.update_demand(key, p)
        elif action == "set_limit":
            p.spec["limitPct"] = number(args["limitPct"], 0, 100, "limitPct")
        elif action == "manual_gate":
            value = args["openingPct"]
            if value is not None:
                number(value, 0, 100, "openingPct")
                if value > 0 and (self.guarded(p) or self.manual_guard(p)):
                    raise ValueError("water, power, plot or isolation guard prohibits opening")
            p.manual = value
        elif action == "isolate":
            p.operator_isolated = boolean(args["isolated"], "isolated")
            if p.operator_isolated:
                p.manual = None
        elif action == "inject_debris":
            debris = number(args["occlusion"], 0, 1, "occlusion")
            persistent = boolean(args["persistent"], "persistent")
            p.debris, p.persistent = debris, persistent
            self.event("injection", "debris_overridden", plot=key, occlusion=debris, persistent=persistent)
        elif action == "inject_probe":
            p.probe_ok = not boolean(args["failed"], "failed")
            if not p.probe_ok:
                p.manual = None
            self.update_demand(key, p)
            self.event("injection", "probe_overridden", plot=key, failed=not p.probe_ok)
        elif action == "ack_alarm" and (p.obstructed or p.motion_fault or not p.probe_ok):
            p.alarm_acknowledged = True
            self.event("safety", "alarm_acknowledged", plot=key)
        elif action == "approve" and p.job in ("waiting_approval", "deferred"):
            if self.hold or self.power_low:
                raise ValueError("resolve system hold before approving")
            p.job = "approved"
        elif action == "defer" and p.job in ("waiting_approval", "approved"):
            p.job = "deferred"
        elif action == "cancel" and p.job in ("queued", "approved", "waiting_approval", "deferred", "active"):
            if self.active == key:
                self.abort_active("cancelled")
                if not self.hold:
                    self.set_phase("recover_raise")
            else:
                p.job = "retry_required"
        elif action == "retry" and p.job == "retry_required" and p.obstructed:
            if self.hold or self.power_low or p.motion_fault:
                raise ValueError("resolve safety or gate motion fault before retry")
            self.enqueue(key, "approved")
        else:
            raise ValueError("action is invalid for the job's current state")

    def axes_valid(self):
        m = self.motion
        return (
            m["homeX"] - m["xToleranceM"] <= self.position.x <= m["maxX"] + m["xToleranceM"]
            and -m["zToleranceM"] <= self.position.z <= m["maxZ"] + m["zToleranceM"]
        )

    def gate_closed(self, key):
        return isfinite(self.position.gates[key]) and self.position.gates[key] <= self.motion["gateClosedM"]

    def manual_guard(self, plot):
        return self.storage <= self.source["cutoffL"] or self.battery <= self.power["reserveWh"]

    def guarded(self, plot):
        return (
            plot.isolated or self.source_state == "cutoff" or self.power_low or self.hold is not None
            or plot.moisture >= plot.spec["stopPct"] or plot.daily >= plot.spec["targetL"]
        )

    def update_source(self):
        old = self.source_state
        if self.storage <= self.source["cutoffL"]:
            self.source_state = "cutoff"
        elif old != "cutoff" or self.storage >= self.source["recoverL"]:
            self.source_state = "warning" if self.storage <= self.source["warnL"] else "normal"
        if old != self.source_state:
            self.event("safety", "source_state", state=self.source_state)
        self.head = min(1.0, self.storage / self.source["capacityL"]) * self.source["fullHeadM"]

    def movement_requested(self, actual, target, tolerance):
        return isfinite(actual) and isfinite(target) and abs(actual - target) > tolerance

    def update_power(self):
        m, p = self.motion, self.power
        self.solar_w = p["solarRatedW"] * self.sun
        demand_w = p["idleW"] + p["gateW"] * sum(
            self.movement_requested(gate, self.target.gates[key], m["gateClosedM"])
            for key, gate in self.position.gates.items()
        )
        demand_w += p["xW"] * self.movement_requested(self.position.x, self.target.x, m["xToleranceM"])
        demand_w += p["zW"] * self.movement_requested(self.position.z, self.target.z, m["zToleranceM"])
        self.load_w = min(demand_w, self.solar_w + self.battery * 3600 / self.dt)
        hours = self.dt / 3600
        next_wh = self.battery + (self.solar_w - self.load_w) * hours
        self.generated_wh += self.solar_w * hours
        self.served_wh += self.load_w * hours
        self.curtailed_wh += max(0, next_wh - p["capacityWh"])
        self.unserved_wh += (demand_w - self.load_w) * hours
        self.battery = clamp(next_wh, 0, p["capacityWh"])
        self.update_power_state()

    def update_power_state(self):
        p = self.power
        old = self.power_low
        self.power_low = self.battery <= p["reserveWh"] or (old and self.battery < p["restartWh"])
        if old != self.power_low:
            self.event("safety", "power_state", low=self.power_low)
        if self.power_low and (self.active is not None or self.phase.startswith(("recover_", "inspect_"))):
            self.trip("low_power")

    def observe_screens(self):
        c = self.clean
        alpha = 1 - exp(-self.dt / c["sensorTauS"])
        for key, p in self.plots.items():
            p.occlusion += alpha * (p.debris - p.occlusion)
            p.delta += alpha * (self.head * p.debris - p.delta)
            blocked = self.head >= c["minHeadM"] and (
                p.occlusion >= c["blockedOcclusion"] and p.delta >= c["blockedDeltaM"]
            )
            p.blocked_s = p.blocked_s + self.dt if blocked else 0.0
            if p.blocked_s >= c["blockedS"] and not p.obstructed:
                p.obstructed = True
                p.alarm_acknowledged = False
                p.manual = None
                self.event("cleaning", "screen_latched", plot=key, occlusion=p.occlusion, deltaM=p.delta)
                self.enqueue(key, "queued" if self.mode == "automatic" else "waiting_approval")

    def update_gate_feedback(self):
        m = self.motion
        for key, actual in self.position.gates.items():
            p = self.plots[key]
            if (not isfinite(actual) or actual < -m["gateSeatOvertravelM"] - m["gateClosedM"]
                    or actual > m["gateStrokeM"] + m["gateClosedM"]):
                self.gate_fault(key, "invalid_feedback")
            elif abs(actual - p.gate_progress) >= m["gateClosedM"]:
                p.gate_progress, p.gate_stalled_s = actual, 0.0
            elif self.movement_requested(actual, self.target.gates[key], 2 * m["gateClosedM"]):
                p.gate_stalled_s += self.dt
                if p.gate_stalled_s >= m["gateStallS"]:
                    self.gate_fault(key, "position_timeout")
            else:
                p.gate_stalled_s = 0.0

    def gate_fault(self, key, reason):
        p = self.plots[key]
        if not p.motion_fault:
            p.motion_fault = True
            p.alarm_acknowledged = False
            p.manual = None
            self.event("safety", "gate_motion_fault", plot=key, reason=reason)

    def distribute(self):
        self.supply = 0.0
        head_factor = sqrt(self.head / self.source["fullHeadM"])
        if self.source_state != "cutoff" and not self.power_low and self.hold is None:
            self.supply = min(self.source["headerMaxLps"] * head_factor, self.storage / self.dt)
        full_flows, automatic_caps, manual_caps, weights, room = {}, {}, {}, {}, {}
        for key, p in self.plots.items():
            spec = p.spec
            full_flows[key] = spec["capacityLps"] * head_factor * (1 - p.debris)
            room[key] = min(
                max(0, (spec["targetL"] - p.daily) / self.dt),
                max(0, (spec["stopPct"] - p.moisture) / (spec["uptakePctPerL"] * self.dt))
                if spec["uptakePctPerL"] else float("inf"),
            )
            cap = min(room[key], full_flows[key] * spec["limitPct"] / 100)
            weights[key] = spec["sharePct"]
            if self.guarded(p):
                continue
            if p.manual is not None:
                manual_caps[key] = min(cap, full_flows[key] * p.manual / 100)
            elif p.demand and self.irrigation_mode == "automatic":
                automatic_caps[key] = cap

        # Manual requests take the first allocation, sharing the cap proportionally if oversubscribed.
        manual_total = sum(manual_caps.values())
        manual_scale = min(1.0, self.supply / manual_total) if manual_total else 0.0
        requested = allocate(self.supply - manual_total * manual_scale, automatic_caps, weights)
        requested.update({key: cap * manual_scale for key, cap in manual_caps.items()})
        physical = {}
        m = self.motion
        for key, p in self.plots.items():
            p.requested = requested.get(key, 0.0)
            actual = self.position.gates[key]
            full = full_flows[key]
            allowed = p.requested > 0
            measured = full * clamp(actual / m["gateStrokeM"], 0, p.spec["limitPct"] / 100) if (
                allowed and isfinite(actual) and not self.gate_closed(key)
            ) else 0.0
            physical[key] = min(measured, room[key])

        total = sum(physical.values())
        scale = min(1.0, self.supply / total) if total else 0.0
        delivered = 0.0
        for key, p in self.plots.items():
            p.flow = physical[key] * scale
            volume = p.flow * self.dt
            p.daily += volume
            p.session += volume
            p.moisture = clamp(p.moisture + volume * p.spec["uptakePctPerL"], 0, 100)
            if volume > 0 and abs(p.moisture - p.spec["stopPct"]) < 1e-10:
                p.moisture = p.spec["stopPct"]
            delivered += volume
            full = full_flows[key]
            aperture = 0.0
            if p.requested > 0 and full > 0:
                feedforward = p.requested / full
                aperture = feedforward + m["flowKp"] * (p.requested - p.flow) / full
                ceiling = p.spec["limitPct"] if p.manual is None else min(p.spec["limitPct"], p.manual)
                aperture = clamp(aperture, 0.0, ceiling / 100)
            self.target.gates[key] = aperture * m["gateStrokeM"]
        self.storage = max(0.0, self.storage - delivered)
        overflow = max(0.0, self.storage - self.source["capacityL"])
        self.total_returned += overflow
        self.storage -= overflow

    def move_cleaner(self):
        m, c = self.motion, self.clean
        x, z = self.position.x, self.position.z
        if not self.axes_valid():
            self.trip("gantry_feedback")
            return
        if self.hold is not None or self.power_low:
            self.target.x = clamp(x, m["homeX"], m["maxX"])
            self.target.z = clamp(z, 0, m["maxZ"])
            return
        raised = z <= m["zToleranceM"]
        home = abs(x - m["homeX"]) <= m["xToleranceM"]
        elapsed = self.time - self.phase_at
        if self.phase == "idle":
            for key, p in sorted(self.plots.items(), key=lambda item: item[1].queue_order):
                if p.job in ("queued", "approved"):
                    self.active = key
                    p.job = "active"
                    self.set_phase("raise")
                    break
            return
        if elapsed > m["phaseTimeoutS"]:
            self.trip("cleaner_timeout")
            return

        if self.phase == "inspect_raise":
            self.target.x, self.target.z = x, 0.0
            if raised:
                self.set_phase("inspect_travel")
            return
        if self.phase == "inspect_travel":
            destination = self.plots[self.inspection_plot].spec["xM"]
            self.target.x = destination if raised else x
            if raised and abs(x - destination) <= m["xToleranceM"]:
                self.event("cleaning", "inspection_arrived", plot=self.inspection_plot)
                self.set_phase("idle")
            return

        if self.phase == "recover_raise":
            self.target.x, self.target.z = x, 0.0
            if raised:
                self.set_phase("recover_home")
            return
        if self.phase in ("return", "recover_home"):
            self.target.z = 0.0
            self.target.x = m["homeX"] if raised else x
            if home and raised:
                self.set_phase("unload" if self.phase == "return" else "recover_unload")
            return
        if self.phase in ("unload", "recover_unload"):
            if elapsed >= c["unloadS"] and home and raised:
                if self.cargo is not None:
                    self.bin_count += 1
                    self.event("cleaning", "debris_disposed", plot=self.cargo)
                    self.cargo = None
                self.good = 0.0
                self.set_phase("verify" if self.active is not None else "idle")
            return

        p = self.plots[self.active]
        aligned = abs(x - p.spec["xM"]) <= m["xToleranceM"]
        safe_at_screen = aligned and self.gate_closed(self.active) and p.flow <= c["quietLps"] and not p.motion_fault
        if self.phase == "raise":
            self.target.x, self.target.z = x, 0.0
            if raised:
                self.set_phase("travel")
        elif self.phase == "travel":
            self.target.x = p.spec["xM"] if raised else x
            if aligned and raised:
                self.quiet = 0.0
                self.set_phase("interlock")
        elif self.phase == "interlock":
            self.quiet = self.quiet + self.dt if safe_at_screen else 0.0
            if self.quiet >= c["quietS"] and raised:
                self.set_phase("lower")
        elif self.phase in ("lower", "rake"):
            if not safe_at_screen:
                self.event("safety", "screen_interlock_feedback", plot=self.active,
                           xM=x, zDownM=z, gateM=self.position.gates[self.active]
                           if isfinite(self.position.gates[self.active]) else None, flowLps=p.flow,
                           gateMotionFault=p.motion_fault)
                self.trip("screen_interlock")
            elif self.phase == "lower":
                self.target.z = m["maxZ"]
                if z >= m["maxZ"] - m["zToleranceM"]:
                    self.set_phase("rake")
            elif elapsed >= c["rakeS"]:
                if p.debris > 0 and not p.persistent:
                    self.cargo, p.debris = self.active, 0.0
                    self.event("cleaning", "debris_attached", plot=self.active)
                self.set_phase("lift")
        elif self.phase == "lift":
            self.target.z = 0.0
            if raised:
                self.set_phase("return")
        elif self.phase == "verify":
            good = self.head >= c["minHeadM"] and p.occlusion <= c["clearOcclusion"] and p.delta <= c["clearDeltaM"]
            self.good = self.good + self.dt if good else 0.0
            if self.good >= c["goodS"]:
                self.event("cleaning", "screen_verified", plot=self.active)
                p.obstructed, p.job = False, None
                self.active = None
                self.set_phase("idle")
            elif elapsed >= c["verifyTimeoutS"]:
                self.event("cleaning", "screen_verification_failed", plot=self.active, reason=(
                    "insufficient_head" if self.head < c["minHeadM"] else "persistent_obstruction"
                ))
                p.job, self.active = "retry_required", None
                self.set_phase("idle")

    def step(self, position):
        self.position = position
        self.tick += 1
        if (self.tick - 1) % self.steps_per_day == 0 and self.tick > 1:
            for p in self.plots.values():
                p.daily = 0.0
            self.event("control", "day_reset", day=1 + (self.tick - 1) // self.steps_per_day)
        amount = self.inflow * self.dt
        self.total_in += amount
        self.storage += amount
        self.update_source()
        self.update_power()
        self.update_gate_feedback()
        self.observe_screens()
        for key, p in self.plots.items():
            p.moisture = max(0, p.moisture - p.spec["dryPctPerS"] * self.dt)
            self.update_demand(key, p)
        self.distribute()
        self.move_cleaner()
        self.target.hold_gantry = self.hold is not None or self.power_low
        if self.hold:
            self.target.gates.update(dict.fromkeys(self.plots, 0.0))
        for key, p in self.plots.items():
            self.update_demand(key, p)
            if p.manual and self.guarded(p):
                p.manual = None
                self.event("safety", "manual_opening_cleared", plot=key)
        return self.target

    def snapshot(self):
        def reading(value):
            return value if isfinite(value) else None

        delivered = sum(p.session for p in self.plots.values())
        requested = sum(p.requested for p in self.plots.values())
        age = self.time - self.phase_at
        phase_duration = {"interlock": self.clean["quietS"], "rake": self.clean["rakeS"],
                          "unload": self.clean["unloadS"], "verify": self.clean["goodS"]}.get(self.phase)
        progress = None
        if phase_duration:
            elapsed = self.good if self.phase == "verify" else self.quiet if self.phase == "interlock" else age
            progress = clamp(elapsed / phase_duration, 0, 1)
        elif self.phase in ("lower", "lift") and self.axes_valid():
            down = clamp(self.position.z / self.motion["maxZ"], 0, 1)
            progress = down if self.phase == "lower" else 1 - down
        elif self.phase in ("travel", "return", "recover_home", "inspect_travel") and self.axes_valid():
            span = abs(self.target.x - self.phase_x)
            progress = 1 - clamp(abs(self.target.x - self.position.x) / span, 0, 1) if span > 0 else 0
        return {
            "tick": self.tick, "timeS": self.time,
            "day": 1 + max(0, self.tick - 1) // self.steps_per_day,
            "irrigationMode": self.irrigation_mode,
            "water": {
                "state": self.source_state, "storageL": self.storage, "headM": self.head,
                "capacityL": self.source["capacityL"], "limitLps": self.source["headerMaxLps"],
                "warnL": self.source["warnL"], "cutoffL": self.source["cutoffL"], "recoverL": self.source["recoverL"],
                "inflowLps": self.inflow, "availableLps": self.supply,
                "initialL": self.initial_storage, "inletL": self.total_in, "deliveredL": delivered,
                "returnedL": self.total_returned, "overrideNetL": self.adjustment,
                "balanceErrorL": self.initial_storage + self.total_in + self.adjustment
                - delivered - self.total_returned - self.storage,
            },
            "power": {"batteryWh": self.battery, "capacityWh": self.power["capacityWh"],
                      "sunRatio": self.sun, "solarW": self.solar_w, "loadW": self.load_w,
                      "initialWh": self.initial_battery, "generatedWh": self.generated_wh,
                      "servedLoadWh": self.served_wh, "curtailedWh": self.curtailed_wh,
                      "unservedLoadWh": self.unserved_wh, "overrideNetWh": self.adjustment_wh,
                      "balanceErrorWh": self.initial_battery + self.generated_wh + self.adjustment_wh
                      - self.served_wh - self.curtailed_wh - self.battery,
                      "reserveWh": self.power["reserveWh"], "restartWh": self.power["restartWh"],
                      "lowPower": self.power_low},
            "cleaner": {"mode": self.mode, "hold": self.hold, "phase": self.phase, "active": self.active,
                        "xM": reading(self.position.x), "zDownM": reading(self.position.z),
                        "targetXM": reading(self.target.x), "targetZDownM": reading(self.target.z),
                        "cargo": self.cargo, "binCount": self.bin_count,
                        "inspectionPlot": self.inspection_plot, "phaseProgress": progress,
                        "queue": [key for key, p in sorted(self.plots.items(), key=lambda item: item[1].queue_order)
                                  if p.job in ("queued", "approved", "waiting_approval", "deferred")]},
            "plots": [{
                "id": key, "crop": p.spec["crop"], "xM": p.spec["xM"], "demand": p.demand,
                "moisturePct": p.moisture if p.probe_ok else None, "probeOk": p.probe_ok,
                "startPct": p.spec["startPct"], "stopPct": p.spec["stopPct"],
                "sharePct": p.spec["sharePct"], "limitPct": p.spec["limitPct"],
                "gateM": reading(self.position.gates[key]),
                "aperturePct": 100 * clamp(self.position.gates[key] / self.motion["gateStrokeM"], 0, 1)
                if isfinite(self.position.gates[key]) else None,
                "targetGateM": self.target.gates[key], "manualPct": p.manual, "isolated": p.isolated,
                "operatorIsolated": p.operator_isolated, "motionFault": p.motion_fault,
                "alarmAcknowledged": p.alarm_acknowledged,
                "requestedLps": p.requested, "measuredLps": p.flow,
                "effectiveSharePct": 100 * p.requested / requested if requested else 0,
                "targetL": p.spec["targetL"], "dailyL": p.daily, "sessionL": p.session,
                "screen": {"occlusion": p.occlusion, "deltaM": p.delta,
                           "latched": p.obstructed, "job": p.job},
                "simulatedDebris": {"occlusion": p.debris, "persistent": p.persistent},
            } for key, p in self.plots.items()],
        }
