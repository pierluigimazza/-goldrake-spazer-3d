"""Model and pack the Serpente minidisc. Blender -Y becomes the glTF +Z bow.

Run: blender -b --python scripts/blender/build_vega_serpente.py
"""

from math import cos, pi, sin, sqrt, tau
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_vega import MODELS, SOURCES, close_loft, make_mesh
from vega_armor import Finish, SurfaceAtlas


def make_finishes():
    return SurfaceAtlas("Vega B", {
        "shell": Finish("f2bb2c", 0.34, 0.36, "serpente"),
        "violet": Finish("693580", 0.40, 0.48, "shell"),
        "magenta": Finish("aa3e86", 0.37, 0.52, "foil"),
        "band": Finish("603069", 0.38, 0.61, "foil"),
        "green_rim": Finish("1e5352", 0.29, 0.63, "shell"),
        "carbon": Finish("212536", 0.51, 0.40),
        "silver": Finish("b8bfca", 0.32, 0.66),
        "bearing": Finish("64687d", 0.40, 0.69, "metal"),
        "eye": Finish("24a087", 0.20, 0.32, emission="168972"),
        "ion": Finish("bb5ab7", 0.24, 0.47, emission="a13f9c"),
        "stencil": Finish("9485a7", 0.46, 0.62, "foil"),
    })


def saucer(m):
    """Continuous lenticular skin with a painted crown and a stepped teal seam."""
    steps = 80
    angles = [tau * index / steps for index in range(steps)]
    radii = [sin(pi * index / 48) for index in range(1, 24)]
    rings = [(r, -0.020 - 0.122 * sqrt(1 - r*r), 1) for r in radii]
    rings.extend(((0.995, -0.030, 2), (1.0, -0.019, 2), (0.999, 0.002, 2),
                  (0.995, 0.018, 0)))
    rings.extend((r, 0.005 + 0.205 * sqrt(1 - r*r), 0) for r in reversed(radii))
    vertices = [(0, 0, -0.142)]
    faces, indices = [], []
    for radius, height, _ in rings:
        vertices.extend((1.04 * radius * sin(angle), -radius * cos(angle), height) for angle in angles)
    vertices.append((0, 0, 0.210))

    for col in range(steps):
        next_col = (col + 1) % steps
        faces.append((0, 1 + next_col, 1 + col))
        indices.append(1)
        for row in range(len(rings) - 1):
            base = row * steps + 1
            faces.append((base + col, base + next_col, base + steps + next_col, base + steps + col))
            indices.append(rings[row][2])
        end = (len(rings) - 1) * steps + 1
        faces.append((end + col, end + next_col, len(vertices) - 1))
        indices.append(0)
    return make_mesh("Lenticular shell, yellow ceramic crown and teal rim", vertices, faces,
                     [m["shell"], m["violet"], m["green_rim"]], indices)


