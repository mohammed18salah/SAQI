"""Generate the offline R2025a world from the versioned SAQI installation geometry."""

import argparse
from math import atan2, cos, hypot, pi, sin, sqrt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from saqi.config import ROOT, load_config
from saqi import WEBOTS_SEED


CONCRETE = ".48 .49 .43"
STEEL = ".26 .33 .35"
GATE = ".76 .32 .09"
RAIL = ".88 .57 .13"
TRUNK = ".31 .20 .12"
CHANNEL = ".13 .40 .46"
WATER = ".035 .48 .61"
WET = ".065 .56 .63"
FLOW = ".52 .89 .88"


def vector(values):
    return " ".join(f"{value:.7g}" for value in values)


def shape(geometry, color, metal=0, transparency=0):
    return (f"Shape {{ appearance PBRAppearance {{ baseColor {color} roughness 0.75 "
            f"metalness {metal} transparency {transparency} }} geometry {geometry} }}")


def pose(position, children, def_name="", rotation=None, transform=False):
    prefix = f"DEF {def_name} " if def_name else ""
    rotation_field = f" rotation {vector(rotation)}" if rotation else ""
    kind = "Transform" if transform else "Pose"
    contents = "\n".join(children)
    return f"{prefix}{kind} {{ translation {vector(position)}{rotation_field} children [\n{contents}\n] }}"


def box(position, size, color, rotation=None, def_name="", metal=0, transparency=0):
    return pose(position, [shape(f"Box {{ size {vector(size)} }}", color, metal, transparency)],
                def_name, rotation, bool(def_name))


def cylinder(position, radius, height, color, sides=10, rotation=None):
    return pose(position, [shape(f"Cylinder {{ radius {radius} height {height} subdivision {sides} }}", color)],
                rotation=rotation)


def crown(position, scale, color, geometry="Sphere { radius 1 subdivision 2 }"):
    return (f"Transform {{ translation {vector(position)} scale {vector(scale)} "
            f"children [ {shape(geometry, color)} ] }}")


def look(origin, target):
    dx, dy, dz = (target[i] - origin[i] for i in range(3))
    yaw = atan2(dy, dx)
    tilt = atan2(-dz, hypot(dx, dy))
    cy, sy, ct, st = cos(yaw / 2), sin(yaw / 2), cos(tilt / 2), sin(tilt / 2)
    w = cy * ct
    axis = (-sy * st, cy * st, sy * ct)
    length = sqrt(sum(component * component for component in axis))
    return vector((*[component / length for component in axis], 2 * atan2(length, w)))


def viewpoint(description, position, target):
    return (f'Viewpoint {{ description "{description}" position {vector(position)} '
            f'orientation {look(position, target)} ambientOcclusionRadius 0 bloomThreshold -1 }}')


def joint(m, key, axis, high, home, name, children, bounds, mass, low=0):
    motor, sensor = f"{name} motor", f"{name} position"
    hard_min = -m["gateSeatOvertravelM"] if key == "gate" else low
    return f"""SliderJoint {{
  jointParameters JointParameters {{ axis {vector(axis)} minStop {hard_min} maxStop {high} dampingConstant 0.28 }}
  device [
    LinearMotor {{ name "{motor}" minPosition {low} maxPosition {high}
      maxVelocity {m[key + 'Mps']} acceleration {m[key + 'AccelMps2']} maxForce {m[key + 'ForceN']}
      controlPID {m['positionKpPerS']} 0 0 sound "" }}
    PositionSensor {{ name "{sensor}" }}
  ]
  endPoint Solid {{
    name "{name}"
    translation {vector(home)}
    children [
      {chr(10).join(children)}
    ]
    boundingObject Group {{ children [ {chr(10).join(bounds)} ] }}
    physics Physics {{ density -1 mass {mass} }}
  }}
}}"""


def bound(center, size):
    return pose(center, [f"Box {{ size {vector(size)} }}"])


