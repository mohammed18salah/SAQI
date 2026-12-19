import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def number(value, low, high, label):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"{label} must be a finite number in [{low}, {high}]")
    return value


def boolean(value, label):
    if type(value) is not bool:
        raise ValueError(f"{label} must be a boolean")
    return value


def fields(value, required=(), optional=()):
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    if set(required) - value.keys() or value.keys() - set(required) - set(optional):
        raise ValueError(f"expected fields {list(required)} with optional {list(optional)}")
    return value


def threshold_pair(start, stop):
    number(start, 0, 100, "startPct")
    number(stop, 0, 100, "stopPct")
    if start >= stop:
        raise ValueError("startPct must be less than stopPct")


def shares(values, ids):
    fields(values, ids)
    for plot, value in values.items():
        number(value, 0, 100, f"sharePct.{plot}")
    if not math.isclose(sum(values.values()), 100, abs_tol=1e-8, rel_tol=0):
        raise ValueError("sharePct values must sum to 100")
    return values


def load_config():
    cfg = json.loads((ROOT / "saqi.config.json").read_text(encoding="utf-8"))
    if cfg["schemaVersion"] != 1:
        raise ValueError("unsupported SAQI config schemaVersion")
    s, p, m, c = (cfg[name] for name in ("source", "power", "motion", "cleaning"))
    number(s["initialL"], 0, s["capacityL"], "initialL")
    number(s["inflowLps"], 0, s["maxInflowLps"], "inflowLps")
    number(p["initialWh"], 0, p["capacityWh"], "initialWh")
    number(p["sunRatio"], 0, 1, "sunRatio")
    if not 0 <= s["cutoffL"] < s["warnL"] < s["recoverL"] <= s["capacityL"]:
        raise ValueError("source thresholds must be ordered cutoff, warning, recovery")
    if not 0 < p["reserveWh"] < p["restartWh"] <= p["capacityWh"]:
        raise ValueError("battery thresholds must be ordered reserve, restart, capacity")
    if not 0 <= m["homeX"] < m["maxX"] or min(m["gateStrokeM"], m["maxZ"]) <= 0:
        raise ValueError("invalid travel")
    if not 0 <= c["clearOcclusion"] < c["blockedOcclusion"] <= 1 or c["clearDeltaM"] >= c["blockedDeltaM"]:
        raise ValueError("clear thresholds must be lower than blocked thresholds")
    if c["defaultMode"] not in ("automatic", "approval"):
        raise ValueError("invalid cleaning mode")
    if (cfg["clock"]["dayS"] * 1000) % cfg["clock"]["stepMs"]:
        raise ValueError("the simulation day must contain a whole number of ticks")
    ids = [p["id"] for p in cfg["plots"]]
    if len(ids) != 4 or len(set(ids)) != len(ids):
        raise ValueError("expected four unique plot IDs")
    shares({p["id"]: p["sharePct"] for p in cfg["plots"]}, ids)
    xs = [p["xM"] for p in cfg["plots"]]
    if xs != sorted(set(xs)) or not m["homeX"] < xs[0] < xs[-1] < m["maxX"]:
        raise ValueError("plot positions must be ordered, unique and on the rail")
    for plot in cfg["plots"]:
        threshold_pair(plot["startPct"], plot["stopPct"])
        for key in ("initialPct", "limitPct"):
            number(plot[key], 0, 100, key)
        for key in ("capacityLps", "targetL", "uptakePctPerL", "dryPctPerS"):
            number(plot[key], 0, 1_000_000, key)
    return cfg


def validated_inputs(cfg, value, *, startup=False):
    battery_key = "initialChargeWh" if startup else "batteryWh"
    plot_ids = [p["id"] for p in cfg["plots"]]
    initial_only = ("initialScreenOcclusion",) if startup else ()
    fields(value, optional=("sunRatio", "sourceInflowLps", "storageL", battery_key, "moisturePct", *initial_only))
    for key, high in (
        ("sunRatio", 1), ("sourceInflowLps", cfg["source"]["maxInflowLps"]),
        ("storageL", cfg["source"]["capacityL"]), (battery_key, cfg["power"]["capacityWh"]),
    ):
        if key in value:
            number(value[key], 0, high, key)
    if "moisturePct" in value:
        moisture = fields(value["moisturePct"], optional=plot_ids)
        for plot, pct in moisture.items():
            number(pct, 0, 100, f"moisturePct.{plot}")
    if "initialScreenOcclusion" in value:
        screens = fields(value["initialScreenOcclusion"], optional=plot_ids)
        for plot, fraction in screens.items():
            number(fraction, 0, 1, f"initialScreenOcclusion.{plot}")
    return value