def nacelle(side, m):
    """Loft each round forward nacelle into its upward swept knife fin."""
    stations = (
        (-1.133, 0.665, 0.097, -0.079, 0.071, 0.083, 0.054),
        (-1.050, 0.679, 0.106, -0.090, 0.089, 0.105, 0.062),
        (-0.825, 0.693, 0.132, -0.104, 0.114, 0.146, 0.068),
        (-0.565, 0.714, 0.150, -0.101, 0.132, 0.190, 0.066),
        (-0.300, 0.739, 0.160, -0.091, 0.152, 0.262, 0.061),
        (-0.030, 0.763, 0.166, -0.080, 0.165, 0.340, 0.056),
        (0.265, 0.787, 0.166, -0.070, 0.177, 0.439, 0.052),
        (0.510, 0.808, 0.155, -0.053, 0.185, 0.527, 0.048),
        (0.705, 0.832, 0.124, -0.023, 0.189, 0.613, 0.042),
        (0.846, 0.854, 0.084, 0.044, 0.225, 0.684, 0.037),
        (0.947, 0.872, 0.056, 0.142, 0.287, 0.738, 0.031),
        (1.035, 0.898, 0.035, 0.268, 0.385, 0.792, 0.024),
        (1.128, 0.928, 0.019, 0.455, 0.522, 0.855, 0.014),
        (1.222, 0.959, 0.010, 0.674, 0.704, 0.914, 0.009),
        (1.302, 0.981, 0.004, 0.842, 0.865, 0.963, 0.004),
    )
    rings = []
    for y, center, width, bottom, crown, tip, foil in stations:
        depth = crown - bottom
        blade = tip - crown
        perimeter = (
            (0, bottom), (-0.46 * width, bottom + 0.03 * depth),
            (-0.81 * width, bottom + 0.18 * depth), (-0.99 * width, bottom + 0.39 * depth),
            (-0.98 * width, bottom + 0.59 * depth), (-0.82 * width, bottom + 0.75 * depth),
            (-0.57 * width, bottom + 0.88 * depth), (-foil, crown),
            (-0.68 * foil, crown + blade * 0.36), (-0.41 * foil, crown + blade * 0.69),
            (-0.16 * foil, crown + blade * 0.94), (0, tip),
            (+0.16 * foil, crown + blade * 0.94), (+0.41 * foil, crown + blade * 0.69),
            (+0.68 * foil, crown + blade * 0.36), (+foil, crown),
            (+0.57 * width, bottom + 0.88 * depth), (+0.82 * width, bottom + 0.75 * depth),
            (+0.98 * width, bottom + 0.59 * depth), (+0.99 * width, bottom + 0.39 * depth),
            (+0.81 * width, bottom + 0.18 * depth), (+0.46 * width, bottom + 0.03 * depth),
        )
        rings.append([(side * (center + x), y, z) for x, z in perimeter])
    points, faces = close_loft(rings, (side * 0.994, 1.347, 0.991))
    make_mesh("Swept continuous nacelle and blade", points, faces, [m["magenta"]], projection="YZ")

    # Open, blind profile with a smaller inner ring visible in the forward bore.
    sections = ((-1.106, 0.100), (-1.168, 0.096), (-1.177, 0.091), (-1.220, 0.085),
                (-1.268, 0.073), (-1.302, 0.063), (-1.310, 0.052), (-1.304, 0.042),
                (-1.281, 0.037), (-1.244, 0.037), (-1.223, 0.023), (-1.220, 0.009))
    rings = [[(side * 0.665 + radius * cos(i * tau / 28), y, 0.005 + radius * sin(i * tau / 28))
              for i in range(28)] for y, radius in sections]
    vertices, faces = close_loft(rings)
    indices = [0] + [slot for row in range(len(rings) - 1)
                     for slot in [2 if row >= 9 else 1 if row >= 6 else 0] * 28] + [2]
    make_mesh("Recessed nacelle optics and impact-resistant rim", vertices, faces,
              [m["band"], m["carbon"], m["ion"]], indices, projection="YZ")


def collar(m):
    """Recessed concentric mounts support the neck and its turning bearings."""
    levels = ((0.145, 0.175), (0.182, 0.178), (0.211, 0.153), (0.222, 0.151),
              (0.234, 0.127), (0.242, 0.121))
    steps = 40
    rings = [[(radius * cos(i * tau / steps), 0.08 + radius * sin(i * tau / steps), z)
              for i in range(steps)] for z, radius in levels]
    vertices, faces = close_loft(rings)
    indices = [0] + [0 if row in (0, 3) else 1 for row in range(len(levels)-1) for _ in range(steps)] + [0]
    make_mesh("Banded turret bearing and armoured collar", vertices, faces, [m["band"], m["bearing"]], indices)


NECK_CURVES = tuple(tuple(Vector(point) for point in control) for control in (
    ((0, 0.082, 0.224), (0, 0.107, 0.379), (0, 0.220, 0.530), (0, 0.106, 0.673)),
    ((0, 0.106, 0.673), (0, 0.035, 0.780), (0, -0.200, 0.803), (0, -0.419, 0.782)),
))


def neck_frame(t):
    # The first portion climbs, then curves forward into the sensor fairing.
    section_index = int(t >= 0.59)
    a, b, c, d = NECK_CURVES[section_index]
    t = t / 0.59 if section_index == 0 else (t - 0.59) / 0.41
    back = 1 - t
    origin = a * back ** 3 + b * (3 * back ** 2 * t) + c * (3 * back * t ** 2) + d * t ** 3
    tangent = (b - a) * back ** 2 + (c - b) * (2 * back * t) + (d - c) * t ** 2
    cross = tangent.normalized().cross(Vector((1, 0, 0)))
    return origin, cross


def neck_ring(t, factor):
    origin, cross = neck_frame(t)
    radius = (0.116 - 0.065 * t ** 0.81) * factor
    return [origin + Vector((radius * cos(i * tau / 22), 0, 0)) +
            cross * (1.03 * radius * sin(i * tau / 22)) for i in range(22)]