def screen(x):
    return [
        *[box((x + dx, -.10, .42), (.033, .055, .73), STEEL, metal=.25) for dx in
          (-.53, -.42, -.31, -.20, -.09, .02, .13, .24, .35, .46, .53)],
        *[box((x, -.10, z), (1.12, .075, .065), STEEL) for z in (.075, .79)],
        *[box((x + dx, .55, .80), (.105, .18, 1.60), CONCRETE) for dx in (-.66, .66)],
        box((x, .55, 1.42), (1.40, .16, .12), CONCRETE),
        *[cylinder((x + dx, y, .57), .026, .97, color) for dx, y, color in
          ((-.43, -.34, ".26 .74 .84"), (.43, .16, ".63 .82 .89"))],
    ]


def label(x, key, accent):
    letters = {
        "A": ["01110", "10001", "11111", "10001", "10001"],
        "B": ["11110", "10001", "11110", "10001", "11110"],
        "C": ["01111", "10000", "10000", "10000", "01111"],
        "D": ["11110", "10001", "10001", "10001", "11110"],
    }
    sign_x = x - .88
    return [
        box((sign_x, 1.65, .61), (.065, .07, 1.23), STEEL),
        box((sign_x, 1.65, 1.30), (.47, .07, .45), accent),
        *[box((sign_x - .12 + col * .06, 1.603, 1.43 - row * .063), (.063, .024, .065), ".94 .95 .89")
          for row, bits in enumerate(letters[key]) for col, pixel in enumerate(bits) if pixel == "1"],
    ]


def orchard(x, index):
    accents = (".14 .32 .20", ".37 .44 .13", ".51 .25 .21", ".34 .24 .51")
    foliage = (".23 .43 .19", ".28 .49 .14", ".35 .48 .18", ".29 .45 .24")
    accent = accents[index]
    parts = [
        box((x, 9.35, .014), (2.39, 8.10, .11), (".40 .27 .14", ".46 .31 .17", ".43 .25 .16", ".37 .24 .19")[index]),
        box((x + .92, 5.96, .39), (.16, .18, .73), accent),
        box((x + .92, 5.96, .81), (.25, .21, .16), ".75 .81 .77"),
        *[cylinder((x + dx, 5.96, .11), .028, .24, STEEL) for dx in (.84, 1.00)],
        box((x, 3.12, .22), (.96, .34, .10), STEEL),
        box((x + .39, 3.12, .39), (.24, .32, .30), accent),
        box((x + .39, 3.11, .554), (.16, .19, .032), ".60 .83 .81"),
    ]
    for y in (7.0, 9.0, 11.0, 13.0):
        for dx in (-.65, .65):
            tx = x + dx
            if index == 0:
                parts.append(cylinder((tx, y, .91), .09, 1.77, TRUNK))
                for j in range(7):
                    angle = j * 2 * pi / 7
                    parts.append(box((tx + cos(angle) * .32, y + sin(angle) * .32, 1.78),
                                     (.86, .19, .09), foliage[index], (0, 0, 1, angle)))
                parts.append(crown((tx, y, 1.94), (.30, .29, .25), foliage[index]))
            elif index == 3:
                parts.extend([box((tx, y, .59), (.07, .07, 1.12), TRUNK),
                              box((tx, y, 1.04), (.09, 1.96, .06), STEEL),
                              crown((tx, y, 1.04), (.41, .69, .27), foliage[index]),
                              crown((tx + .15, y - .31, .83), (.13, .16, .17), accent)])
            else:
                parts.append(cylinder((tx, y, .53), .079, .98, TRUNK))
                height = 1.21 if index == 1 else .98
                parts.append(crown((tx, y, height), (.52, .49, .54 if index == 1 else .42), foliage[index]))
                for fx, fy, fz in ((.38, -.28, .02), (-.32, -.29, -.16), (.08, .42, .15)):
                    parts.append(crown((tx + fx, y + fy, height + fz), (.084, .084, .084),
                                       ".91 .52 .09" if index == 1 else ".76 .21 .14"))
    return parts, accent


