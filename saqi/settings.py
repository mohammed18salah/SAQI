"""Controller-owned, validated operator settings."""

import json
import os
from pathlib import Path

from .config import ROOT, fields, number, shares, threshold_pair


PLOT_KEYS = ("startPct", "stopPct", "sharePct", "limitPct")
WATER_KEYS = ("headerMaxLps", "warnL", "cutoffL", "recoverL")
POWER_KEYS = ("reserveWh", "restartWh")


def defaults(cfg):
    return {
        "plots": {p["id"]: {key: p[key] for key in PLOT_KEYS} for p in cfg["plots"]},
        "source": {key: cfg["source"][key] for key in WATER_KEYS},
        "power": {key: cfg["power"][key] for key in POWER_KEYS},
        "cleaningMode": cfg["cleaning"]["defaultMode"],
    }


def validate(cfg, settings):
    fields(settings, ("plots", "source", "power", "cleaningMode"))
    baseline = defaults(cfg)
    plots = fields(settings["plots"], baseline["plots"])
    for p in plots.values():
        fields(p, PLOT_KEYS)
        threshold_pair(p["startPct"], p["stopPct"])
        number(p["limitPct"], 0, 100, "limitPct")
    shares({key: plot["sharePct"] for key, plot in plots.items()}, baseline["plots"])
    water = fields(settings["source"], WATER_KEYS)
    number(water["headerMaxLps"], 0, cfg["source"]["maxInflowLps"], "headerMaxLps")
    for key in WATER_KEYS[1:]:
        number(water[key], 0, cfg["source"]["capacityL"], key)
    if not water["cutoffL"] < water["warnL"] < water["recoverL"]:
        raise ValueError("cutoffL < warnL < recoverL is required")
    power = fields(settings["power"], POWER_KEYS)
    for key in POWER_KEYS:
        number(power[key], 0, cfg["power"]["capacityWh"], key)
    if not 0 < power["reserveWh"] < power["restartWh"]:
        raise ValueError("0 < reserveWh < restartWh is required")
    if settings["cleaningMode"] not in ("automatic", "approval"):
        raise ValueError("mode must be automatic or approval")
    return settings


def load_saved(cfg, path):
    if not path or not path.is_file():
        return defaults(cfg)
    saved = json.loads(path.read_text(encoding="utf-8"))
    fields(saved, ("schemaVersion", "settings"))
    if saved["schemaVersion"] != 1:
        raise ValueError("unsupported operator settings version")
    return validate(cfg, saved["settings"])


def settings_path():
    if override := os.environ.get("SAQI_SETTINGS_FILE"):
        return Path(override).resolve()
    return ROOT / "operator.settings.json"