def sensor_neck(m):
    rings = [neck_ring(index / 20, 0.86) for index in range(21)]
    vertices, faces = close_loft(rings)
    make_mesh("Curved sealed actuator beneath overlapping armour", vertices, faces, [m["carbon"]], projection="YZ")
    for band in range(12):
        sections = ((0.035, 0.900), (0.105, 0.985), (0.22, 1.033), (0.69, 1.026), (0.87, 0.993), (0.965, 0.913))
        rings = [neck_ring((band + offset) / 12, factor) for offset, factor in sections]
        vertices, faces = close_loft(rings)
        indices = [1] + [int(row == 0 or row == 4) for row in range(len(rings) - 1) for _ in range(22)] + [1]
        make_mesh(f"Curved overlapping titanium armour {band + 1:02d}", vertices, faces,
                  [m["silver"], m["bearing"]], indices, projection="YZ")


def sensor_head(m):
    # The centerline slopes down to a pointed brow with inset emerald optics.
    levels = ((-0.372, 0.047, 0.030, 0.786), (-0.420, 0.071, 0.047, 0.786),
              (-0.465, 0.094, 0.052, 0.782), (-0.514, 0.109, 0.050, 0.771),
              (-0.563, 0.099, 0.040, 0.751), (-0.608, 0.071, 0.027, 0.739),
              (-0.641, 0.041, 0.019, 0.733), (-0.660, 0.015, 0.008, 0.732))
    rings = [[(width * cos(i * tau / 28), y, z + height * sin(i * tau / 28))
              for i in range(28)] for y, width, height, z in levels]
    points, faces = close_loft(rings, (0, -0.671, 0.732))
    make_mesh("Pointed violet serpent sensor fairing", points, faces, [m["band"]])

    outline = ((0.088, -0.467, 0.780), (0.106, -0.498, 0.773), (0.110, -0.526, 0.764),
               (0.102, -0.554, 0.752), (0.089, -0.581, 0.738), (0.070, -0.602, 0.736),
               (0.073, -0.576, 0.718), (0.090, -0.549, 0.719), (0.102, -0.518, 0.727),
               (0.092, -0.489, 0.744))
    center = sum((Vector(v) for v in outline), Vector()) / len(outline)
    for side in (-1, 1):
        rings = []
        for width, offset in ((1.0, -0.005), (1.0, 0.005), (0.84, 0.008), (0.66, 0.010)):
            ring = [center + (Vector(v) - center) * width for v in outline]
            rings.append([(side * (p.x + offset), p.y, p.z) for p in ring])
        points, faces = close_loft(rings)
        indices = [0] + [int(layer >= 1) for layer in range(len(rings) - 1) for _ in outline] + [1]
        make_mesh("Armoured eye bezel and curved green lens", points, faces, [m["carbon"], m["eye"]],
                  indices, projection="YZ")


def belly_stabilizer(m):
    levels = ((-0.091, 0.426), (-0.121, 0.399), (-0.143, 0.349), (-0.151, 0.339),
              (-0.155, 0.301), (-0.139, 0.280), (-0.137, 0.247))
    steps = 48
    rings = [[(radius * cos(i * tau / steps), 0.02 + radius * 1.20 * sin(i * tau / steps), z)
              for i in range(steps)] for z, radius in levels]
    vertices, faces = close_loft(rings)
    indices = [0] + [1 if row == 3 else 0 for row in range(len(rings) - 1) for _ in range(steps)] + [0]
    make_mesh("Ventral impeller ring with recessed plasma channel", vertices, faces, [m["carbon"], m["ion"]], indices)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    MODELS.mkdir(parents=True, exist_ok=True)
    SOURCES.mkdir(parents=True, exist_ok=True)
    atlas = make_finishes()
    slots = atlas.slots
    hull = saucer(slots)
    for side in (-1, 1):
        nacelle(side, slots)
    collar(slots)
    sensor_neck(slots)
    sensor_head(slots)
    belly_stabilizer(slots)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCES / "vega-serpente.blend"), compress=True)
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = hull
    bpy.ops.object.join()
    hull.name = "VegaSerpente"
    hull.data.name = "Vega Serpente — airframe and segmented sensor"
    atlas.consolidate(hull)
    bpy.ops.export_scene.gltf(filepath=str(MODELS / "vega-serpente.glb"), export_format="GLB")


if __name__ == "__main__":
    main()