def build(cfg):
    m, cam, identity = cfg["motion"], cfg["camera"], cfg["identity"]
    origin = (.42, -1.29, 2.61)
    overview_origin, overview_target = (16.8, -13.8, 14.1), (5.8, 4.4, .2)
    overview_camera = (
        f'Camera {{ name "{identity["overviewCamera"]}" translation {vector(overview_origin)} '
        f'rotation {look(overview_origin, overview_target)} width {cam["overviewWidth"]} '
        f'height {cam["overviewHeight"]} fieldOfView .98 near .08 far 52 }}'
    )
    camera = (f'DEF RAKE_CAMERA Camera {{ name "{identity["camera"]}" translation {vector(origin)} '
              f'rotation {look(origin, (0, .07, .83))} width {cam["width"]} '
              f'height {cam["height"]} fieldOfView {cam["fovRad"]} near 0.055 far 22 }}')
    nodes = [
        "#VRML_SIM R2025a utf8",
        "# Generated by tools/build_world.py. No external PROTOs or textures.",
        f'WorldInfo {{ title "SAQI | Gravity-fed orchard pilot" basicTimeStep {cfg["clock"]["stepMs"]} '
        f'coordinateSystem "ENU" randomSeed {WEBOTS_SEED} optimalThreadCount 1 }}',
        "DEF OVERVIEW " + viewpoint("Overview - header and orchards", overview_origin, overview_target),
        f'DEF HOME_PRESET Pose {{ translation -3.4 -4.1 3.7 '
        f'rotation {look((-3.4, -4.1, 3.7), (1.35, -.08, .8))} }}',
        'Background { skyColor [ .66 .77 .80 ] }',
        'DirectionalLight { direction .40 .30 -.87 intensity 2.1 ambientIntensity .48 castShadows FALSE }',
        'DirectionalLight { direction -.7 -.3 -.40 intensity 0.45 ambientIntensity .17 }',
        box((5.8, 4.4, -.19), (24, 24, .24), ".52 .43 .26"),
        box((6.35, -1.44, .02), (11.70, 2.95, .16), CHANNEL),
        box((6.35, -2.93, .36), (11.75, .19, .70), CONCRETE),
        box((.55, -1.41, .36), (.19, 3, .70), CONCRETE),
        box((12.17, -1.41, .41), (.18, 3, .75), CONCRETE),
        box((12.85, -1.42, .31), (1.35, 2.30, .67), CONCRETE),
        box((12.68, -1.42, .658), (1.0, 1.94, .025), WATER),
        box((6.34, -1.47, .106), (11.51, 2.68, .013), WATER, def_name="HEADER_WATER", transparency=.28),
        box((5.73, -.48, 2.14), (12.64, .17, .15), STEEL, metal=.38),
        box((5.73, .29, 2.14), (12.64, .17, .15), STEEL, metal=.38),
        box((5.7, -.53, 2.226), (12.7, .04, .028), RAIL),
        box((5.7, .34, 2.226), (12.7, .04, .028), RAIL),
        *[box((x, y, 1.06), (.17, .16, 2.14), STEEL) for x in (-.60, 3.52, 6.52, 9.52, 12.08)
          for y in (-.48, .29)],
        *[box((x, -.095, 2.13), (.16, 1.01, .16), STEEL) for x in (-.60, 3.52, 6.52, 9.52, 12.08)],
        box((0, -.09, .15), (1.13, 1.12, .28), STEEL),
        *[box((dx, -.09, .39), (.075, 1.12, .45), STEEL) for dx in (-.53, .53)],
        *[box((0, y, .39), (1.12, .075, .45), STEEL) for y in (-.62, .44)],
        box((-1.3, -.31, .50), (.66, .53, .98), ".32 .40 .41"),
        box((-1.3, -.59, .50), (.58, .042, .80), ".59 .68 .68"),
        box((-1.37, -.63, .63), (.17, .032, .096), ".12 .43 .34"),
        box((-1.41, .78, .25), (.88, .58, .47), ".20 .24 .24"),
        *[box((-1.62 + .44 * j, .78, .505), (.11, .10, .07), ".75 .31 .07" if j == 0 else STEEL)
          for j in range(2)],
        *[box((-1.74 + 1.03 * j, -2.24, .61), (.115, .12, 1.23), STEEL) for j in range(2)],
    ]
    for panel in range(2):
        x = -1.74 + 1.03 * panel
        nodes.append(box((x, -2.24, 1.29), (.99, 1.23, .055), STEEL, (1, 0, 0, .44)))
        for col in range(4):
            for row in range(5):
                offset = (row - 2) * .23
                nodes.append(box((x + (col - 1.5) * .235, -2.24 + offset * cos(.44) - .021,
                                  1.29 + offset * sin(.44) + .035),
                                 (.223, .219, .027), ".10 .22 .36", (1, 0, 0, .44), metal=.26))
    gate_joints = []
    segment_start = .55
    for index, plot in enumerate(cfg["plots"]):
        x, key = plot["xM"], plot["id"]
        cut = x - .65
        nodes.append(box(((segment_start + cut) / 2, -.01, .39),
                         (cut - segment_start, .16, .74), CONCRETE))
        segment_start = x + .65
        nodes.extend([
            box((x, 2.79, .009), (1.33, 5.42, .16), CHANNEL),
            *[box((x + dx, 2.79, .23), (.12, 5.5, .46), CONCRETE) for dx in (-.66, .66)],
            box((x, 2.93, .095), (1.17, 5.06, .014), WET, def_name=f"BRANCH_{key}"),
            *[box((x + dx, .98, .159), (.051, .32, .012), FLOW, def_name=f"FLOW_{key}_{j}")
              for j, dx in enumerate((-.32, 0, .32))],
            *screen(x),
        ])
        debris_shapes = [crown((dx, dy, z), size, color) for dx, dy, z, size, color in
                         ((-.19, -.07, .01, (.20, .09, .12), ".35 .20 .08"),
                          (.13, -.08, .04, (.29, .08, .11), ".49 .29 .08"),
                          (.07, -.04, .16, (.13, .06, .12), ".44 .36 .08"),
                          (-.26, -.04, .15, (.10, .06, .15), ".26 .33 .11"))]
        nodes.append(pose((x, -.19, -10), debris_shapes, f"DEBRIS_{key}", transform=True))
        rows, accent = orchard(x, index)
        nodes.extend(rows + label(x, key, accent))
        plate = (1.13, .105, .64)
        gate_joints.append(joint(m, "gate", (0, 0, 1), m["gateStrokeM"], (x, .55, .40),
                                 f"gate {key}", [box((0, 0, 0), plate, GATE),
                                                 box((0, -.066, .24), (1.03, .027, .072), RAIL)],
                                 [bound((0, 0, 0), plate)], 3.6))
    nodes.append(box(((segment_start + 12.17) / 2, -.01, .39),
                     (12.17 - segment_start, .16, .74), CONCRETE))
    nodes.append(pose((0, -.09, -10), [
        crown((-.16, 0, .01), (.24, .19, .12), ".36 .23 .09"),
        crown((.16, .08, .05), (.24, .18, .12), ".40 .31 .11"),
    ], "BIN_DEBRIS", transform=True))
    rake_children = [
        box((0, -.235, 1.83), (.104, .104, 1.30), RAIL, metal=.16),
        box((0, -.235, 1.51), (.91, .18, .12), GATE),
        *[box((j * .125, -.265, 1.4075), (.042, .10, .195), RAIL) for j in range(-3, 4)],
    ]
    rake = joint(m, "z", (0, 0, -1), m["maxZ"], (0, 0, 0), "rake z",
                 rake_children, [bound((0, -.235, 1.51), (.91, .18, .12))], 2.0)
    carriage_size = (.68, .96, .235)
    carriage = joint(m, "x", (1, 0, 0), m["maxX"], (m["homeX"], 0, 0), "carriage x", [
        box((0, -.095, 2.36), carriage_size, RAIL),
        box((0, -.71, 2.43), (.12, 1.31, .12), STEEL),
        box((.19, -1.39, 2.49), (.44, .095, .105), STEEL),
        box((.42, -1.42, 2.53), (.24, .20, .16), STEEL),
        camera, rake,
    ], [bound((0, -.095, 2.36), carriage_size)], 6.0, m["homeX"])
    nodes.append(f"""DEF SAQI Robot {{
  supervisor TRUE
  name "{identity['robot']}"
  controller "{identity['controller']}"
  children [
    {overview_camera}
    {chr(10).join(gate_joints)}
    {carriage}
  ]
}}""")
    return "\n\n".join(nodes) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "worlds" / "saqi.wbt"
    world = build(load_config())
    if args.check:
        if path.read_text(encoding="utf-8") != world:
            parser.error("world is out of date; regenerate with python tools/build_world.py")
    else:
        path.write_text(world, encoding="utf-8", newline="\n")
